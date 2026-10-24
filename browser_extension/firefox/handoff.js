// One owner per browser download. Session storage survives MV3 worker suspension.
class DownloadHandoff {
  constructor(api, send, browserOnly) {
    this.api = api;
    this.send = send;
    this.browserOnly = browserOnly;
    this.locks = new Map();
  }
  key(id) { return `sdm-handoff-${id}`; }
  async read(id) { return (await this.api.storage.session.get(this.key(id)))[this.key(id)] || {}; }
  async save(id, state) { await this.api.storage.session.set({[this.key(id)]: state}); }
  async item(id) { return (await this.api.downloads.search({id}))[0]; }
  serial(id, fn) {
    const task = (this.locks.get(id) || Promise.resolve()).catch(() => {}).then(fn);
    this.locks.set(id, task);
    task.finally(() => { if (this.locks.get(id) === task) this.locks.delete(id); }).catch(() => {});
    return task;
  }
  async resume(id) {
    const item = await this.item(id);
    if (item?.state === 'in_progress' && item.paused) await this.api.downloads.resume(id);
  }
  async hold(id) {
    const item = await this.item(id);
    if (!item || item.state !== 'in_progress') return false;
    await this.api.downloads.pause(id);
    const held = await this.item(id);
    return held?.state === 'in_progress' && held.paused === true;
  }
  // An earlier download of the same link that this one would duplicate. A double
  // click, or a site that fires the download twice, used to open two prompts
  // stacked on top of each other: one went to SDM and the hidden one to the browser.
  async twin(id, url) {
    const now = Date.now();
    const states = await this.api.storage.session.get(null);
    for (const [key, state] of Object.entries(states)) {
      if (!key.startsWith('sdm-handoff-') || key === this.key(id) || !state || state.url !== url) continue;
      const age = now - (state.at || 0);
      if (state.phase === 'prompt' || state.phase === 'sending') return state;
      if (state.phase === 'sdm' && age < DownloadHandoff.SDM_TWIN_MS) return state;
      if (state.phase === 'browser' && age < DownloadHandoff.DOUBLE_CLICK_MS) return state;
    }
    return null;
  }
  // Returns {prompt: true} to ask the user, {duplicate: true, windowId} when the
  // download repeats one already being handled (it is cancelled), or {} to leave it.
  prepare(id, url = '') {
    return this.serial(`url:${url}`, () => this.serial(id, async () => {
      if ((await this.read(id)).phase) return {};
      const twin = url ? await this.twin(id, url) : null;
      if (twin) {
        const item = await this.item(id);
        // Fresh duplicates are paused at 0 bytes; never delete a finished file.
        if (item?.state === 'in_progress') {
          await this.api.downloads.cancel(id).catch(() => {});
          await this.api.downloads.erase({id}).catch(() => {});
        }
        await this.save(id, {phase: 'duplicate', url, at: Date.now()});
        return {duplicate: true, windowId: twin.windowId};
      }
      try {
        if (!await this.hold(id)) return {};
        await this.save(id, {phase: 'prompt', url, at: Date.now()});
        return {prompt: true};
      } catch {
        await this.resume(id).catch(() => {});
        return {};
      }
    }));
  }
  track(id, windowId) {
    return this.serial(id, async () => {
      const state = await this.read(id);
      await this.save(id, {...state, windowId});
    });
  }
  async closed(windowId) {
    const states = await this.api.storage.session.get(null);
    await Promise.all(Object.entries(states).filter(([key, state]) => key.startsWith('sdm-handoff-') && state.windowId === windowId)
      .map(([key]) => this.choose(Number(key.slice('sdm-handoff-'.length)), 'dismiss')));
  }
  choose(id, action) {
    return this.serial(id, async () => {
      if (!Number.isSafeInteger(id) || !['sdm', 'browser', 'dismiss'].includes(action)) throw new Error('Invalid download decision');
      const state = await this.read(id);
      if (['sdm', 'browser', 'complete', 'duplicate'].includes(state.phase)) return {ok: true, ignored: true};
      if (state.phase === 'sending') return {ok: false, pending: true, error: 'وضعیت انتقال نامشخص است؛ ابتدا فهرست SDM را بررسی کنید. دانلود مرورگر برای جلوگیری از دریافت تکراری متوقف مانده است.'};
      if (action === 'dismiss' && state.phase !== 'prompt') return {ok: true, ignored: true};
      const item = await this.item(id);
      if (!item) return {ok: false, error: 'Download not found.'};
      // A file that already exists must not be downloaded again or deleted.
      if (item.state === 'complete') {
        await this.save(id, {...state, phase: 'complete'});
        return {ok: true, browserComplete: true};
      }
      if (action !== 'sdm' || this.browserOnly(item)) {
        await this.save(id, {...state, phase: 'browser'});
        await this.resume(id);
        return {ok: true};
      }
      try {
        if (!await this.hold(id)) throw new Error('مرورگر نتوانست دانلود را متوقف کند؛ فایل به SDM فرستاده نشد.');
      } catch (error) {
        await this.save(id, {...state, phase: 'browser'});
        await this.resume(id).catch(() => {});
        return {ok: true, fallback: true, error: error.message};
      }
      await this.save(id, {...state, phase: 'sending'});
      try {
        await this.send(item.finalUrl || item.url, null, item.referrer || '');
      } catch (error) {
        // Missing host / explicit rejection is safe. A lost acknowledgement is
        // ambiguous: never resume a second copy while SDM may already own it.
        if (error.safeToResume) {
          await this.save(id, {...state, phase: 'browser'});
          await this.resume(id);
          return {ok: true, fallback: true, error: error.message};
        }
        return {ok: false, pending: true, error: 'تأیید SDM نرسید. ابتدا فهرست دانلودهای SDM را بررسی کنید؛ دانلود مرورگر متوقف مانده است. ' + error.message};
      }
      // Timestamp the hand-off so repeats of this link are recognised for a while.
      await this.save(id, {...state, phase: 'sdm', at: Date.now()});
      try {
        await this.api.downloads.cancel(id);
        const after = await this.item(id);
        if (after?.state === 'in_progress') throw new Error('لغو نسخه مرورگر تأیید نشد.');
        // Never removeFile: preserve a completed file if the browser raced us.
        if (after?.state !== 'complete') await this.api.downloads.erase({id});
      } catch (error) {
        return {ok: true, warning: 'دانلود به SDM سپرده شد؛ نسخه مرورگر را متوقف نگه دارید. ' + error.message};
      }
      return {ok: true};
    });
  }
}
// A repeat of a link handed to SDM within this window is a duplicate, not a new download.
DownloadHandoff.SDM_TWIN_MS = 2 * 60 * 1000;
// A second click shortly after choosing "continue in browser".
DownloadHandoff.DOUBLE_CLICK_MS = 15 * 1000;
globalThis.DownloadHandoff = DownloadHandoff;

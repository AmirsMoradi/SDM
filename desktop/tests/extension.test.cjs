// Behaviour of browser_extension/background.js against a stateful chrome.downloads mock.
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

function extension({nativeError = null, mode = 'ask', onNative = null} = {}) {
  const calls = [];
  let created, request;
  const event = {addListener: () => {}};
  const item = {id: 7, url: 'https://files.example.test/file.zip', filename: 'file.zip', state: 'in_progress', paused: false};
  const chrome = {
    webRequest: {onBeforeSendHeaders: {addListener: fn => { request = fn; }}},
    cookies: {getAll: async () => [{name: 'session', value: 'test'}]},
    runtime: {
      id: 'extension', lastError: null, onInstalled: event, onMessage: event, getURL: s => s,
      sendNativeMessage: (_host, message, callback) => {
        calls.push(['native', message]);
        if (onNative) onNative(item);
        chrome.runtime.lastError = nativeError ? {message: nativeError} : null;
        callback(nativeError ? null : {ok: true});
        chrome.runtime.lastError = null;
      },
    },
    downloads: {
      search: async () => (item.erased ? [] : [{...item}]),
      pause: async () => { calls.push(['pause']); if (item.state !== 'in_progress') throw new Error('Download must be in progress'); item.paused = true; },
      resume: async () => { calls.push(['resume']); item.paused = false; },
      // Like Chrome: cancel is a silent no-op on a finished download.
      cancel: async () => { calls.push(['cancel']); if (item.state === 'in_progress') { item.state = 'interrupted'; item.fileDeleted = true; } },
      removeFile: async () => { calls.push(['removeFile']); item.fileDeleted = true; },
      erase: async () => { calls.push(['erase']); item.erased = true; },
      onCreated: {addListener: fn => { created = fn; }},
    },
    windows: {create: async () => calls.push(['popup'])},
    contextMenus: {onClicked: event}, action: {onClicked: event},
    storage: {local: {get: async () => ({mode}), set: async () => {}}},
  };
  const context = vm.createContext({chrome, navigator: {userAgent: 'test', language: 'fa'}, URL, URLSearchParams, Map, Set, Date, String, Promise});
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../../browser_extension/background.js'), 'utf8'), context);
  const run = code => vm.runInContext(code, context);
  return {calls, item, created: x => created(x), request: x => request(x), decide: (action = 'sdm') => run(`decide(7, ${JSON.stringify(action)})`)};
}
const names = calls => calls.map(c => c[0]);
// Objects from the vm sandbox have another realm's prototype; compare plain copies.
const plain = value => JSON.parse(JSON.stringify(value));

test('native host failure resumes browser without canceling its download', async () => {
  const x = extension({nativeError: 'Specified native messaging host not found.'});
  const response = await x.decide();
  assert.equal(response.fallback, true);
  assert.deepEqual(names(x.calls), ['pause', 'native', 'resume']);
  assert.equal(x.item.fileDeleted, undefined);
});

test('confirmed native acceptance cancels browser copy and preserves cookies', async () => {
  const x = extension();
  const response = await x.decide();
  assert.deepEqual(plain(response), {ok: true});
  assert.deepEqual(names(x.calls), ['pause', 'native', 'cancel', 'erase']);
  assert.equal(x.calls[1][1].headers.Cookie, 'session=test');
});

test('browser copy that finished while SDM took over is deleted, not kept (double-download bug)', async () => {
  const x = extension({onNative: item => { item.state = 'complete'; }});
  const response = await x.decide();
  assert.deepEqual(plain(response), {ok: true}, 'must not be reported as an SDM failure');
  assert.ok(names(x.calls).includes('removeFile'));
  assert.equal(x.item.fileDeleted, true);
  assert.equal(x.item.erased, true);
});

test('"continue in browser" after SDM was chosen does not resume the browser copy', async () => {
  let x;
  x = extension({onNative: () => { pending = x.decide('browser'); }});
  let pending;
  await x.decide('sdm');
  assert.deepEqual(plain(await pending), {ok: true, ignored: true});
  assert.ok(!names(x.calls).includes('resume'));
});

test('retry with SDM after a fallback pauses the running browser copy first', async () => {
  const x = extension();
  x.item.paused = false; // browser resumed it during the fallback
  await x.decide('sdm');
  assert.equal(names(x.calls)[0], 'pause');
  assert.equal(x.item.erased, true);
});

test('authenticated and POST requests stay in browser', async () => {
  const x = extension();
  x.request({url: x.item.url, method: 'GET', requestHeaders: [{name: 'Authorization', value: 'Bearer secret'}]});
  await x.created(x.item);
  assert.deepEqual(x.calls, []);
  await x.decide();
  assert.deepEqual(names(x.calls), ['resume']);
});

test('ChatGPT session and blob downloads are not interrupted', async () => {
  const x = extension();
  await x.created({...x.item, url: 'https://chatgpt.com/backend-api/files/test/download'});
  await x.created({...x.item, url: 'blob:https://example.test/id'});
  assert.deepEqual(x.calls, []);
});

test('ask mode pauses the download and shows the prompt', async () => {
  const x = extension();
  await x.created(x.item);
  assert.deepEqual(names(x.calls), ['pause', 'popup']);
});

test('always-SDM mode hands over without a prompt', async () => {
  const x = extension({mode: 'sdm'});
  await x.created(x.item);
  assert.deepEqual(names(x.calls), ['pause', 'pause', 'native', 'cancel', 'erase']);
});

test('always-SDM mode falls back to the browser and offers a retry when SDM is unreachable', async () => {
  const x = extension({nativeError: 'Specified native messaging host not found.', mode: 'sdm'});
  await x.created(x.item);
  assert.deepEqual(names(x.calls), ['pause', 'pause', 'native', 'resume', 'popup']);
});

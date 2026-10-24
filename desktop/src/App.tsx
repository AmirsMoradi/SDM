import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, ArrowDownToLine, CheckCircle2, Copy, ExternalLink, FolderOpen, Info, Pause, Play, Plus, RotateCcw, Search, Trash2, X } from 'lucide-react';
import { ACTIVE, WAITING, api, type Download, type NetworkInfo, type Settings, type Snapshot, type Toast } from './api';
import { CATEGORY_LABEL, fa, speed } from './format';
import { AddDialog } from './components/AddDialog';
import { DetailsPanel } from './components/DetailsPanel';
import { DownloadRow } from './components/DownloadRow';
import { SettingsDialog } from './components/SettingsDialog';
import { SetupWizard } from './components/SetupWizard';
import { Sidebar, type Filter } from './components/Sidebar';

type Dialog = { kind: 'add'; url?: string } | { kind: 'settings'; tab?: string } | { kind: 'setup' } | null;
interface Menu { item: Download; x: number; y: number }
interface ToastItem extends Toast { id: number }

const FILTER_TITLE = { all: 'همه دانلودها', active: 'در حال دانلود', waiting: 'صف و متوقف', completed: 'تکمیل‌شده', failed: 'ناموفق' } as const;

function useTheme(theme: Settings['theme'] | undefined) {
  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const apply = () => {
      const dark = theme === 'Dark' || (theme !== 'Light' && media.matches);
      document.documentElement.dataset.theme = dark ? 'dark' : 'light';
      api().theme({ dark }).catch(() => {});
    };
    apply();
    media.addEventListener('change', apply);
    return () => media.removeEventListener('change', apply);
  }, [theme]);
}

export function App() {
  const [data, setData] = useState<Snapshot | null>(null);
  const [online, setOnline] = useState(false);
  const [network, setNetwork] = useState<NetworkInfo | null>(null);
  const [filter, setFilter] = useState<Filter>({ kind: 'status', value: 'all' });
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<string | null>(null);
  const [dialog, setDialog] = useState<Dialog>(null);
  const [menu, setMenu] = useState<Menu | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const previous = useRef(new Map<string, string>());
  const toastId = useRef(0);

  useTheme(data?.settings.theme);

  // First launch after install: walk the user through activating the extension,
  // unless a browser extension has already connected.
  const [browserConnected, setBrowserConnected] = useState(true);
  useEffect(() => {
    let alive = true;
    Promise.all([api().extensionStatus(), api().setupSeen()]).then(([status, seen]) => {
      if (!alive) return;
      setBrowserConnected(status.connected);
      if (!status.connected && !seen) setDialog(current => current ?? { kind: 'setup' });
    }).catch(() => {});
    return () => { alive = false; };
  }, []);
  const closeSetup = (connected: boolean) => {
    api().markSetupSeen().catch(() => {});
    setBrowserConnected(connected || browserConnected);
    setDialog(null);
  };

  const toast = useCallback((kind: Toast['kind'], text: string) => {
    const id = ++toastId.current;
    setToasts(list => [...list.slice(-3), { id, kind, text }]);
    setTimeout(() => setToasts(list => list.filter(t => t.id !== id)), kind === 'error' ? 9000 : 4500);
  }, []);

  const refresh = useCallback(async () => {
    const next = await api().snapshot();
    // Notify on transitions, also while the window sits in the tray.
    for (const item of next.downloads) {
      const before = previous.current.get(item.id);
      if (before && before !== item.status) {
        if (item.status === 'completed') api().notify({ title: 'دانلود تکمیل شد', body: item.filename });
        if (item.status === 'failed') api().notify({ title: 'دانلود ناموفق بود', body: item.filename });
      }
      previous.current.set(item.id, item.status);
    }
    setData(next);
    setOnline(true);
    return next;
  }, []);

  const run = useCallback(async (action: () => Promise<unknown>, success?: string) => {
    try {
      await action();
      if (success) toast('ok', success);
      await refresh().catch(() => {});
      return true;
    } catch (e) {
      toast('error', e instanceof Error ? e.message : String(e));
      return false;
    }
  }, [refresh, toast]);

  // Poll faster while something is moving.
  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      let busy = false;
      try {
        const next = await refresh();
        busy = next.downloads.some(d => ACTIVE.includes(d.status));
      } catch {
        if (alive) setOnline(false);
      }
      if (alive) timer = setTimeout(tick, busy ? 700 : 2000);
    };
    tick();
    const off = api().onToast(t => toast(t.kind, t.text));
    return () => { alive = false; clearTimeout(timer); off(); };
  }, [refresh, toast]);

  useEffect(() => {
    const load = () => api().network({}).then(setNetwork).catch(() => {});
    load();
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, []);

  const items = useMemo(() => data?.downloads ?? [], [data]);
  const visible = useMemo(() => {
    const query = search.trim().toLowerCase();
    return items.filter(d => {
      if (filter.kind === 'category' && d.category !== filter.value) return false;
      if (filter.kind === 'status') {
        if (filter.value === 'active' && !ACTIVE.includes(d.status)) return false;
        if (filter.value === 'waiting' && !WAITING.includes(d.status)) return false;
        if (filter.value === 'completed' && d.status !== 'completed') return false;
        if (filter.value === 'failed' && d.status !== 'failed' && d.status !== 'canceled') return false;
      }
      return !query || d.filename.toLowerCase().includes(query) || d.url.toLowerCase().includes(query);
    });
  }, [items, filter, search]);
  const selectedItem = items.find(d => d.id === selected) ?? null;
  const running = items.filter(d => ACTIVE.includes(d.status));
  const totalSpeed = running.reduce((sum, d) => sum + d.speed, 0);

  const toggle = useCallback((item: Download) => {
    const name = ACTIVE.includes(item.status) ? 'pause' : 'start';
    run(() => api().command({ name, id: item.id }));
  }, [run]);
  const open = useCallback((item: Download) => {
    if (item.status === 'completed') run(() => api().open({ path: item.destination }));
    else setSelected(item.id);
  }, [run]);
  const reveal = useCallback((item: Download) => { run(() => api().reveal({ path: item.destination })); }, [run]);
  const remove = useCallback((item: Download, withFile = false) => {
    const question = withFile
      ? `«${item.filename}» و فایل آن از دیسک حذف شود؟`
      : 'از فهرست حذف شود؟ فایل کامل‌شده روی دیسک می‌ماند؛ بخش‌های ناتمام پاک می‌شوند.';
    if (!confirm(question)) return;
    if (selected === item.id) setSelected(null);
    run(() => api().delete({ id: item.id, delete_file: withFile }), 'حذف شد.');
  }, [run, selected]);
  const context = useCallback((item: Download, x: number, y: number) => setMenu({ item, x, y }), []);

  // Keyboard shortcuts and paste-to-add.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement || event.target instanceof HTMLSelectElement;
      if (dialog) return;
      if (event.ctrlKey && event.key.toLowerCase() === 'n') { event.preventDefault(); setDialog({ kind: 'add' }); return; }
      if (event.ctrlKey && event.key.toLowerCase() === 'f') { event.preventDefault(); document.getElementById('search')?.focus(); return; }
      if (typing) return;
      if (event.key === 'Escape') { setMenu(null); setSelected(null); }
      if (!selectedItem) return;
      if (event.key === 'Delete') remove(selectedItem, event.shiftKey);
      if (event.key === ' ') { event.preventDefault(); if (selectedItem.status !== 'completed') toggle(selectedItem); }
      if (event.key === 'Enter') open(selectedItem);
    };
    const onPaste = (event: ClipboardEvent) => {
      if (dialog || event.target instanceof HTMLInputElement) return;
      const text = event.clipboardData?.getData('text')?.trim() ?? '';
      if (/^https?:\/\/\S+$/i.test(text)) setDialog({ kind: 'add', url: text });
    };
    window.addEventListener('keydown', onKey);
    window.addEventListener('paste', onPaste);
    return () => { window.removeEventListener('keydown', onKey); window.removeEventListener('paste', onPaste); };
  }, [dialog, selectedItem, remove, toggle, open]);

  useEffect(() => {
    if (!menu) return;
    const close = () => setMenu(null);
    window.addEventListener('click', close);
    window.addEventListener('blur', close);
    return () => { window.removeEventListener('click', close); window.removeEventListener('blur', close); };
  }, [menu]);

  const title = filter.kind === 'status' ? FILTER_TITLE[filter.value] : CATEGORY_LABEL[filter.value] ?? filter.value;

  return (
    <div className="app"
      onDragOver={e => { if (e.dataTransfer.types.includes('text/uri-list') || e.dataTransfer.types.includes('text/plain')) e.preventDefault(); }}
      onDrop={e => {
        const text = (e.dataTransfer.getData('text/uri-list') || e.dataTransfer.getData('text/plain')).trim().split(/\s+/)[0];
        if (/^https?:\/\//i.test(text)) { e.preventDefault(); setDialog({ kind: 'add', url: text }); }
      }}>
      <header className="titlebar drag">
        <div className="brand">
          <div className="brand-mark"><ArrowDownToLine size={17} strokeWidth={2.5} /></div>
          <strong>SDM</strong>
          <small>مدیریت دانلود سورنا</small>
        </div>
        <div className="search no-drag">
          <Search size={16} />
          <input id="search" placeholder="جست‌وجوی نام فایل یا لینک…  (Ctrl+F)" value={search} onChange={e => setSearch(e.target.value)} aria-label="جست‌وجو" />
          {search && <button className="icon-btn tiny" aria-label="پاک کردن جست‌وجو" onClick={() => setSearch('')}><X size={14} /></button>}
        </div>
        <div className="speed-pill no-drag" title="سرعت کل دریافت">
          <ArrowDownToLine size={15} /> <span dir="ltr">{speed(totalSpeed)}</span>
          {running.length > 0 && <em>{fa(running.length)} فعال</em>}
        </div>
      </header>

      <Sidebar items={items} filter={filter} settings={data?.settings ?? null} network={network} online={online}
        onFilter={f => { setFilter(f); setSelected(null); }} onAdd={() => setDialog({ kind: 'add' })} onSettings={tab => setDialog({ kind: 'settings', tab })}
        browserConnected={browserConnected} onSetup={() => setDialog({ kind: 'setup' })} />

      <main className="main">
        <div className="content">
          <section className="list-pane">
            <div className="list-head">
              <h1>{title} <span>{fa(visible.length)}</span></h1>
              <div className="list-tools">
                <button className="btn ghost" onClick={() => run(() => api().command({ name: 'start_all' }))}><Play size={15} /> شروع همه</button>
                <button className="btn ghost" onClick={() => run(() => api().command({ name: 'pause_all' }))}><Pause size={15} /> توقف همه</button>
              </div>
            </div>

            {!data ? (
              <div className="empty"><div className="loader" /><p>در حال راه‌اندازی موتور دانلود…</p></div>
            ) : visible.length === 0 ? (
              <div className="empty">
                <div className="empty-art"><ArrowDownToLine size={34} /></div>
                <h2>{search ? 'نتیجه‌ای پیدا نشد' : items.length ? 'چیزی در این بخش نیست' : 'هنوز دانلودی ندارید'}</h2>
                <p>{search ? 'عبارت دیگری را جست‌وجو کنید.' : 'لینک را کپی کنید و Ctrl+V بزنید، آن را روی پنجره بکشید، یا از مرورگر با افزونه SDM بفرستید.'}</p>
                {!search && <button className="btn primary" onClick={() => setDialog({ kind: 'add' })}><Plus size={17} /> افزودن لینک</button>}
              </div>
            ) : (
              <div className="rows" role="listbox" aria-label="دانلودها">
                {visible.map(item => (
                  <DownloadRow key={item.id} item={item} selected={item.id === selected}
                    onSelect={setSelected} onOpen={open} onContext={context} onToggle={toggle} onReveal={reveal} onRemove={remove} />
                ))}
              </div>
            )}
          </section>

          {selectedItem && <DetailsPanel key={selectedItem.id} item={selectedItem} onClose={() => setSelected(null)} run={run} onToggle={toggle} />}
        </div>
      </main>

      {menu && (
        <div className="context-menu" style={{ top: Math.min(menu.y, window.innerHeight - 300), left: Math.min(menu.x, window.innerWidth - 230) }} role="menu" onClick={e => e.stopPropagation()}>
          {menu.item.status === 'completed' && <button role="menuitem" onClick={() => { setMenu(null); open(menu.item); }}><ExternalLink size={15} /> باز کردن فایل</button>}
          <button role="menuitem" onClick={() => { setMenu(null); reveal(menu.item); }}><FolderOpen size={15} /> نمایش در پوشه</button>
          {menu.item.status !== 'completed' && <button role="menuitem" onClick={() => { setMenu(null); toggle(menu.item); }}>{ACTIVE.includes(menu.item.status) ? <><Pause size={15} /> توقف</> : <><Play size={15} /> شروع / ادامه</>}</button>}
          <button role="menuitem" onClick={() => { setMenu(null); setSelected(menu.item.id); }}><Info size={15} /> جزئیات و تازه‌سازی لینک</button>
          <button role="menuitem" onClick={() => { setMenu(null); run(() => navigator.clipboard.writeText(menu.item.url), 'لینک کپی شد.'); }}><Copy size={15} /> کپی لینک</button>
          {!ACTIVE.includes(menu.item.status) && <button role="menuitem" onClick={() => { const item = menu.item; setMenu(null); if (confirm('دانلود از ابتدا شروع شود؟')) run(() => api().command({ name: 'restart', id: item.id })); }}><RotateCcw size={15} /> شروع دوباره</button>}
          <hr />
          <button role="menuitem" className="danger" onClick={() => { setMenu(null); remove(menu.item); }}><Trash2 size={15} /> حذف از فهرست</button>
          <button role="menuitem" className="danger" onClick={() => { setMenu(null); remove(menu.item, true); }}><Trash2 size={15} /> حذف همراه فایل</button>
        </div>
      )}

      {dialog?.kind === 'add' && data && (
        <AddDialog settings={data.settings} initialUrl={dialog.url} onClose={() => setDialog(null)}
          onAdded={start => { setDialog(null); toast('ok', start ? 'دانلود شروع شد.' : 'به صف اضافه شد.'); refresh().catch(() => {}); }} />
      )}
      {dialog?.kind === 'settings' && data && (
        <SettingsDialog settings={data.settings} initialTab={dialog.tab} onClose={() => { setDialog(null); refresh().catch(() => {}); }}
          onSaved={settings => setData(d => (d ? { ...d, settings } : d))} run={run} onSetup={() => setDialog({ kind: 'setup' })} />
      )}
      {dialog?.kind === 'setup' && <SetupWizard onClose={closeSetup} />}

      <div className="toasts" aria-live="polite">
        {toasts.map(t => (
          <div key={t.id} className={`toast ${t.kind}`} role="status">
            {t.kind === 'ok' ? <CheckCircle2 size={17} /> : t.kind === 'error' ? <AlertCircle size={17} /> : <Info size={17} />}
            <span>{t.text}</span>
            <button className="icon-btn tiny" aria-label="بستن پیام" onClick={() => setToasts(list => list.filter(x => x.id !== t.id))}><X size={14} /></button>
          </div>
        ))}
      </div>
    </div>
  );
}

import { useEffect, useRef, useState } from 'react';
import { ArrowDownToLine, CheckCircle2, FolderOpen, Link2, ListPlus, Loader2, Search, XCircle } from 'lucide-react';
import { api, type Probe, type Settings } from '../api';
import { CATEGORY_LABEL, ROUTE_LABEL, bytes, explainError } from '../format';
import { FileIcon } from './FileIcon';
import { Modal } from './Modal';

interface Props {
  settings: Settings;
  initialUrl?: string;
  onClose(): void;
  onAdded(start: boolean): void;
}

const isUrl = (value: string) => /^https?:\/\/\S+$/i.test(value.trim());

export function AddDialog({ settings, initialUrl = '', onClose, onAdded }: Props) {
  const [url, setUrl] = useState(initialUrl);
  const [directory, setDirectory] = useState(settings.default_download_dir);
  const [connections, setConnections] = useState<number>(settings.default_connections);
  const [filename, setFilename] = useState('');
  const [probe, setProbe] = useState<Probe | null>(null);
  const [checking, setChecking] = useState(false);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const checked = useRef('');

  // Prefill from the clipboard when it holds a link, like other download managers.
  useEffect(() => {
    if (initialUrl) return;
    api().clipboard().then(text => { if (isUrl(text)) setUrl(text); }).catch(() => {});
  }, [initialUrl]);

  const check = async (target = url) => {
    const value = target.trim();
    if (!isUrl(value) || checked.current === value) return;
    checked.current = value;
    setChecking(true);
    setError(null);
    setProbe(null);
    try {
      const result = await api().probe({ url: value });
      if (checked.current !== value) return;
      setProbe(result);
      setFilename(result.filename);
    } catch (e) {
      if (checked.current === value) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (checked.current === value) setChecking(false);
    }
  };

  // Check automatically shortly after a link is typed or pasted.
  useEffect(() => {
    if (!isUrl(url)) { setProbe(null); setError(null); checked.current = ''; return; }
    const timer = setTimeout(() => check(url), 450);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url]);

  const add = async (start: boolean) => {
    setAdding(true);
    setError(null);
    try {
      await api().add({
        token: probe?.token, url: url.trim(), directory, connections,
        filename: filename && filename !== probe?.filename ? filename : undefined, start,
      });
      onAdded(start);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setProbe(null);
      checked.current = '';
    } finally {
      setAdding(false);
    }
  };

  const help = explainError(error);
  const busy = adding;

  return (
    <Modal title="دانلود جدید" icon={<Link2 size={18} />} busy={busy} onClose={onClose}
      footer={<>
        <button className="btn primary" disabled={!isUrl(url) || busy || checking} onClick={() => add(true)}>
          {adding ? <Loader2 className="spin" size={17} /> : <ArrowDownToLine size={17} />} شروع دانلود
        </button>
        <button className="btn" disabled={!isUrl(url) || busy || checking} onClick={() => add(false)}><ListPlus size={17} /> افزودن به صف</button>
      </>}>
      <form onSubmit={e => { e.preventDefault(); add(true); }}>
        <label className="field">
          <span>آدرس فایل</span>
          <div className="input-wrap">
            <input autoFocus dir="ltr" placeholder="https://example.com/file.zip" value={url} onChange={e => setUrl(e.target.value)} spellCheck={false} />
            <button type="button" className="icon-btn" title="بررسی لینک" aria-label="بررسی لینک" onClick={() => { checked.current = ''; check(); }} disabled={!isUrl(url) || checking}>
              {checking ? <Loader2 className="spin" size={17} /> : <Search size={17} />}
            </button>
          </div>
        </label>

        {checking && <div className="probe loading"><Loader2 className="spin" size={18} /> در حال بررسی لینک و پیدا کردن بهترین مسیر اتصال…</div>}

        {probe && !checking && (
          <div className="probe ok">
            <FileIcon category={probe.category} size={22} />
            <div className="probe-info">
              <input className="probe-name" dir="auto" value={filename} onChange={e => setFilename(e.target.value)} aria-label="نام فایل" />
              <div className="probe-meta">
                <span dir="ltr">{bytes(probe.total)}</span>
                <span>{CATEGORY_LABEL[probe.category] ?? probe.category}</span>
                <span className={probe.resumable ? 'good' : 'warn'}>
                  {probe.resumable ? <><CheckCircle2 size={13} /> قابل ادامه و چندبخشی</> : <><XCircle size={13} /> بدون قابلیت ادامه</>}
                </span>
                {probe.route && <span>مسیر: {ROUTE_LABEL[probe.route]}</span>}
              </div>
            </div>
          </div>
        )}

        {help && !checking && (
          <div className="alert error">
            <strong>{help.title}</strong>
            <p>{help.hint}</p>
          </div>
        )}

        <div className="field-row">
          <label className="field grow">
            <span>محل ذخیره</span>
            <div className="input-wrap">
              <input dir="ltr" value={directory} onChange={e => setDirectory(e.target.value)} />
              <button type="button" className="icon-btn" aria-label="انتخاب پوشه" title="انتخاب پوشه"
                onClick={async () => { const picked = await api().folder({ initial: directory }); if (picked) setDirectory(picked); }}>
                <FolderOpen size={17} />
              </button>
            </div>
          </label>
          <label className="field">
            <span>اتصال‌ها</span>
            <select value={connections} onChange={e => setConnections(Number(e.target.value))}>
              {[1, 2, 4, 8, 16].map(n => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        </div>
        <p className="muted small">برای فایل‌هایی که ورود یا کوکی لازم دارند، دانلود را از خود مرورگر شروع کنید تا افزونه SDM کوکی‌ها را هم بفرستد.</p>
        <button type="submit" hidden />
      </form>
    </Modal>
  );
}

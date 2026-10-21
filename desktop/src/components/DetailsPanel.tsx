import { useState } from 'react';
import { CalendarClock, Copy, ExternalLink, FolderOpen, Link2, Pause, Play, RotateCcw, X } from 'lucide-react';
import { ACTIVE, api, type Download } from '../api';
import { CATEGORY_LABEL, ROUTE_LABEL, STATUS_LABEL, bytes, duration, explainError, fa, faPercent, percent, relativeDate, speed } from '../format';
import { SegmentBar } from './DownloadRow';
import { FileIcon } from './FileIcon';

interface Props {
  item: Download;
  onClose(): void;
  run(action: () => Promise<unknown>, success?: string): Promise<boolean>;
  onToggle(item: Download): void;
}

export function DetailsPanel({ item, onClose, run, onToggle }: Props) {
  const [newUrl, setNewUrl] = useState('');
  const [when, setWhen] = useState('');
  const help = explainError(item.error);
  const active = ACTIVE.includes(item.status);
  const finished = item.status === 'completed';

  return (
    <aside className="details" aria-label="جزئیات دانلود">
      <header className="details-head">
        <FileIcon category={item.category} size={22} />
        <div className="details-title">
          <h3 dir="auto" title={item.filename}>{item.filename}</h3>
          <span className={`badge ${item.status}`}>{STATUS_LABEL[item.status]}</span>
        </div>
        <button className="icon-btn" aria-label="بستن جزئیات" onClick={onClose}><X size={17} /></button>
      </header>

      <div className="details-progress">
        <div className="big-percent">{finished ? '۱۰۰٪' : faPercent(percent(item.downloaded, item.total))}</div>
        <SegmentBar item={item} />
        <div className="kv-grid">
          <span>دریافت‌شده</span><b dir="ltr">{bytes(item.downloaded)}</b>
          <span>حجم کل</span><b dir="ltr">{bytes(item.total)}</b>
          {active && <><span>سرعت</span><b dir="ltr">{speed(item.speed)}</b></>}
          {active && <><span>زمان باقی‌مانده</span><b>{duration(item.eta)}</b></>}
          <span>اتصال‌ها</span><b>{fa(item.segments.length || item.connections)}</b>
          <span>ادامه‌پذیر</span><b>{item.resumable ? 'بله' : 'خیر'}</b>
          <span>دسته</span><b>{CATEGORY_LABEL[item.category] ?? item.category}</b>
          {item.route && <><span>مسیر اتصال</span><b>{ROUTE_LABEL[item.route]}</b></>}
          <span>افزوده‌شده</span><b>{relativeDate(item.created)}</b>
          {item.completed && <><span>تکمیل</span><b>{relativeDate(item.completed)}</b></>}
          {item.scheduled && item.status === 'scheduled' && <><span>شروع در</span><b>{relativeDate(item.scheduled)}</b></>}
        </div>
      </div>

      {help && item.status !== 'completed' && (
        <div className="alert error">
          <strong>{help.title}</strong>
          <p>{help.hint}</p>
          <details><summary>متن خطا</summary><code dir="ltr">{item.error}</code></details>
        </div>
      )}

      <div className="details-actions">
        {!finished && (
          <button className="btn primary" onClick={() => onToggle(item)}>
            {active ? <><Pause size={16} /> توقف</> : <><Play size={16} /> {item.status === 'failed' ? 'تلاش دوباره' : 'شروع / ادامه'}</>}
          </button>
        )}
        {finished && <button className="btn primary" onClick={() => run(() => api().open({ path: item.destination }))}><ExternalLink size={16} /> باز کردن فایل</button>}
        <button className="btn" onClick={() => run(() => api().reveal({ path: item.destination }))}><FolderOpen size={16} /> پوشه</button>
        <button className="btn" onClick={() => run(() => navigator.clipboard.writeText(item.url), 'لینک کپی شد.')}><Copy size={16} /> کپی لینک</button>
        {!active && (
          <button className="btn" onClick={() => { if (confirm('بخش‌های دریافت‌شده پاک و دانلود از ابتدا شروع شود؟')) run(() => api().command({ name: 'restart', id: item.id }), 'دانلود از ابتدا شروع شد.'); }}>
            <RotateCcw size={16} /> شروع دوباره
          </button>
        )}
      </div>

      <label className="field">
        <span>آدرس</span>
        <input readOnly dir="ltr" value={item.url} onFocus={e => e.currentTarget.select()} />
      </label>
      <label className="field">
        <span>مسیر فایل</span>
        <input readOnly dir="ltr" value={item.destination} onFocus={e => e.currentTarget.select()} />
      </label>

      {!finished && !active && (
        <form className="field" onSubmit={e => { e.preventDefault(); run(() => api().update_url({ id: item.id, url: newUrl.trim() }), 'لینک تازه شد؛ دانلود را ادامه دهید.').then(ok => ok && setNewUrl('')); }}>
          <span><Link2 size={14} /> تازه‌سازی لینک (بدون از دست رفتن بخش‌های دریافت‌شده)</span>
          <div className="input-wrap">
            <input dir="ltr" placeholder="لینک جدید همان فایل" value={newUrl} onChange={e => setNewUrl(e.target.value)} />
            <button className="btn small" disabled={!/^https?:\/\//.test(newUrl.trim())}>ثبت</button>
          </div>
        </form>
      )}

      {['queued', 'paused'].includes(item.status) && (
        <form className="field" onSubmit={e => { e.preventDefault(); if (when) run(() => api().schedule({ id: item.id, when }), 'زمان‌بندی ذخیره شد.'); }}>
          <span><CalendarClock size={14} /> شروع خودکار در زمان مشخص</span>
          <div className="input-wrap">
            <input type="datetime-local" value={when} onChange={e => setWhen(e.target.value)} />
            <button className="btn small" disabled={!when}>ثبت</button>
          </div>
        </form>
      )}
    </aside>
  );
}

import { memo } from 'react';
import { FolderOpen, Pause, Play, RotateCw, Trash2 } from 'lucide-react';
import { ACTIVE, type Download } from '../api';
import { STATUS_LABEL, bytes, duration, faPercent, percent, speed } from '../format';
import { FileIcon } from './FileIcon';

interface Props {
  item: Download;
  selected: boolean;
  onSelect(id: string): void;
  onOpen(item: Download): void;
  onContext(item: Download, x: number, y: number): void;
  onToggle(item: Download): void;
  onReveal(item: Download): void;
  onRemove(item: Download): void;
}

export function SegmentBar({ item }: { item: Download }) {
  const total = item.total ?? 0;
  const value = percent(item.downloaded, item.total);
  if (!total || item.segments.length <= 1 || item.status === 'completed') {
    return (
      <div className={`progress ${item.status}`} role="progressbar" aria-valuenow={value ?? undefined} aria-valuemin={0} aria-valuemax={100}>
        <i style={{ width: value === null ? (ACTIVE.includes(item.status) ? '100%' : '0%') : `${value}%` }} className={value === null && ACTIVE.includes(item.status) ? 'indeterminate' : ''} />
      </div>
    );
  }
  // One lane per connection, so the user sees every segment filling in.
  return (
    <div className={`progress segmented ${item.status}`} role="progressbar" aria-valuenow={value ?? undefined} aria-valuemin={0} aria-valuemax={100}>
      {item.segments.map((segment, index) => {
        const size = (segment.end ?? total - 1) - segment.start + 1;
        return (
          <span key={index} style={{ insetInlineStart: `${(segment.start / total) * 100}%`, width: `${(size / total) * 100}%` }}>
            <i style={{ width: `${Math.min(100, (segment.done / Math.max(1, size)) * 100)}%` }} />
          </span>
        );
      })}
    </div>
  );
}

function RowImpl({ item, selected, onSelect, onOpen, onContext, onToggle, onReveal, onRemove }: Props) {
  const active = ACTIVE.includes(item.status);
  const value = percent(item.downloaded, item.total);
  const canStart = ['queued', 'paused', 'failed', 'canceled', 'scheduled'].includes(item.status);
  return (
    <article
      className={`row ${selected ? 'selected' : ''} status-${item.status}`}
      onClick={() => onSelect(item.id)}
      onDoubleClick={() => onOpen(item)}
      onContextMenu={e => { e.preventDefault(); onSelect(item.id); onContext(item, e.clientX, e.clientY); }}
      tabIndex={0}
      aria-selected={selected}
    >
      <FileIcon category={item.category} />
      <div className="row-main">
        <div className="row-title">
          <span className="filename" title={item.filename} dir="auto">{item.filename}</span>
          <span className={`badge ${item.status}`}>{STATUS_LABEL[item.status]}</span>
        </div>
        <SegmentBar item={item} />
        <div className="row-meta">
          <span dir="ltr">{bytes(item.downloaded)}{item.total !== null && ` / ${bytes(item.total)}`}</span>
          {value !== null && item.status !== 'completed' && <span>{faPercent(value)}</span>}
          {active && <span dir="ltr" className="speed">{speed(item.speed)}</span>}
          {active && item.eta !== null && <span>{duration(item.eta)} مانده</span>}
          {item.status === 'failed' && item.error && <span className="error-text" title={item.error}>خطا — برای راهنما کلیک کنید</span>}
          <span className="host" dir="ltr">{item.host}</span>
        </div>
      </div>
      <div className="row-actions" onClick={e => e.stopPropagation()}>
        {active ? (
          <button className="icon-btn" title="توقف موقت (Space)" aria-label="توقف موقت" onClick={() => onToggle(item)}><Pause size={17} /></button>
        ) : canStart ? (
          <button className="icon-btn accent" title={item.status === 'failed' ? 'تلاش دوباره' : 'شروع / ادامه (Space)'} aria-label="شروع یا ادامه" onClick={() => onToggle(item)}>
            {item.status === 'failed' ? <RotateCw size={17} /> : <Play size={17} />}
          </button>
        ) : <span className="icon-btn placeholder" />}
        <button className="icon-btn" title="نمایش در پوشه" aria-label="نمایش در پوشه" onClick={() => onReveal(item)}><FolderOpen size={17} /></button>
        <button className="icon-btn danger" title="حذف از فهرست (Delete)" aria-label="حذف" onClick={() => onRemove(item)}><Trash2 size={16} /></button>
      </div>
    </article>
  );
}

export const DownloadRow = memo(RowImpl);

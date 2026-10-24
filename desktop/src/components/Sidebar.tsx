import { AlertTriangle, CheckCircle2, Clock3, Download, Layers, Plug, Plus, Settings2, ShieldCheck, ShieldOff, Wifi } from 'lucide-react';
import { ACTIVE, WAITING, type Download as Item, type NetworkInfo, type Settings } from '../api';
import { CATEGORY_LABEL, fa } from '../format';
import { FileIcon } from './FileIcon';

export type Filter = { kind: 'status'; value: 'all' | 'active' | 'waiting' | 'completed' | 'failed' } | { kind: 'category'; value: string };

interface Props {
  items: Item[];
  filter: Filter;
  settings: Settings | null;
  network: NetworkInfo | null;
  online: boolean;
  onFilter(filter: Filter): void;
  onAdd(): void;
  onSettings(tab?: string): void;
  browserConnected: boolean;
  onSetup(): void;
}

const MODE_LABEL = { auto: 'هوشمند', vpn: 'فقط VPN/پروکسی', direct: 'مستقیم', manual: 'پروکسی دستی' } as const;

export function Sidebar({ items, filter, settings, network, online, onFilter, onAdd, onSettings, browserConnected, onSetup }: Props) {
  const count = (test: (item: Item) => boolean) => items.filter(test).length;
  const groups = [
    { value: 'all', label: 'همه دانلودها', icon: Layers, n: items.length },
    { value: 'active', label: 'در حال دانلود', icon: Download, n: count(d => ACTIVE.includes(d.status)) },
    { value: 'waiting', label: 'صف و متوقف', icon: Clock3, n: count(d => WAITING.includes(d.status)) },
    { value: 'completed', label: 'تکمیل‌شده', icon: CheckCircle2, n: count(d => d.status === 'completed') },
    { value: 'failed', label: 'ناموفق', icon: AlertTriangle, n: count(d => d.status === 'failed' || d.status === 'canceled') },
  ] as const;
  const categories = Object.keys(CATEGORY_LABEL).filter(name => items.some(d => d.category === name));
  const vpn = network?.vpn_active || !!network?.system_proxy;

  return (
    <aside className="sidebar">
      <button className="btn primary new-download" onClick={onAdd}>
        <Plus size={18} /> دانلود جدید <kbd>Ctrl+N</kbd>
      </button>

      <nav aria-label="فیلتر وضعیت">
        {groups.map(({ value, label, icon: Icon, n }) => (
          <button key={value} className={`nav-item ${filter.kind === 'status' && filter.value === value ? 'active' : ''}`}
            onClick={() => onFilter({ kind: 'status', value })}>
            <Icon size={17} /><span>{label}</span>{n > 0 && <em>{fa(n)}</em>}
          </button>
        ))}
      </nav>

      {categories.length > 0 && (
        <nav aria-label="دسته‌بندی">
          <p className="nav-title">دسته‌بندی</p>
          {categories.map(name => (
            <button key={name} className={`nav-item ${filter.kind === 'category' && filter.value === name ? 'active' : ''}`}
              onClick={() => onFilter({ kind: 'category', value: name })}>
              <FileIcon category={name} size={15} /><span>{CATEGORY_LABEL[name]}</span><em>{fa(count(d => d.category === name))}</em>
            </button>
          ))}
        </nav>
      )}

      <div className="sidebar-foot">
        {!browserConnected && (
          <button className="setup-card" onClick={onSetup}>
            <Plug size={16} />
            <span><strong>مرورگر هنوز وصل نیست</strong><small>فعال‌سازی افزونه — یک دقیقه</small></span>
          </button>
        )}
        <button className="net-card" onClick={() => onSettings('network')} title="تنظیمات اتصال">
          <span className={`net-icon ${online ? (vpn ? 'vpn' : 'ok') : 'off'}`}>
            {!online ? <ShieldOff size={16} /> : vpn ? <ShieldCheck size={16} /> : <Wifi size={16} />}
          </span>
          <span className="net-text">
            <strong>{!online ? 'موتور دانلود قطع است' : vpn ? 'VPN / پروکسی فعال' : 'اینترنت مستقیم'}</strong>
            <small>حالت اتصال: {settings ? MODE_LABEL[settings.proxy_mode] : '…'}</small>
          </span>
        </button>
        <button className="nav-item" onClick={() => onSettings()}><Settings2 size={17} /><span>تنظیمات</span></button>
      </div>
    </aside>
  );
}

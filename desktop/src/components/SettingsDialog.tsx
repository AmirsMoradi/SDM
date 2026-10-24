import { useEffect, useState } from 'react';
import { CheckCircle2, Chrome, FolderOpen, Gauge, Globe2, Loader2, Monitor, Moon, Palette, RefreshCw, Settings2, ShieldCheck, Sun, Wand2, Wrench, XCircle } from 'lucide-react';
import { api, type IntegrationStatus, type NetworkInfo, type ProxyMode, type Settings, type Theme } from '../api';
import { ROUTE_LABEL, fa } from '../format';
import { Modal } from './Modal';

type Tab = 'general' | 'network' | 'browser' | 'appearance';

interface Props {
  settings: Settings;
  initialTab?: string;
  onClose(): void;
  onSaved(settings: Settings): void;
  run(action: () => Promise<unknown>, success?: string): Promise<boolean>;
  onSetup(): void;
}

const MODES: { value: ProxyMode; title: string; text: string }[] = [
  { value: 'auto', title: 'هوشمند (پیشنهادی)', text: 'هر دو مسیر را امتحان می‌کند: سایت‌های خارجی از VPN/پروکسی، سایت‌های ایرانی (.ir) بدون VPN. با VPN روشن یا خاموش کار می‌کند و مسیر موفق را به خاطر می‌سپارد.' },
  { value: 'vpn', title: 'فقط VPN / پروکسی سیستم', text: 'همه دانلودها از پروکسی ویندوز یا تونل VPN عبور می‌کنند.' },
  { value: 'direct', title: 'مستقیم (دور زدن VPN)', text: 'بدون پروکسی؛ اگر VPN تمام‌سیستمی (WireGuard/OpenVPN/TUN) روشن باشد، از کارت شبکه اصلی خارج می‌شود.' },
  { value: 'manual', title: 'پروکسی دستی', text: 'آدرس HTTP یا SOCKS5 برنامه VPN را وارد کنید (مثلاً v2rayN: socks5://127.0.0.1:10808).' },
];

export function SettingsDialog({ settings, initialTab, onClose, onSaved, run, onSetup }: Props) {
  const [tab, setTab] = useState<Tab>((initialTab as Tab) || 'general');
  const [draft, setDraft] = useState<Settings>(settings);
  const [saving, setSaving] = useState(false);
  const [network, setNetwork] = useState<NetworkInfo | null>(null);
  const [integration, setIntegration] = useState<IntegrationStatus | null>(null);
  const [testUrl, setTestUrl] = useState('https://www.google.com/generate_204');
  const [testResult, setTestResult] = useState<string | null>(null);
  const [testing, setTesting] = useState(false);
  const [repairing, setRepairing] = useState(false);
  const set = <K extends keyof Settings>(key: K, value: Settings[K]) => setDraft(d => ({ ...d, [key]: value }));

  const refreshNetwork = () => api().network({ refresh: true }).then(setNetwork).catch(() => setNetwork(null));
  const refreshIntegration = () => api().integration().then(setIntegration).catch(() => setIntegration(null));
  useEffect(() => { if (tab === 'network') refreshNetwork(); if (tab === 'browser') refreshIntegration(); }, [tab]);

  const save = async () => {
    setSaving(true);
    const { default_download_dir, default_connections, max_concurrent_downloads, speed_limit_bps, proxy_mode, proxy_url, theme, connect_timeout, read_timeout, retry_count } = draft;
    const ok = await run(async () => {
      const saved = await api().settings({ default_download_dir, default_connections, max_concurrent_downloads, speed_limit_bps, proxy_mode, proxy_url, theme, connect_timeout, read_timeout, retry_count });
      onSaved(saved);
    }, 'تنظیمات ذخیره شد.');
    setSaving(false);
    if (ok) onClose();
  };

  const test = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      // Test with the settings being edited, so the user can try before saving.
      await api().settings({ proxy_mode: draft.proxy_mode, proxy_url: draft.proxy_url });
      const result = await api().test_url({ url: testUrl.trim() });
      setTestResult(`پاسخ HTTP ${fa(result.status)} در ${fa(result.ms)} میلی‌ثانیه — مسیر: ${result.route ? ROUTE_LABEL[result.route] : 'نامشخص'}`);
    } catch (e) {
      setTestResult('ناموفق: ' + (e instanceof Error ? e.message : String(e)));
    } finally {
      setTesting(false);
    }
  };

  const repair = async () => {
    setRepairing(true);
    await run(async () => { const result = await api().repair(); setIntegration(result); }, 'اتصال مرورگر ثبت و با موفقیت آزمایش شد.');
    setRepairing(false);
  };

  const tabs: { value: Tab; label: string; icon: typeof Settings2 }[] = [
    { value: 'general', label: 'عمومی', icon: Settings2 },
    { value: 'network', label: 'اتصال و VPN', icon: Globe2 },
    { value: 'browser', label: 'اتصال مرورگر', icon: Chrome },
    { value: 'appearance', label: 'ظاهر', icon: Palette },
  ];

  return (
    <Modal title="تنظیمات" icon={<Settings2 size={18} />} wide busy={saving} onClose={onClose}
      footer={<>
        <button className="btn primary" disabled={saving} onClick={save}>{saving && <Loader2 className="spin" size={16} />} ذخیره تنظیمات</button>
        <button className="btn" disabled={saving} onClick={onClose}>انصراف</button>
      </>}>
      <div className="settings">
        <nav className="tabs" role="tablist">
          {tabs.map(({ value, label, icon: Icon }) => (
            <button key={value} role="tab" aria-selected={tab === value} className={`tab ${tab === value ? 'active' : ''}`} onClick={() => setTab(value)}>
              <Icon size={16} /> {label}
            </button>
          ))}
        </nav>

        <div className="tab-panel">
          {tab === 'general' && <>
            <label className="field">
              <span>پوشه پیش‌فرض ذخیره</span>
              <div className="input-wrap">
                <input dir="ltr" value={draft.default_download_dir} onChange={e => set('default_download_dir', e.target.value)} />
                <button className="icon-btn" aria-label="انتخاب پوشه" onClick={async () => { const p = await api().folder({ initial: draft.default_download_dir }); if (p) set('default_download_dir', p); }}><FolderOpen size={17} /></button>
              </div>
            </label>
            <div className="field-row">
              <label className="field grow">
                <span>اتصال‌های هر فایل</span>
                <select value={draft.default_connections} onChange={e => set('default_connections', Number(e.target.value) as Settings['default_connections'])}>
                  {[1, 2, 4, 8, 16].map(n => <option key={n} value={n}>{n}</option>)}
                </select>
              </label>
              <label className="field grow">
                <span>دانلود هم‌زمان</span>
                <input type="number" min={1} max={20} value={draft.max_concurrent_downloads} onChange={e => set('max_concurrent_downloads', Math.max(1, Math.min(20, Number(e.target.value) || 1)))} />
              </label>
            </div>
            <label className="field">
              <span><Gauge size={14} /> محدودیت سرعت کل (کیلوبایت بر ثانیه؛ صفر یعنی نامحدود)</span>
              <input type="number" min={0} value={Math.round(draft.speed_limit_bps / 1024)} onChange={e => set('speed_limit_bps', Math.max(0, Number(e.target.value) || 0) * 1024)} />
            </label>
            <div className="field-row">
              <label className="field grow">
                <span>مهلت اتصال (ثانیه)</span>
                <input type="number" min={1} max={300} value={draft.connect_timeout} onChange={e => set('connect_timeout', Number(e.target.value) || 30)} />
              </label>
              <label className="field grow">
                <span>مهلت دریافت (ثانیه)</span>
                <input type="number" min={1} max={600} value={draft.read_timeout} onChange={e => set('read_timeout', Number(e.target.value) || 60)} />
              </label>
              <label className="field grow">
                <span>تلاش مجدد</span>
                <input type="number" min={0} max={20} value={draft.retry_count} onChange={e => set('retry_count', Number(e.target.value) || 0)} />
              </label>
            </div>
          </>}

          {tab === 'network' && <>
            <div className="mode-grid" role="radiogroup">
              {MODES.map(mode => (
                <button key={mode.value} role="radio" aria-checked={draft.proxy_mode === mode.value}
                  className={`mode-card ${draft.proxy_mode === mode.value ? 'active' : ''}`} onClick={() => set('proxy_mode', mode.value)}>
                  <strong>{mode.title}</strong>
                  <span>{mode.text}</span>
                </button>
              ))}
            </div>
            {draft.proxy_mode === 'manual' && (
              <label className="field">
                <span>آدرس پروکسی</span>
                <input dir="ltr" placeholder="socks5://127.0.0.1:10808" value={draft.proxy_url} onChange={e => set('proxy_url', e.target.value)} />
              </label>
            )}

            <div className="card">
              <div className="card-head">
                <strong><ShieldCheck size={16} /> وضعیت شبکه این سیستم</strong>
                <button className="icon-btn" title="بررسی دوباره" aria-label="بررسی دوباره" onClick={refreshNetwork}><RefreshCw size={15} /></button>
              </div>
              {!network ? <p className="muted"><Loader2 className="spin" size={14} /> در حال بررسی…</p> : (
                <ul className="status-list">
                  <li>{network.vpn_active ? <CheckCircle2 size={15} className="good" /> : <XCircle size={15} className="muted" />} VPN تمام‌سیستمی: {network.vpn_active ? 'روشن' : 'خاموش'}</li>
                  <li>{network.system_proxy ? <CheckCircle2 size={15} className="good" /> : <XCircle size={15} className="muted" />} پروکسی ویندوز: <span dir="ltr">{network.system_proxy || 'ندارد'}</span></li>
                  <li>{network.local_proxies.length ? <CheckCircle2 size={15} className="good" /> : <XCircle size={15} className="muted" />} پروکسی محلی برنامه VPN: <span dir="ltr">{network.local_proxies.join('، ') || 'پیدا نشد'}</span></li>
                  <li><Monitor size={15} className="muted" /> کارت شبکه اصلی: <span dir="ltr">{network.physical_address || '—'}</span>{network.vpn_active && <> · مسیر فعلی: <span dir="ltr">{network.default_address}</span></>}</li>
                </ul>
              )}
            </div>

            <div className="card">
              <strong>آزمایش اتصال</strong>
              <div className="input-wrap">
                <input dir="ltr" value={testUrl} onChange={e => setTestUrl(e.target.value)} />
                <button className="btn small" disabled={testing} onClick={test}>{testing ? <Loader2 className="spin" size={15} /> : 'آزمایش'}</button>
              </div>
              {testResult && <p className="small">{testResult}</p>}
            </div>
          </>}

          {tab === 'browser' && <>
            <button className="btn primary" onClick={onSetup}><Wand2 size={16} /> راهنمای گام‌به‌گام فعال‌سازی افزونه</button>
            <div className="card">
              <div className="card-head">
                <strong><Chrome size={16} /> ثبت در مرورگرها</strong>
                <button className="icon-btn" title="بررسی دوباره" aria-label="بررسی دوباره" onClick={refreshIntegration}><RefreshCw size={15} /></button>
              </div>
              {!integration ? <p className="muted"><Loader2 className="spin" size={14} /> در حال بررسی…</p> : (
                <ul className="status-list">
                  <li>{integration.hostExists ? <CheckCircle2 size={15} className="good" /> : <XCircle size={15} className="bad" />} برنامه واسط (Native host)</li>
                  {integration.browsers.filter(b => b.registered || ['Chrome', 'Edge'].includes(b.name)).map(b => (
                    <li key={b.name}>{b.ok ? <CheckCircle2 size={15} className="good" /> : <XCircle size={15} className="bad" />} {b.name}: {b.ok ? 'ثبت و سالم' : b.registered ? 'ثبت شده اما خراب' : 'ثبت نشده'}</li>
                  ))}
                </ul>
              )}
              <div className="row-buttons">
                <button className="btn primary" disabled={repairing} onClick={repair}>{repairing ? <Loader2 className="spin" size={15} /> : <Wrench size={15} />} ترمیم و آزمایش اتصال</button>
                <button className="btn" onClick={() => run(() => api().extension())}><FolderOpen size={15} /> پوشه افزونه</button>
              </div>
            </div>
            <div className="card">
              <strong>نصب یا به‌روزرسانی افزونه</strong>
              <ol className="steps">
                <li>در Chrome آدرس <code dir="ltr">chrome://extensions</code> (یا در Edge <code dir="ltr">edge://extensions</code>) را باز کنید.</li>
                <li>«Developer mode» را روشن کنید.</li>
                <li>اگر «SDM Browser Integration» از قبل هست، روی دکمه Reload آن بزنید؛ وگرنه «Load unpacked» و پوشه افزونه بالا را انتخاب کنید.</li>
                <li>پس از هر به‌روزرسانی SDM، یک بار Reload لازم است.</li>
              </ol>
              {integration && <p className="muted small" dir="ltr">{integration.extensionDir}</p>}
            </div>
          </>}

          {tab === 'appearance' && (
            <div className="theme-grid" role="radiogroup">
              {([['System', 'هماهنگ با ویندوز', Monitor], ['Dark', 'تیره', Moon], ['Light', 'روشن', Sun]] as [Theme, string, typeof Sun][]).map(([value, label, Icon]) => (
                <button key={value} role="radio" aria-checked={draft.theme === value} className={`mode-card center ${draft.theme === value ? 'active' : ''}`} onClick={() => set('theme', value)}>
                  <Icon size={22} /><strong>{label}</strong>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}

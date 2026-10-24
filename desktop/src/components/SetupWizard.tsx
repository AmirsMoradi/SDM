import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, CheckCircle2, Copy, ExternalLink, FolderOpen, Globe2, Loader2, MousePointerClick, Plug, RefreshCw, ToggleRight } from 'lucide-react';
import { api, type ExtensionStatus, type InstalledBrowser } from '../api';
import { Modal } from './Modal';

interface Props {
  onClose(connected: boolean): void;
}

const FALLBACK: InstalledBrowser = { id: 'chrome', name: 'Google Chrome', page: 'chrome://extensions' };
const STEPS = ['انتخاب مرورگر', 'صفحه افزونه‌ها', 'حالت برنامه‌نویس', 'افزودن افزونه', 'اتصال'];

// Older extension than the one shipped with this SDM: the browser must reload it.
const outdated = (status: ExtensionStatus) =>
  !!(status.connected && status.expected && status.version && status.version !== status.expected);

export function SetupWizard({ onClose }: Props) {
  const [step, setStep] = useState(0);
  const [browsers, setBrowsers] = useState<InstalledBrowser[]>([]);
  const [browser, setBrowser] = useState<InstalledBrowser>(FALLBACK);
  const [folder, setFolder] = useState('');
  const [status, setStatus] = useState<ExtensionStatus>({ connected: false });
  const [note, setNote] = useState('');
  const opened = useRef(Date.now());

  useEffect(() => {
    api().browsers().then(list => { setBrowsers(list); if (list[0]) setBrowser(list[0]); }).catch(() => {});
    api().extensionPath().then(setFolder).catch(() => {});
  }, []);

  // Watch for the extension's hello (written by the native host) the whole time,
  // so the last step turns green the moment "Load unpacked" or "Reload" is done.
  useEffect(() => {
    let alive = true;
    const poll = () => api().extensionStatus().then(next => { if (alive) setStatus(next); }).catch(() => {});
    poll();
    const timer = setInterval(poll, 1500);
    return () => { alive = false; clearInterval(timer); };
  }, []);

  const freshHello = status.connected && !!status.at && status.at >= opened.current - 5000;
  const done = status.connected && !outdated(status) && (freshHello || step === 4);

  const copy = async (text: string, message: string) => {
    await api().copy({ text });
    setNote(message);
  };

  const openBrowser = async () => {
    try {
      const page = await api().openBrowser({ id: browser.id });
      setNote(`${browser.name} باز شد و آدرس ${page} کپی شد. در نوار آدرس مرورگر Ctrl+V و سپس Enter بزنید.`);
    } catch (e) {
      await copy(browser.page, `آدرس ${browser.page} کپی شد. ${browser.name} را باز کنید، در نوار آدرس Ctrl+V و Enter بزنید.`);
      if (e instanceof Error) setNote(n => `${e.message} ${n}`);
    }
  };

  useEffect(() => {
    setNote('');
    // Ready on the clipboard for the folder picker.
    if (step === 3 && folder) api().copy({ text: folder }).then(() => setNote('مسیر پوشه کپی شد.')).catch(() => {});
  }, [step, folder]);

  const isEdge = browser.id === 'edge';

  return (
    <Modal title="فعال‌سازی SDM در مرورگر" icon={<Plug size={18} />} wide onClose={() => onClose(done)}
      footer={<>
        {step < 4 && <button className="btn primary" onClick={() => setStep(s => s + 1)}>{step === 0 ? 'شروع' : 'انجام شد، بعدی'} <ArrowLeft size={16} /></button>}
        {step === 4 && <button className="btn primary" disabled={!done} onClick={() => onClose(true)}><CheckCircle2 size={16} /> پایان</button>}
        {step > 0 && <button className="btn" onClick={() => setStep(s => s - 1)}><ArrowRight size={16} /> قبلی</button>}
        <button className="btn ghost" onClick={() => onClose(done)}>{done ? 'بستن' : 'بعداً'}</button>
      </>}>
      <div className="wizard">
        <ol className="wizard-steps">
          {STEPS.map((label, index) => (
            <li key={label} className={index < step ? 'done' : index === step ? 'current' : ''}>
              <span>{index < step ? <CheckCircle2 size={14} /> : index + 1}</span>{label}
            </li>
          ))}
        </ol>

        <div className="wizard-body">
          {step === 0 && <>
            <p className="wizard-lead">برای اینکه دانلودهای مرورگر به SDM برسند، افزونه SDM باید <b>یک بار</b> در مرورگرتان فعال شود. حدود یک دقیقه طول می‌کشد.</p>
            <p className="muted small">مرورگری که با آن دانلود می‌کنید:</p>
            <div className="browser-grid" role="radiogroup">
              {(browsers.length ? browsers : [FALLBACK]).map(b => (
                <button key={b.id} role="radio" aria-checked={browser.id === b.id} className={`mode-card center ${browser.id === b.id ? 'active' : ''}`} onClick={() => setBrowser(b)}>
                  <Globe2 size={22} /><strong>{b.name}</strong>
                </button>
              ))}
            </div>
            {status.connected && !outdated(status) && <div className="alert ok"><strong><CheckCircle2 size={15} /> افزونه قبلاً وصل شده است</strong><p>آخرین اتصال از {status.browser || 'مرورگر'} (نسخه {status.version}). اگر مرورگر دیگری دارید، می‌توانید برای آن هم ادامه دهید.</p></div>}
          </>}

          {step === 1 && <>
            <h3><ExternalLink size={17} /> صفحه افزونه‌های {browser.name} را باز کنید</h3>
            <p>دکمه زیر {browser.name} را باز می‌کند و آدرس صفحه افزونه‌ها را کپی می‌کند. در نوار آدرس مرورگر <kbd>Ctrl+V</kbd> و سپس <kbd>Enter</kbd> بزنید.</p>
            <div className="row-buttons">
              <button className="btn primary" onClick={openBrowser}><ExternalLink size={16} /> باز کردن {browser.name}</button>
            </div>
            <div className="path-box"><code dir="ltr">{browser.page}</code><button className="btn small" onClick={() => copy(browser.page, 'آدرس کپی شد.')}><Copy size={14} /> کپی</button></div>
            <p className="muted small">مرورگرها اجازه نمی‌دهند برنامه‌ها مستقیماً این صفحه را باز کنند؛ برای همین آدرس کپی می‌شود.</p>
          </>}

          {step === 2 && <>
            <h3><ToggleRight size={17} /> «Developer mode» را روشن کنید</h3>
            <p>{isEdge
              ? 'در صفحه افزونه‌های Edge، در ستون سمت چپ گزینه «Developer mode / حالت برنامه‌نویس» را روشن کنید.'
              : 'در گوشه بالا سمت راست صفحه Extensions، کلید «Developer mode / حالت برنامه‌نویس» را روشن کنید.'}</p>
            <p className="muted small">با روشن شدن آن، دکمه‌های «Load unpacked» و «Reload» ظاهر می‌شوند.</p>
          </>}

          {step === 3 && <>
            <h3><MousePointerClick size={17} /> افزونه را اضافه کنید</h3>
            <ol className="steps">
              <li>روی <b>Load unpacked / بارگیری بسته‌بندی‌نشده</b> بزنید.</li>
              <li>در پنجره انتخاب پوشه، روی نوار آدرس بالای پنجره کلیک کنید، <kbd>Ctrl+V</kbd> و <kbd>Enter</kbd> بزنید (مسیر از قبل کپی شده است).</li>
              <li>دکمه <b>Select Folder</b> را بزنید.</li>
            </ol>
            <div className="path-box"><code className="tail" title={folder}><bdi>{folder || '…'}</bdi></code><button className="btn small" onClick={() => copy(folder, 'مسیر پوشه کپی شد.')}><Copy size={14} /> کپی</button><button className="btn small" onClick={() => api().extension()}><FolderOpen size={14} /> باز کردن</button></div>
            <div className="alert info"><strong>قبلاً افزونه SDM را اضافه کرده‌اید؟</strong><p>به‌جای افزودن دوباره، روی دکمه <b>Reload</b> (فلش گرد) در کارت «SDM Browser Integration» بزنید تا نسخه جدید فعال شود.</p></div>
          </>}

          {step === 4 && (
            done ? (
              <div className="wizard-done">
                <CheckCircle2 size={44} />
                <h3>افزونه وصل شد</h3>
                <p>{status.browser || browser.name} · نسخه {status.version}</p>
                <p className="muted">از این به بعد با هر دانلود در مرورگر، پنجره «SDM یا مرورگر؟» باز می‌شود.</p>
              </div>
            ) : outdated(status) ? (
              <div className="wizard-wait">
                <RefreshCw size={30} />
                <h3>نسخه قدیمی افزونه فعال است</h3>
                <p>مرورگر نسخه {status.version} را اجرا می‌کند، اما نسخه {status.expected} نصب شده. در صفحه افزونه‌ها روی <b>Reload</b> کارت «SDM Browser Integration» بزنید.</p>
              </div>
            ) : (
              <div className="wizard-wait">
                <Loader2 className="spin" size={30} />
                <h3>در انتظار اتصال افزونه…</h3>
                <p>به محض اینکه افزونه در مرورگر اضافه یا Reload شود، اینجا سبز می‌شود.</p>
                <p className="muted small">اگر چند ثانیه گذشت و تغییری نکرد: مطمئن شوید پوشه درست انتخاب شده و افزونه روشن است، سپس یک بار Reload بزنید.</p>
              </div>
            )
          )}

          {note && <p className="wizard-note" role="status">{note}</p>}
        </div>
      </div>
    </Modal>
  );
}

import type { RouteName, Status } from './api';

const faNumber = new Intl.NumberFormat('fa-IR', { maximumFractionDigits: 1 });
const faInt = new Intl.NumberFormat('fa-IR');

export const fa = (value: number) => faInt.format(value);

export function bytes(value: number | null | undefined): string {
  if (value === null || value === undefined) return 'نامشخص';
  if (value < 1024) return `${value} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let size = value / 1024;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) { size /= 1024; unit++; }
  return `${size.toFixed(size >= 100 ? 0 : 1)} ${units[unit]}`;
}

export const speed = (value: number) => (value > 0 ? `${bytes(Math.round(value))}/s` : '—');

export function duration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return '—';
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${fa(s)} ثانیه`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${fa(m)} دقیقه`;
  const h = Math.floor(m / 60);
  return `${fa(h)} ساعت و ${fa(m % 60)} دقیقه`;
}

export const percent = (done: number, total: number | null) => (total ? Math.min(100, (done / total) * 100) : null);
export const faPercent = (value: number | null) => (value === null ? '—' : `${faNumber.format(value)}٪`);

export const STATUS_LABEL: Record<Status, string> = {
  queued: 'در صف', connecting: 'در حال اتصال', downloading: 'در حال دانلود', paused: 'متوقف',
  completed: 'تکمیل شد', failed: 'ناموفق', canceled: 'لغو شد', scheduled: 'زمان‌بندی‌شده',
  merging: 'ادغام بخش‌ها', verifying: 'بررسی فایل',
};

export const CATEGORY_LABEL: Record<string, string> = {
  Video: 'ویدیو', Audio: 'موسیقی', Documents: 'اسناد', Programs: 'برنامه‌ها',
  Compressed: 'فشرده', Images: 'تصاویر', Other: 'سایر',
};

export const ROUTE_LABEL: Record<Exclude<RouteName, null>, string> = {
  system: 'اتصال سیستم', proxy: 'پروکسی', bypass: 'مستقیم (بدون VPN)', local: 'پروکسی محلی VPN',
};

export function relativeDate(iso: string | null): string {
  if (!iso) return '';
  const date = new Date(iso);
  return date.toLocaleString('fa-IR', { dateStyle: 'medium', timeStyle: 'short' });
}

// Engine messages are English; show Persian guidance for the common cases.
export function explainError(message: string | null | undefined): { title: string; hint: string } | null {
  if (!message) return null;
  const text = message.toLowerCase();
  const http = /http (\d{3})/.exec(text);
  const code = http ? Number(http[1]) : null;
  if (code === 403 || code === 401) {
    return { title: 'سرور اجازه دانلود نداد (خطای ' + fa(code) + ')', hint: 'لینک نیاز به ورود یا کوکی دارد یا منقضی شده. دانلود را از داخل مرورگر و با افزونه SDM شروع کنید، یا با «تازه‌سازی لینک» آدرس جدید بدهید.' };
  }
  if (code === 404 || code === 410) return { title: 'فایل روی سرور پیدا نشد', hint: 'لینک حذف یا منقضی شده است. از سایت لینک تازه بگیرید و «تازه‌سازی لینک» را بزنید.' };
  if (code === 429) return { title: 'سرور درخواست‌ها را محدود کرد', hint: 'چند دقیقه بعد دوباره تلاش کنید یا تعداد اتصال هر فایل را در تنظیمات کم کنید.' };
  if (code && code >= 500) return { title: 'سرور با خطا پاسخ داد (' + fa(code) + ')', hint: 'سرور موقتاً در دسترس نیست یا با IP فعلی (VPN روشن/خاموش) کار نمی‌کند. حالت اتصال «هوشمند» هر دو مسیر را امتحان می‌کند؛ کمی بعد دوباره تلاش کنید.' };
  if (text.includes('timeout') || text.includes('did not respond')) return { title: 'سرور در زمان مقرر پاسخ نداد', hint: 'اتصال اینترنت یا VPN را بررسی کنید. در حالت «هوشمند» SDM مسیر دیگر را هم امتحان می‌کند؛ ادامه دانلود را بزنید.' };
  if (text.includes('could not connect') || text.includes('connect')) return { title: 'اتصال به سرور برقرار نشد', hint: 'آدرس یا اینترنت را بررسی کنید. اگر سایت فیلتر است VPN را روشن کنید؛ اگر سایت ایرانی است SDM خودش مسیر بدون VPN را امتحان می‌کند.' };
  if (text.includes('web page') || text.includes('api response')) return { title: 'این آدرس صفحه وب است، نه فایل', hint: 'روی دکمه دانلود خود سایت کلیک کنید تا افزونه SDM لینک واقعی فایل را بگیرد.' };
  if (text.includes('byte range') || text.includes('remote file changed') || text.includes('changed since')) return { title: 'سرور ادامه دانلود را نمی‌پذیرد', hint: 'لینک عوض یا منقضی شده. «تازه‌سازی لینک» با آدرس جدید همان فایل، یا «شروع دوباره».' };
  if (text.includes('proxy')) return { title: 'پروکسی کار نمی‌کند', hint: 'برنامه VPN/پروکسی را بررسی کنید یا در تنظیمات حالت اتصال را «هوشمند» بگذارید.' };
  if (text.includes('expected') && text.includes('bytes')) return { title: 'حجم فایل دریافتی با سرور یکی نیست', hint: '«شروع دوباره» را بزنید.' };
  if (text.includes('permission') || text.includes('access is denied')) return { title: 'اجازه نوشتن در پوشه مقصد نیست', hint: 'پوشه ذخیره دیگری انتخاب کنید.' };
  if (text.includes('no space') || text.includes('disk')) return { title: 'فضای دیسک کافی نیست', hint: 'فضا آزاد کنید و دانلود را ادامه دهید.' };
  return { title: 'دانلود متوقف شد', hint: message };
}

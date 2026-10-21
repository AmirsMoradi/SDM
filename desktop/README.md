# SDM Desktop 2.1

رابط فارسی و راست‌به‌چپ با React + TypeScript روی Electron (Chromium). موتور دانلود Python و پایگاه داده قبلی حفظ شده‌اند؛ دانلودهای قبلی در فهرست می‌مانند.

## ساخت و نصب

از ریشه پروژه:

```powershell
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe scripts/build_desktop.py
```

خروجی: `dist/SDM-Desktop-Setup-<version>-x64.exe`. نصب‌کننده نسخه ۱ (Tk) را در همان پوشه
(`%LOCALAPPDATA%\Programs\Surena Download Manager`) ارتقا می‌دهد. برای توسعه: داخل `desktop`،
`npm ci` و سپس `npm start` (موتور از `.venv` اجرا می‌شود).

ساختار نصب:

```
SDM.exe                          Electron
resources\backend\SDMBackend.exe  موتور Python (stdio، بدون پورت شبکه)
resources\backend\SDMNativeHost.exe  واسط مرورگر
browser_extension\               افزونه Chrome/Edge (Load unpacked) + manifestهای native host
```

## اتصال مرورگر

- manifestهای native messaging همیشه مسیر **مطلق** `SDMNativeHost.exe` دارند و هم نصب‌کننده و هم خود برنامه
  در هر اجرا آن‌ها را بازنویسی و برای Chrome، Edge، Brave، Chromium، Vivaldi، Opera، Yandex و Firefox در رجیستری HKCU ثبت می‌کنند.
- تنظیمات ← اتصال مرورگر: وضعیت هر مرورگر، «ترمیم و آزمایش اتصال» (ping واقعی مثل مرورگر) و پوشه افزونه.
- پس از به‌روزرسانی، افزونه را در `chrome://extensions` یک بار Reload کنید (نسخه 2.1.0).
- اگر SDM در دسترس نباشد، دانلود در مرورگر ادامه می‌یابد و پنجره افزونه علت و راه حل را نشان می‌دهد.
- گزینه «از این به بعد بدون پرسیدن با SDM» در پنجره افزونه.

## VPN و پروکسی (حالت‌های اتصال)

| حالت | رفتار |
|---|---|
| هوشمند (پیش‌فرض) | برای هر سایت مسیرها را به ترتیب امتحان می‌کند و مسیر موفق را ۱۵ دقیقه به خاطر می‌سپارد. سایت‌های `.ir`: اول بدون VPN، بعد سیستم، بعد پروکسی. سایت‌های خارجی: اول پروکسی ویندوز، بعد سیستم/VPN، بعد پروکسی محلی برنامه VPN، بعد بدون VPN. |
| فقط VPN/پروکسی | پروکسی ویندوز یا تونل VPN، سپس پروکسی محلی. |
| مستقیم | بدون پروکسی؛ با VPN تمام‌سیستمی، اتصال به آدرس کارت شبکه اصلی bind می‌شود (Windows strong host model). |
| دستی | فقط آدرس HTTP/SOCKS5 واردشده. |

جابه‌جایی مسیر روی خطای اتصال/timeout/قطع اتصال و پاسخ‌های مسدودکننده (403، 429، 451، 5xx) انجام می‌شود.
پروکسی‌های محلی رایج (v2rayN 10808/10809، Clash 7890/7891، Nekoray 2080/2081، 1080) خودکار شناسایی می‌شوند.
اگر VPN «kill switch» داشته باشد مسیر «بدون VPN» ناموفق می‌شود و SDM به مسیر بعدی می‌رود. VPN فقط‌مرورگر (افزونه) برای موتور قابل استفاده نیست.

گواهی‌های TLS از مخزن گواهی ویندوز (truststore) خوانده می‌شوند و User-Agent پیش‌فرض یک مرورگر واقعی است.

## بررسی

```powershell
.venv\Scripts\python.exe -m pytest --basetemp work/pytest-run
cd desktop
npm test
node tests/smoke.cjs
```

// End-to-end: launch Electron + Python engine in an isolated profile, download through the UI.
const {_electron: electron, expect} = require('@playwright/test');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');

const root = path.resolve(__dirname, '../..');
const scratch = path.join(root, 'work', 'electron-smoke-' + Date.now());
fs.mkdirSync(scratch, {recursive: true});
const payload = Buffer.alloc(4 * 1024 * 1024, 91);

const server = http.createServer((req, res) => {
  const range = /bytes=(\d+)-(\d*)/.exec(req.headers.range || '');
  const start = range ? Number(range[1]) : 0;
  const end = range && range[2] ? Number(range[2]) : payload.length - 1;
  const body = payload.subarray(start, end + 1);
  res.writeHead(range ? 206 : 200, {
    'Content-Type': 'application/octet-stream', 'Content-Disposition': 'attachment; filename="smoke-test.zip"',
    'Content-Length': body.length, 'Accept-Ranges': 'bytes', ETag: '"smoke-v1"',
    ...(range ? {'Content-Range': `bytes ${start}-${end}/${payload.length}`} : {}),
  });
  if (req.method === 'HEAD') res.end(); else res.end(body);
});

function assert(condition, message) { if (!condition) throw new Error(message); }

(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  const packaged = process.env.SDM_PACKAGED ? {executablePath: path.join(root, 'desktop', 'release', 'win-unpacked', 'SDM.exe'), args: []} : {args: [path.join(root, 'desktop')]};
  const app = await electron.launch({...packaged, env: {...process.env, LOCALAPPDATA: scratch, APPDATA: scratch, PYTHONUTF8: '1'}});
  try {
    const page = await app.firstWindow();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.setViewportSize({width: 1280, height: 800});
    await expect(page.getByText('هنوز دانلودی ندارید')).toBeVisible({timeout: 40000});

    // First launch: the setup wizard explains how to activate the browser extension.
    const shots = process.env.SDM_SCREENSHOT_DIR || scratch;
    const wizard = page.getByRole('dialog', {name: 'فعال‌سازی SDM در مرورگر'});
    await expect(wizard).toBeVisible({timeout: 10000});
    await page.waitForTimeout(400);
    await page.screenshot({path: path.join(shots, 'wizard-1-browser.png')});
    await wizard.getByRole('button', {name: /شروع/}).click();
    await expect(wizard.getByText('صفحه افزونه‌های')).toBeVisible();
    await wizard.getByRole('button', {name: /انجام شد، بعدی/}).click();
    await expect(wizard.getByText('Developer mode', {exact: false}).first()).toBeVisible();
    await wizard.getByRole('button', {name: /انجام شد، بعدی/}).click();
    await expect(wizard.getByText('Load unpacked', {exact: false}).first()).toBeVisible();
    await page.waitForTimeout(400);
    await page.screenshot({path: path.join(shots, 'wizard-4-load.png')});
    await wizard.getByRole('button', {name: /انجام شد، بعدی/}).click();
    await expect(wizard.getByText('در انتظار اتصال افزونه')).toBeVisible();
    // What the native host writes when the extension says hello.
    const marker = path.join(scratch, 'SurenaDownloadManager', 'browser');
    fs.mkdirSync(marker, {recursive: true});
    fs.writeFileSync(path.join(marker, 'extension.json'), JSON.stringify({version: require('../../browser_extension/manifest.json').version, browser: 'Google Chrome', at: Date.now() / 1000}));
    await expect(wizard.getByText('افزونه وصل شد')).toBeVisible({timeout: 10000});
    await page.waitForTimeout(400);
    await page.screenshot({path: path.join(shots, 'wizard-5-connected.png')});
    await wizard.getByRole('button', {name: /پایان/}).click();
    await expect(page.locator('.modal')).toHaveCount(0);
    await expect(page.locator('.setup-card')).toHaveCount(0);

    // Settings: download folder + smart mode stays default.
    await page.getByRole('button', {name: 'تنظیمات', exact: true}).click();
    await page.locator('.tab-panel input').first().fill(path.join(scratch, 'downloads'));
    await page.getByRole('tab', {name: 'اتصال و VPN'}).click();
    await expect(page.getByText('VPN تمام‌سیستمی')).toBeVisible({timeout: 20000});
    await page.getByRole('button', {name: 'ذخیره تنظیمات'}).click();
    await expect(page.locator('.modal')).toHaveCount(0);

    // Add with link preview, then start.
    await page.getByRole('button', {name: /دانلود جدید/}).click();
    await page.locator('.modal input[dir=ltr]').first().fill(`${base}/file`);
    await expect(page.locator('.probe.ok')).toBeVisible({timeout: 20000});
    await expect(page.locator('.probe-name')).toHaveValue('smoke-test.zip');
    await page.getByRole('button', {name: 'شروع دانلود', exact: true}).click();
    await expect(page.locator('.badge.completed')).toBeVisible({timeout: 30000});
    assert(fs.readFileSync(path.join(scratch, 'downloads', 'smoke-test.zip')).equals(payload), 'downloaded bytes differ');

    // Queue a second one, open details, search.
    await page.getByRole('button', {name: /دانلود جدید/}).click();
    await page.locator('.modal input[dir=ltr]').first().fill(`${base}/second`);
    await expect(page.locator('.probe.ok')).toBeVisible({timeout: 20000});
    await page.getByRole('button', {name: 'افزودن به صف', exact: true}).click();
    await expect(page.locator('.badge.queued')).toBeVisible({timeout: 10000});
    await page.locator('.row').first().click();
    await expect(page.locator('.details')).toBeVisible();
    await page.waitForTimeout(600);
    await page.screenshot({path: path.join(shots, 'sdm-light.png')});
    await page.evaluate(() => { document.documentElement.dataset.theme = 'dark'; });
    await page.waitForTimeout(600);
    await page.screenshot({path: path.join(shots, 'sdm-dark.png')});
    await page.getByRole('textbox', {name: 'جست‌وجو'}).fill('does-not-exist');
    await expect(page.getByText('نتیجه‌ای پیدا نشد')).toBeVisible();
    await page.getByRole('textbox', {name: 'جست‌وجو'}).fill('');

    assert(errors.length === 0, 'renderer errors: ' + errors.join('; '));

    // Next launch: the wizard was completed, so it must not come back.
    await app.evaluate(({app}) => app.quit()).catch(() => {});
    await app.close().catch(() => {});
    const again = await electron.launch({...packaged, env: {...process.env, LOCALAPPDATA: scratch, APPDATA: scratch, PYTHONUTF8: '1'}});
    try {
      const second = await again.firstWindow();
      await expect(second.locator('.row').first()).toBeVisible({timeout: 40000});
      await second.waitForTimeout(2000);
      assert(await second.getByRole('dialog').count() === 0, 'setup wizard reappeared on the second launch');
    } finally {
      await again.evaluate(({app}) => app.quit()).catch(() => {});
      await again.close().catch(() => {});
    }
    console.log(JSON.stringify({ok: true, screenshots: shots}));
  } finally {
    await app.evaluate(({app}) => app.quit()).catch(() => {});
    await app.close().catch(() => {});
    server.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; server.close(); });

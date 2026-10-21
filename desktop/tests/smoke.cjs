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
    const shots = process.env.SDM_SCREENSHOT_DIR || scratch;
    await page.waitForTimeout(600);
    await page.screenshot({path: path.join(shots, 'sdm-light.png')});
    await page.evaluate(() => { document.documentElement.dataset.theme = 'dark'; });
    await page.waitForTimeout(600);
    await page.screenshot({path: path.join(shots, 'sdm-dark.png')});
    await page.getByRole('textbox', {name: 'جست‌وجو'}).fill('does-not-exist');
    await expect(page.getByText('نتیجه‌ای پیدا نشد')).toBeVisible();
    await page.getByRole('textbox', {name: 'جست‌وجو'}).fill('');

    assert(errors.length === 0, 'renderer errors: ' + errors.join('; '));
    console.log(JSON.stringify({ok: true, screenshots: shots}));
  } finally {
    await app.evaluate(({app}) => app.quit()).catch(() => {});
    await app.close().catch(() => {});
    server.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; server.close(); });

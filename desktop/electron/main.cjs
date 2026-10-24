// Electron main process: owns the window, tray, Python engine and browser hand-off.
const {app, BrowserWindow, ipcMain, dialog, shell, Tray, Menu, Notification, clipboard, nativeImage, nativeTheme} = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const {spawn} = require('node:child_process');
const readline = require('node:readline');
const integration = require('./integration.cjs');

const root = path.resolve(__dirname, '../..');
const resources = app.isPackaged ? process.resourcesPath : root;
const installDir = app.isPackaged ? path.dirname(process.execPath) : root;
const icon = app.isPackaged ? path.join(resources, 'sdm.ico') : path.join(root, 'assets', 'icons', 'sdm.ico');
const startHidden = process.argv.includes('--hidden');

let win = null;
let tray = null;
let backend = null;
let quitting = false;
let serial = 0;
const pending = new Map();

// ---- Python engine over stdio JSON lines ---------------------------------
function rpc(method, params = {}, timeout = 180000) {
  return new Promise((resolve, reject) => {
    if (!backend || backend.exitCode !== null) {
      reject(Object.assign(new Error('موتور دانلود در دسترس نیست. برنامه را دوباره باز کنید.'), {safeToResume: true}));
      return;
    }
    const id = ++serial;
    const timer = setTimeout(() => { pending.delete(id); reject(new Error('پاسخ موتور دانلود بیش از حد طول کشید.')); }, timeout);
    pending.set(id, {resolve, reject, timer});
    backend.stdin.write(JSON.stringify({id, method, params}) + '\n');
  });
}

function startBackend() {
  backend = app.isPackaged
    ? spawn(path.join(resources, 'backend', 'SDMBackend.exe'), [], {windowsHide: true})
    : spawn(path.join(root, '.venv', 'Scripts', 'python.exe'), ['-m', 'app.desktop_backend'], {cwd: root, windowsHide: true, env: {...process.env, PYTHONUTF8: '1'}});
  backend.stdin.on('error', () => {});
  backend.on('error', error => dialog.showErrorBox('SDM', `موتور دانلود اجرا نشد: ${error.message}`));
  backend.on('exit', () => {
    for (const request of pending.values()) { clearTimeout(request.timer); request.reject(new Error('موتور دانلود بسته شد.')); }
    pending.clear();
    if (!quitting) send('toast', {kind: 'error', text: 'موتور دانلود بسته شد؛ برنامه را دوباره اجرا کنید.'});
  });
  readline.createInterface({input: backend.stdout}).on('line', line => {
    let response;
    try { response = JSON.parse(line); } catch { return; }
    const request = pending.get(response.id);
    if (!request) return;
    clearTimeout(request.timer);
    pending.delete(response.id);
    if ('error' in response) request.reject(Object.assign(new Error(response.error || 'وضعیت موتور دانلود نامشخص است.'), {safeToResume: !!response.error})); else request.resolve(response.result);
  });
  backend.stderr.on('data', chunk => process.stderr.write(chunk));
}

// ---- window, tray, notifications -----------------------------------------
function send(channel, payload) {
  if (win && !win.isDestroyed()) win.webContents.send(channel, payload);
}

function showWindow() {
  if (!win) return;
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
}

function notify(title, body, onClick) {
  if (!Notification.isSupported()) return;
  const notification = new Notification({title, body, icon, silent: false});
  if (onClick) notification.on('click', onClick);
  notification.show();
}

function createTray() {
  tray = new Tray(nativeImage.createFromPath(icon));
  tray.setToolTip('SDM — مدیریت دانلود سورنا');
  tray.setContextMenu(Menu.buildFromTemplate([
    {label: 'نمایش SDM', click: showWindow},
    {label: 'شروع همه', click: () => rpc('command', {name: 'start_all'}).catch(() => {})},
    {label: 'توقف همه', click: () => rpc('command', {name: 'pause_all'}).catch(() => {})},
    {type: 'separator'},
    {label: 'خروج', click: () => { quitting = true; app.quit(); }},
  ]));
  tray.on('click', showWindow);
}

function createWindow() {
  win = new BrowserWindow({
    width: 1280, height: 820, minWidth: 980, minHeight: 640, show: false, title: 'SDM', icon,
    backgroundColor: nativeTheme.shouldUseDarkColors ? '#0c1018' : '#f5f7fb',
    titleBarStyle: 'hidden',
    titleBarOverlay: {color: '#00000000', symbolColor: nativeTheme.shouldUseDarkColors ? '#c9d2e3' : '#334155', height: 40},
    webPreferences: {preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false, sandbox: true, backgroundThrottling: false},
  });
  win.webContents.setWindowOpenHandler(({url}) => {
    if (/^https?:\/\//.test(url)) shell.openExternal(url);
    return {action: 'deny'};
  });
  win.webContents.on('will-navigate', event => event.preventDefault());
  win.once('ready-to-show', () => { if (!startHidden) win.show(); });
  // Closing hides to the tray so downloads keep running; quit from the tray.
  win.on('close', event => {
    if (quitting) return;
    event.preventDefault();
    win.hide();
  });
  win.loadFile(path.join(__dirname, '../dist/index.html'));
}

function setOverlayTheme(dark) {
  if (win && !win.isDestroyed() && win.setTitleBarOverlay) {
    win.setTitleBarOverlay({color: '#00000000', symbolColor: dark ? '#c9d2e3' : '#334155', height: 40});
  }
}

// ---- links handed over by the browser extension ---------------------------
// The host passes "--browser-message-file=<path>". Chromium reorders switches in
// the argv a second instance forwards, so the old two-token form is only
// trusted when the next token really looks like a message file.
function messageFile(argv) {
  const joined = argv.find(arg => arg.toLowerCase().startsWith('--browser-message-file='));
  if (joined) return path.resolve(joined.slice(joined.indexOf('=') + 1).replace(/^"|"$/g, ''));
  const candidate = argv.find(arg => /[\\/]message-[^\\/]+\.json$/i.test(arg));
  return argv.some(arg => arg.toLowerCase() === '--browser-message-file') && candidate ? path.resolve(candidate) : null;
}

async function incoming(argv) {
  const file = messageFile(argv);
  if (!file) return;
  const allowed = path.join(process.env.LOCALAPPDATA || path.join(app.getPath('home'), 'AppData', 'Local'), 'SurenaDownloadManager', 'browser');
  // Compare real paths: the host and SDM may spell the same folder differently
  // (8.3 short names like AMIRHO~1, case). A mismatch used to drop the link silently.
  const real = target => { try { return fs.realpathSync.native(target).toLowerCase(); } catch { return path.resolve(target).toLowerCase(); } };
  if (!path.basename(file).startsWith('message-') || !file.endsWith('.json')) return;
  if (real(path.dirname(file)) !== real(allowed)) {
    console.error(`Ignored browser message outside ${allowed}: ${file}`);
    return;
  }
  const resultFile = file.replace(/\.json$/, '.result');
  const respond = result => { fs.writeFileSync(resultFile + '.tmp', JSON.stringify(result)); fs.renameSync(resultFile + '.tmp', resultFile); };
  try {
    if (fs.statSync(file).size > 1024 * 1024) throw new Error('Browser message too large');
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    fs.unlinkSync(file);
    await rpc('add', {url: data.url, headers: data.headers, start: data.auto_start !== false, source: 'browser'});
    respond({ok: true});
    send('toast', {kind: 'ok', text: 'لینک مرورگر به دانلودها اضافه شد.'});
    const name = decodeURIComponent((new URL(data.url).pathname.split('/').pop() || '').slice(0, 120));
    notify('دانلود به SDM اضافه شد', name || data.url, showWindow);
  } catch (error) {
    respond({ok: false, error: error.message, safe_to_resume: error.safeToResume === true});
    send('toast', {kind: 'error', text: error.message});
  }
}

// ---- IPC ----------------------------------------------------------------
function handle(channel, fn) {
  ipcMain.handle(channel, (event, params) => {
    if (!win || event.sender !== win.webContents || event.senderFrame !== win.webContents.mainFrame) throw new Error('Invalid sender');
    return fn(params || {});
  });
}

function registerIpc() {
  for (const method of ['snapshot', 'probe', 'add', 'command', 'delete', 'schedule', 'update_url', 'settings', 'network', 'test_url']) {
    handle(method, params => rpc(method, params));
  }
  handle('folder', async ({initial}) => {
    const result = await dialog.showOpenDialog(win, {defaultPath: initial || undefined, properties: ['openDirectory', 'createDirectory']});
    return result.canceled ? null : result.filePaths[0];
  });
  handle('reveal', ({path: target}) => {
    if (fs.existsSync(target)) shell.showItemInFolder(target);
    else if (fs.existsSync(path.dirname(target))) shell.openPath(path.dirname(target));
    else throw new Error('پوشه این فایل دیگر وجود ندارد.');
  });
  handle('open', async ({path: target}) => {
    if (!fs.existsSync(target)) throw new Error('فایل پیدا نشد؛ ممکن است جابه‌جا یا حذف شده باشد.');
    const error = await shell.openPath(target);
    if (error) throw new Error(error);
  });
  handle('clipboard', () => clipboard.readText().trim().slice(0, 4096));
  handle('notify', ({title, body}) => notify(String(title || 'SDM'), String(body || '')));
  handle('theme', ({dark}) => setOverlayTheme(!!dark));
  handle('integration', () => integration.status(resources, installDir));
  handle('extension', () => {
    const {extension} = integration.locations(resources, installDir);
    shell.openPath(extension);
    return extension;
  });
  handle('repair', async () => {
    if (!app.isPackaged) throw new Error('ترمیم اتصال فقط در نسخه نصب‌شده انجام می‌شود.');
    const result = integration.repair(resources, installDir, process.execPath);
    const ping = await integration.probe(resources, installDir);
    return {...result, ping};
  });
  handle('external', ({url}) => { if (/^https?:\/\//.test(url)) shell.openExternal(url); });
  handle('version', () => app.getVersion());
  // Setup wizard.
  handle('copy', ({text}) => { clipboard.writeText(String(text || '').slice(0, 4096)); });
  handle('browsers', () => integration.installedBrowsers().map(({id, name, page}) => ({id, name, page})));
  handle('openBrowser', ({id}) => {
    const browser = integration.installedBrowsers().find(b => b.id === id);
    if (!browser) throw new Error('این مرورگر روی سیستم پیدا نشد.');
    clipboard.writeText(browser.page);
    spawn(browser.exe, [], {detached: true, stdio: 'ignore'}).unref();
    return browser.page;
  });
  handle('extensionStatus', () => integration.extensionStatus(resources, installDir));
  handle('extensionPath', () => integration.locations(resources, installDir).extension);
  handle('setupSeen', () => integration.setupSeen());
  handle('markSetupSeen', () => integration.markSetupSeen());
}

// ---- lifecycle ------------------------------------------------------------
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.setAppUserModelId('com.surena.sdm.desktop');
  app.on('second-instance', (_event, argv) => {
    if (messageFile(argv)) incoming(argv); else showWindow();
  });
  app.whenReady().then(() => {
    startBackend();
    registerIpc();
    createWindow();
    createTray();
    if (app.isPackaged) {
      // Self-heal browser integration on every start (cheap, idempotent).
      try { integration.repair(resources, installDir, process.execPath); } catch (error) { send('toast', {kind: 'error', text: error.message}); }
    }
    win.webContents.once('did-finish-load', () => incoming(process.argv));
  });
  app.on('window-all-closed', () => {});
  app.on('before-quit', event => {
    quitting = true;
    if (!backend || backend.exitCode !== null) return;
    event.preventDefault();
    backend.stdin.end(JSON.stringify({id: ++serial, method: 'shutdown'}) + '\n');
    const timeout = setTimeout(() => { backend.kill(); app.exit(0); }, 20000);
    backend.once('exit', () => { clearTimeout(timeout); app.exit(0); });
  });
}

// Browser integration: native-messaging registration, diagnostics and a live ping.
// Manifests always carry an absolute host path and are written next to the
// unpacked extension the browser loads, so there is one source of truth.
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync, spawn} = require('node:child_process');

const HOST_NAME = 'com.surena.sdm';
const CHROMIUM_BROWSERS = [
  ['Chrome', 'Google\\Chrome'],
  ['Edge', 'Microsoft\\Edge'],
  ['Brave', 'BraveSoftware\\Brave-Browser'],
  ['Chromium', 'Chromium'],
  ['Vivaldi', 'Vivaldi'],
  ['Opera', 'Opera Software'],
  ['Yandex', 'Yandex\\YandexBrowser'],
];

function locations(resources, installDir) {
  const host = path.join(resources, 'backend', 'SDMNativeHost.exe');
  // The installer places the extension at <install>\browser_extension (the
  // folder users load unpacked); fall back to the copy inside resources.
  const candidates = [path.join(installDir, 'browser_extension'), path.join(resources, 'browser_extension')];
  const extension = candidates.find(dir => fs.existsSync(path.join(dir, 'manifest.json'))) || candidates[0];
  return {host, extension, manifests: path.join(extension, 'native_host')};
}

function regQuery(key) {
  try {
    const output = execFileSync('reg.exe', ['query', `HKCU\\${key}`, '/ve'], {windowsHide: true, encoding: 'utf8'});
    const match = /REG_SZ\s+(.+)\s*$/m.exec(output);
    return match ? match[1].trim() : null;
  } catch {
    return null;
  }
}

function regSet(key, value) {
  execFileSync('reg.exe', ['add', `HKCU\\${key}`, '/ve', '/t', 'REG_SZ', '/d', value, '/f'], {windowsHide: true});
}

function writeManifests(loc) {
  const chromium = JSON.parse(fs.readFileSync(path.join(loc.manifests, 'chromium.json'), 'utf8'));
  const firefox = JSON.parse(fs.readFileSync(path.join(loc.manifests, 'firefox.json'), 'utf8'));
  chromium.path = loc.host;
  firefox.path = loc.host;
  const files = {chromium: path.join(loc.manifests, 'chromium.json'), firefox: path.join(loc.manifests, 'firefox.json')};
  fs.writeFileSync(files.chromium, JSON.stringify(chromium, null, 2));
  fs.writeFileSync(files.firefox, JSON.stringify(firefox, null, 2));
  return files;
}

function repair(resources, installDir, executable) {
  const loc = locations(resources, installDir);
  if (!fs.existsSync(loc.host)) throw new Error('فایل اتصال مرورگر (SDMNativeHost.exe) پیدا نشد. SDM را دوباره نصب کنید.');
  fs.writeFileSync(path.join(path.dirname(loc.host), 'sdm-launch.json'), JSON.stringify({executable}));
  const files = writeManifests(loc);
  for (const [, key] of CHROMIUM_BROWSERS) regSet(`Software\\${key}\\NativeMessagingHosts\\${HOST_NAME}`, files.chromium);
  regSet(`Software\\Mozilla\\NativeMessagingHosts\\${HOST_NAME}`, files.firefox);
  return status(resources, installDir);
}

function readManifest(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    return null;
  }
}

function status(resources, installDir) {
  const loc = locations(resources, installDir);
  const browsers = CHROMIUM_BROWSERS.map(([name, key]) => {
    const manifestPath = regQuery(`Software\\${key}\\NativeMessagingHosts\\${HOST_NAME}`);
    const manifest = manifestPath && readManifest(manifestPath);
    const hostPath = manifest && manifest.path && (path.isAbsolute(manifest.path) ? manifest.path : path.resolve(path.dirname(manifestPath), manifest.path));
    return {
      name, registered: !!manifestPath, manifestPath,
      ok: !!(manifest && manifest.name === HOST_NAME && hostPath && fs.existsSync(hostPath)),
    };
  });
  return {extensionDir: loc.extension, host: loc.host, hostExists: fs.existsSync(loc.host), browsers};
}

// Talk to the host exactly like a browser does: 4-byte length + JSON.
function probe(resources, installDir) {
  const {host} = locations(resources, installDir);
  return new Promise((resolve, reject) => {
    const child = spawn(host, ['chrome-extension://kakebklddibdphkjnlpggjhdiclodpnh/'], {windowsHide: true});
    const timer = setTimeout(() => { child.kill(); reject(new Error('واسط مرورگر پاسخ نداد.')); }, 15000);
    const chunks = [];
    child.stdout.on('data', chunk => chunks.push(chunk));
    child.on('error', error => { clearTimeout(timer); reject(error); });
    child.on('close', () => {
      clearTimeout(timer);
      try {
        const buffer = Buffer.concat(chunks);
        const result = JSON.parse(buffer.subarray(4, 4 + buffer.readUInt32LE(0)).toString('utf8'));
        if (!result.ok) throw new Error(result.error || 'Host unavailable');
        resolve(result);
      } catch (error) {
        reject(error);
      }
    });
    const data = Buffer.from(JSON.stringify({type: 'ping'}));
    const size = Buffer.alloc(4);
    size.writeUInt32LE(data.length);
    child.stdin.end(Buffer.concat([size, data]));
  });
}

// Browsers installed for this user, with the address of their extensions page.
// Browsers ignore chrome://-style URLs passed on the command line, so the wizard
// opens the browser and puts this address on the clipboard instead.
function installedBrowsers() {
  const local = process.env.LOCALAPPDATA || '';
  const programs = [process.env.ProgramFiles, process.env['ProgramFiles(x86)'], local].filter(Boolean);
  const known = [
    ['chrome', 'Google Chrome', 'chrome://extensions', [['Google', 'Chrome', 'Application', 'chrome.exe']]],
    ['edge', 'Microsoft Edge', 'edge://extensions', [['Microsoft', 'Edge', 'Application', 'msedge.exe']]],
    ['brave', 'Brave', 'brave://extensions', [['BraveSoftware', 'Brave-Browser', 'Application', 'brave.exe']]],
    ['vivaldi', 'Vivaldi', 'vivaldi://extensions', [['Vivaldi', 'Application', 'vivaldi.exe']]],
    ['opera', 'Opera', 'opera://extensions', [['Programs', 'Opera', 'opera.exe'], ['Opera', 'opera.exe']]],
  ];
  const found = [];
  for (const [id, name, page, candidates] of known) {
    const exe = programs.flatMap(base => candidates.map(parts => path.join(base, ...parts))).find(file => fs.existsSync(file));
    if (exe) found.push({id, name, page, exe});
  }
  return found;
}

// Written by the native host when the extension says hello (install, reload, browser start).
function extensionStatus(resources, installDir) {
  const marker = path.join(process.env.LOCALAPPDATA || '', 'SurenaDownloadManager', 'browser', 'extension.json');
  let expected = '';
  try { expected = JSON.parse(fs.readFileSync(path.join(locations(resources, installDir).extension, 'manifest.json'), 'utf8')).version; } catch { /* dev layout */ }
  try {
    const record = JSON.parse(fs.readFileSync(marker, 'utf8'));
    return {connected: true, version: record.version || '', expected, browser: record.browser || '', at: record.at ? record.at * 1000 : null};
  } catch {
    return {connected: false, expected};
  }
}

// "Setup wizard already shown" lives with SDM's other data, not in Electron's
// localStorage (which is tied to the Windows profile, not to LOCALAPPDATA).
const setupFile = () => path.join(process.env.LOCALAPPDATA || '', 'SurenaDownloadManager', 'setup-wizard.json');
function setupSeen() {
  return fs.existsSync(setupFile());
}
function markSetupSeen() {
  fs.mkdirSync(path.dirname(setupFile()), {recursive: true});
  fs.writeFileSync(setupFile(), JSON.stringify({seen: true, at: Date.now()}));
}

module.exports = {repair, status, probe, locations, installedBrowsers, extensionStatus, setupSeen, markSetupSeen};

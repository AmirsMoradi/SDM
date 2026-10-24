// The only bridge between the sandboxed UI and the main process.
const {contextBridge, ipcRenderer} = require('electron');

const invoke = channel => params => ipcRenderer.invoke(channel, params);
const methods = ['snapshot', 'probe', 'add', 'command', 'delete', 'schedule', 'update_url', 'settings', 'network', 'test_url',
  'folder', 'reveal', 'open', 'clipboard', 'notify', 'theme', 'integration', 'extension', 'repair', 'external', 'version',
  'copy', 'browsers', 'openBrowser', 'extensionStatus', 'extensionPath', 'setupSeen', 'markSetupSeen'];

contextBridge.exposeInMainWorld('sdm', {
  ...Object.fromEntries(methods.map(name => [name, invoke(name)])),
  onToast: fn => {
    const listener = (_event, message) => fn(message);
    ipcRenderer.on('toast', listener);
    return () => ipcRenderer.removeListener('toast', listener);
  },
});

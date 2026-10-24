let current = decodeURIComponent(location.pathname).replace(/^\//, '').replace(/\/install\.html$/i, '').replaceAll('/', '\\');
document.getElementById('chromium-path').textContent = current;
document.getElementById('firefox-path').textContent = `${current}\\firefox\\manifest.json`;
const addresses = {chrome:'chrome://extensions', edge:'edge://extensions', brave:'brave://extensions', opera:'opera://extensions', vivaldi:'vivaldi://extensions'};
document.getElementById('browser').addEventListener('change', event => {
  document.getElementById('extensions-url').textContent = addresses[event.target.value];
});
document.querySelectorAll('button[data-copy]').forEach(button => {
  button.addEventListener('click', async () => {
    const target = document.getElementById(button.dataset.copy);
    try {
      await navigator.clipboard.writeText(target.textContent);
      document.getElementById('copy-status').textContent = 'کپی شد؛ اکنون در پنجره مقصد جای‌گذاری کنید.';
    } catch {
      const range = document.createRange(); range.selectNodeContents(target);
      const selection = window.getSelection(); selection.removeAllRanges(); selection.addRange(range);
      document.getElementById('copy-status').textContent = 'متن انتخاب شد؛ برای کپی Ctrl+C را بزنید.';
    }
  });
});

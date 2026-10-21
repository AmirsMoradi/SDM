const params = new URLSearchParams(location.search);
const downloadId = Number(params.get("id"));
const sdmButton = document.getElementById("sdm");
const browserButton = document.getElementById("browser");
const remember = document.getElementById("remember");
const status = document.getElementById("status");
let decided = false;

function formatBytes(value) {
  if (!value || value < 0) return "";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(units.length - 1, Math.floor(Math.log(value) / Math.log(1024)));
  return `${(value / 1024 ** index).toFixed(index ? 1 : 0)} ${units[index]}`;
}

// Turn native-messaging errors into something the user can act on.
function explain(error) {
  const text = String(error || "");
  if (/native messaging host not found/i.test(text)) {
    return ["SDM روی این سیستم ثبت نشده است.", "برنامه SDM را یک بار باز کنید تا اتصال مرورگر خودکار ثبت شود، سپس «تلاش دوباره» را بزنید. اگر حل نشد: SDM ← تنظیمات ← اتصال مرورگر ← ترمیم."];
  }
  if (/forbidden/i.test(text)) {
    return ["شناسه افزونه با SDM مطابقت ندارد.", "افزونه را از پوشه browser_extension داخل محل نصب SDM دوباره Load unpacked کنید."];
  }
  if (/exited|failed to start/i.test(text)) {
    return ["SDM اجرا نشد.", "SDM را دوباره نصب کنید یا یک بار به‌صورت دستی باز کنید."];
  }
  return ["SDM نتوانست این لینک را دریافت کند.", text];
}

function showStatus(title, detail, kind = "error") {
  status.hidden = false;
  status.className = kind === "info" ? "status info" : "status";
  status.replaceChildren();
  const strong = document.createElement("b");
  strong.textContent = title;
  status.append(strong, document.createTextNode(detail || ""));
}

chrome.downloads.search({id: downloadId}).then((items) => {
  const item = items[0];
  if (!item) {
    showStatus("اطلاعات دانلود پیدا نشد.", "");
    return;
  }
  const url = item.finalUrl || item.url;
  document.getElementById("filename").textContent = (item.filename || "").split(/[\\/]/).pop() || decodeURIComponent(new URL(url).pathname.split("/").pop() || "فایل دانلودی");
  document.getElementById("size").textContent = formatBytes(item.totalBytes || item.fileSize);
  document.getElementById("host").textContent = new URL(url).hostname;
  document.getElementById("url").textContent = url;
});

const note = params.get("note");
if (note) {
  const [title, detail] = explain(note);
  showStatus(title, " دانلود در مرورگر ادامه پیدا کرد. " + detail);
  sdmButton.textContent = "تلاش دوباره با SDM";
  browserButton.textContent = "بستن";
  decided = true;
}

async function choose(action) {
  if (action === "browser" && decided) {
    window.close();
    return;
  }
  sdmButton.disabled = true;
  browserButton.disabled = true;
  // The choice is made: closing this window while SDM checks the link must not
  // also send "continue in browser". The background falls back on its own if SDM fails.
  decided = true;
  if (action === "sdm") showStatus("در حال ارسال به SDM…", " لینک بررسی می‌شود؛ ممکن است چند ثانیه طول بکشد.", "info");
  if (remember.checked && action === "sdm") {
    try { await chrome.storage.local.set({mode: "sdm"}); } catch (_error) { /* optional */ }
  }
  const response = await chrome.runtime.sendMessage({type: "download-decision", downloadId, action});
  if (response && response.ok && !response.fallback) {
    window.close();
    return;
  }
  // The browser resumed the download as a fallback.
  const [title, detail] = explain(response && response.error);
  showStatus(title, " دانلود در مرورگر ادامه پیدا کرد. " + detail);
  sdmButton.textContent = "تلاش دوباره با SDM";
  browserButton.textContent = "بستن";
  sdmButton.disabled = false;
  browserButton.disabled = false;
}

sdmButton.addEventListener("click", () => choose("sdm"));
browserButton.addEventListener("click", () => choose("browser"));
window.addEventListener("pagehide", () => {
  if (!decided) chrome.runtime.sendMessage({type: "download-decision", downloadId, action: "browser"});
});

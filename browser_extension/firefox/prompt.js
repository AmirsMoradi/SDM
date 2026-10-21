const params = new URLSearchParams(location.search);
const downloadId = Number(params.get("id"));
const sdmButton = document.getElementById("sdm");
const browserButton = document.getElementById("browser");
const status = document.getElementById("status");
let decided = false;

browser.downloads.search({id: downloadId}).then((items) => {
  const item = items[0];
  if (!item) { status.textContent = "اطلاعات دانلود پیدا نشد."; return; }
  document.getElementById("filename").textContent = (item.filename || "فایل دانلودی").split(/[\\/]/).pop();
  document.getElementById("url").textContent = item.finalUrl || item.url;
});

async function choose(action) {
  sdmButton.disabled = true; browserButton.disabled = true;
  // Closing the window after choosing must not also send "continue in browser".
  decided = true;
  status.textContent = action === "sdm" ? "در حال اتصال به SDM…" : "";
  const response = await browser.runtime.sendMessage({type: "download-decision", downloadId, action});
  if (response && response.fallback) {
    decided = true;
    status.textContent = "دریافت در مرورگر ادامه پیدا کرد. SDM نتوانست این لینک را دریافت کند: " + (response.error || "");
    browserButton.disabled = false;
    browserButton.textContent = "بستن";
    return;
  }
  if (response && response.ok) { decided = true; window.close(); return; }
  status.textContent = `اتصال به SDM انجام نشد: ${(response && response.error) || "خطای نامشخص"}`;
  decided = false;
  sdmButton.disabled = false; browserButton.disabled = false;
}
sdmButton.addEventListener("click", () => choose("sdm"));
browserButton.addEventListener("click", () => choose("browser"));
window.addEventListener("pagehide", () => {
  if (!decided) browser.runtime.sendMessage({type: "download-decision", downloadId, action: "browser"});
});

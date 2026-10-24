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
  if (decided) { window.close(); return; }
  sdmButton.disabled = true; browserButton.disabled = true;
  status.textContent = "در حال بررسی انتقال…";
  try {
    const response = await browser.runtime.sendMessage({type: "download-decision", downloadId, action});
    if (response?.ok) {
      if (!response.fallback && !response.warning && !response.browserComplete) { window.close(); return; }
      decided = true;
      status.textContent = response.browserComplete ? "فایل قبلاً در مرورگر دریافت شده؛ دانلود مجدد انجام نشد." : response.warning || "دانلود فقط در مرورگر ادامه یافت. " + (response.error || "");
      browserButton.textContent = "بستن"; browserButton.disabled = false;
    } else status.textContent = response?.error || "ابتدا وضعیت فایل را در SDM بررسی کنید.";
  } catch (error) { status.textContent = "ارتباط قطع شد؛ ابتدا وضعیت فایل را در SDM بررسی کنید. " + error.message; }
}
sdmButton.addEventListener("click", () => choose("sdm"));
browserButton.addEventListener("click", () => choose("browser"));

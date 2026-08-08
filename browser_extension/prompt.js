const params = new URLSearchParams(location.search);
const downloadId = Number(params.get("id"));
const sdmButton = document.getElementById("sdm");
const browserButton = document.getElementById("browser");
const status = document.getElementById("status");
let decided = false;

chrome.downloads.search({id: downloadId}).then((items) => {
  const item = items[0];
  if (!item) {
    status.textContent = "اطلاعات دانلود پیدا نشد.";
    return;
  }
  const path = item.filename || "فایل دانلودی";
  document.getElementById("filename").textContent = path.split(/[\\/]/).pop();
  document.getElementById("url").textContent = item.finalUrl || item.url;
});

async function choose(action) {
  sdmButton.disabled = true;
  browserButton.disabled = true;
  status.textContent = action === "sdm" ? "در حال اتصال به SDM…" : "";
  const response = await chrome.runtime.sendMessage({
    type: "download-decision",
    downloadId,
    action
  });
  if (response && response.ok) {
    decided = true;
    window.close();
    return;
  }
  status.textContent = `اتصال به SDM انجام نشد: ${(response && response.error) || "خطای نامشخص"}`;
  sdmButton.disabled = false;
  browserButton.disabled = false;
}

sdmButton.addEventListener("click", () => choose("sdm"));
browserButton.addEventListener("click", () => choose("browser"));
window.addEventListener("pagehide", () => {
  if (!decided) {
    chrome.runtime.sendMessage({type: "download-decision", downloadId, action: "browser"});
  }
});

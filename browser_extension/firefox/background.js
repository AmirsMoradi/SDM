const HOST = "com.surena.sdm";

function isHttpUrl(url) {
  return typeof url === "string" && (url.startsWith("http://") || url.startsWith("https://"));
}

async function requestHeaders(url, tab, explicitReferrer = "") {
  const headers = {
    "User-Agent": navigator.userAgent,
    "Accept-Language": navigator.language || ""
  };
  const referrer = explicitReferrer || (tab && tab.url ? tab.url : "");
  if (isHttpUrl(referrer)) headers.Referer = referrer;
  try {
    const cookies = await browser.cookies.getAll({url});
    if (cookies.length) {
      headers.Cookie = cookies.map((cookie) => `${cookie.name}=${cookie.value}`).join("; ");
    }
  } catch (_error) {
    // Public downloads should still work when cookie access is unavailable.
  }
  return headers;
}

async function sendNative(url, tab, explicitReferrer = "") {
  const headers = await requestHeaders(url, tab, explicitReferrer);
  const response = await browser.runtime.sendNativeMessage(HOST, {
    url,
    auto_start: true,
    referrer: tab && tab.url ? tab.url : "",
    title: tab && tab.title ? tab.title : "",
    headers
  });
  if (!response || !response.ok) {
    throw new Error(response && response.error ? response.error : "SDM did not accept the download.");
  }
  return response;
}

async function resumeSafely(downloadId) {
  try { await browser.downloads.resume(downloadId); } catch (_error) { /* already resumed */ }
}

async function decide(downloadId, action) {
  const matches = await browser.downloads.search({id: downloadId});
  const item = matches[0];
  if (!item) return {ok: false, error: "Download not found."};
  if (action === "browser") {
    await resumeSafely(downloadId);
    return {ok: true};
  }
  const url = item.finalUrl || item.url;
  if (!isHttpUrl(url)) {
    await resumeSafely(downloadId);
    return {ok: false, error: "This URL cannot be sent to SDM."};
  }
  try {
    await sendNative(url, null, item.referrer || "");
    await browser.downloads.cancel(downloadId);
    await browser.downloads.erase({id: downloadId});
    return {ok: true};
  } catch (error) {
    return {ok: false, error: error instanceof Error ? error.message : String(error)};
  }
}

browser.runtime.onInstalled.addListener(async () => {
  await browser.contextMenus.removeAll();
  browser.contextMenus.create({
    id: "download-with-sdm",
    title: "Download with SDM",
    contexts: ["link", "video", "audio", "image"]
  });
});

browser.downloads.onCreated.addListener(async (item) => {
  if (!isHttpUrl(item.finalUrl || item.url) || item.byExtensionId === browser.runtime.id) return;
  try {
    await browser.downloads.pause(item.id);
    await browser.windows.create({
      url: browser.runtime.getURL(`prompt.html?id=${encodeURIComponent(item.id)}`),
      type: "popup", width: 510, height: 330, focused: true
    });
  } catch (_error) {
    await resumeSafely(item.id);
  }
});

browser.runtime.onMessage.addListener((message) => {
  if (!message || message.type !== "download-decision") return undefined;
  return decide(Number(message.downloadId), message.action);
});

browser.contextMenus.onClicked.addListener((info, tab) => {
  const url = info.linkUrl || info.srcUrl;
  if (isHttpUrl(url)) sendNative(url, tab).catch(() => undefined);
});
browser.action.onClicked.addListener((tab) => {
  if (isHttpUrl(tab.url)) sendNative(tab.url, tab).catch(() => undefined);
});

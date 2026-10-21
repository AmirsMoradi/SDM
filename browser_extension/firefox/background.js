const HOST = "com.surena.sdm";

// Keep only recent request context in memory. Never store authentication tokens.
const recentRequests = new Map();
function rememberRequest(details) {
  const headers = details.requestHeaders || [];
  const auth = headers.some(h => h.name.toLowerCase() === 'authorization');
  const safe = {};
  for (const h of headers) {
    const name = {'referer':'Referer','origin':'Origin','user-agent':'User-Agent','accept-language':'Accept-Language'}[h.name.toLowerCase()];
    if (name && h.value) safe[name] = h.value;
  }
  recentRequests.set(details.url, {headers:safe, browserOnly:auth || details.method !== 'GET', at:Date.now()});
  for (const [url,value] of recentRequests) if (Date.now()-value.at > 120000) recentRequests.delete(url);
  while (recentRequests.size > 200) recentRequests.delete(recentRequests.keys().next().value);
}
browser.webRequest.onBeforeSendHeaders.addListener(rememberRequest, {urls:['http://*/*','https://*/*']}, ['requestHeaders']);
function browserOnly(item) {
  const url = item.finalUrl || item.url;
  if (!isHttpUrl(url)) return true;
  const context = recentRequests.get(url) || recentRequests.get(item.url);
  if (context && Date.now()-context.at < 120000 && context.browserOnly) return true;
  const host = new URL(url).hostname;
  return host === 'chatgpt.com' || host.endsWith('.chatgpt.com') || host === 'chat.openai.com';
}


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
  const captured = recentRequests.get(url);
  if (captured && Date.now()-captured.at < 120000) Object.assign(headers, captured.headers);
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

// Downloads the user handed to SDM; a later "continue in browser" must not resume them.
const handedToSdm = new Set();

// SDM owns the download now: cancel() is a no-op on a finished download and
// erase() only clears history, so a copy that completed meanwhile is deleted.
async function discardBrowserCopy(downloadId) {
  const before = (await browser.downloads.search({id: downloadId}))[0];
  if (!before) return;
  if (before.state === "in_progress") {
    try { await browser.downloads.cancel(downloadId); } catch (_error) { /* finished meanwhile */ }
  }
  const after = (await browser.downloads.search({id: downloadId}))[0];
  if (after && after.state === "complete") {
    try { await browser.downloads.removeFile(downloadId); } catch (_error) { /* already gone */ }
  }
  try { await browser.downloads.erase({id: downloadId}); } catch (_error) { /* already erased */ }
}

async function decide(downloadId, action) {
  const matches = await browser.downloads.search({id: downloadId});
  const item = matches[0];
  if (!item) return {ok: false, error: "Download not found."};
  if (action === "browser" || browserOnly(item)) {
    if (handedToSdm.has(downloadId)) return {ok: true, ignored: true};
    await resumeSafely(downloadId);
    return {ok: true};
  }
  const url = item.finalUrl || item.url;
  if (!isHttpUrl(url)) {
    await resumeSafely(downloadId);
    return {ok: false, error: "This URL cannot be sent to SDM."};
  }
  handedToSdm.add(downloadId);
  if (handedToSdm.size > 500) handedToSdm.delete(handedToSdm.values().next().value);
  try { await browser.downloads.pause(downloadId); } catch (_error) { /* finished or not pausable */ }
  try {
    await sendNative(url, null, item.referrer || "");
  } catch (error) {
    handedToSdm.delete(downloadId);
    await resumeSafely(downloadId);
    return {ok: true, fallback: true, error: error instanceof Error ? error.message : String(error)};
  }
  await discardBrowserCopy(downloadId);
  return {ok: true};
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
  if (browserOnly(item)) return;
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

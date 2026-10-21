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
chrome.webRequest.onBeforeSendHeaders.addListener(rememberRequest, {urls:['http://*/*','https://*/*']}, ['requestHeaders', 'extraHeaders']);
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
    const cookies = await chrome.cookies.getAll({url});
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
  return new Promise((resolve, reject) => {
    chrome.runtime.sendNativeMessage(HOST, {
      url,
      auto_start: true,
      referrer: tab && tab.url ? tab.url : "",
      title: tab && tab.title ? tab.title : "",
      headers
    }, (response) => {
      const error = chrome.runtime.lastError;
      if (error) {
        reject(new Error(error.message));
      } else if (!response || !response.ok) {
        reject(new Error(response && response.error ? response.error : "SDM did not accept the download."));
      } else {
        resolve(response);
      }
    });
  });
}

async function resumeSafely(downloadId) {
  try {
    await chrome.downloads.resume(downloadId);
  } catch (_error) {
    // The browser may already have resumed or completed this item.
  }
}

// Downloads the user handed to SDM. A later "continue in browser" (for example
// the prompt closing while SDM is still checking the link) must not resume them.
const handedToSdm = new Set();

// SDM has the download now, so the browser copy must not survive in any state.
// cancel() is a silent no-op on a finished download and erase() only clears the
// history entry, so a copy that completed meanwhile has to be deleted from disk.
async function discardBrowserCopy(downloadId) {
  const before = (await chrome.downloads.search({id: downloadId}))[0];
  if (!before) return;
  if (before.state === "in_progress") {
    try { await chrome.downloads.cancel(downloadId); } catch (_error) { /* finished meanwhile */ }
  }
  const after = (await chrome.downloads.search({id: downloadId}))[0];
  if (after && after.state === "complete") {
    try { await chrome.downloads.removeFile(downloadId); } catch (_error) { /* already gone */ }
  }
  try { await chrome.downloads.erase({id: downloadId}); } catch (_error) { /* already erased */ }
}

async function decide(downloadId, action) {
  const matches = await chrome.downloads.search({id: downloadId});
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
  // Hold the browser copy while SDM takes over (it may be running after a fallback).
  try { await chrome.downloads.pause(downloadId); } catch (_error) { /* finished or not pausable */ }
  try {
    await sendNative(url, null, item.referrer || "");
  } catch (error) {
    handedToSdm.delete(downloadId);
    await resumeSafely(downloadId);
    return {ok: true, fallback: true, error: error instanceof Error ? error.message : String(error)};
  }
  // From here on SDM owns the download; cleanup problems are not an SDM failure.
  await discardBrowserCopy(downloadId);
  return {ok: true};
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "download-with-sdm",
      title: "Download with SDM",
      contexts: ["link", "video", "audio", "image"]
    });
  });
});

async function preference() {
  try {
    const stored = await chrome.storage.local.get({mode: "ask"});
    return stored.mode === "sdm" ? "sdm" : "ask";
  } catch (_error) {
    return "ask";
  }
}

async function showPrompt(downloadId, note = "") {
  const query = new URLSearchParams({id: String(downloadId)});
  if (note) query.set("note", note);
  await chrome.windows.create({
    url: chrome.runtime.getURL(`prompt.html?${query}`),
    type: "popup",
    width: 520,
    height: 400,
    focused: true
  });
}

chrome.downloads.onCreated.addListener(async (item) => {
  if (!isHttpUrl(item.finalUrl || item.url) || item.byExtensionId === chrome.runtime.id) return;
  if (browserOnly(item)) return;
  try {
    await chrome.downloads.pause(item.id);
    if (await preference() === "sdm") {
      const result = await decide(item.id, "sdm");
      // The browser already continued; offer a retry only when SDM failed.
      if (result && result.fallback) await showPrompt(item.id, result.error || "");
      return;
    }
    await showPrompt(item.id);
  } catch (_error) {
    await resumeSafely(item.id);
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message && message.type === "ping-sdm") {
    new Promise((resolve) => chrome.runtime.sendNativeMessage(HOST, {type: "ping"}, (response) => {
      const error = chrome.runtime.lastError;
      resolve(error ? {ok: false, error: error.message} : (response || {ok: false, error: "No response"}));
    })).then(sendResponse);
    return true;
  }
  if (!message || message.type !== "download-decision") return false;
  decide(Number(message.downloadId), message.action).then(sendResponse).catch((error) => {
    sendResponse({ok: false, error: error instanceof Error ? error.message : String(error)});
  });
  return true;
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  const url = info.linkUrl || info.srcUrl;
  if (isHttpUrl(url)) sendNative(url, tab).catch(() => undefined);
});

chrome.action.onClicked.addListener((tab) => {
  if (isHttpUrl(tab.url)) sendNative(tab.url, tab).catch(() => undefined);
});

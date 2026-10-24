importScripts("handoff.js");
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
        const failure = new Error(error.message);
        failure.safeToResume = /host not found|forbidden|failed to start/i.test(error.message);
        reject(failure);
      } else if (!response || !response.ok) {
        const failure = new Error(response && response.error ? response.error : "SDM did not accept the download.");
        failure.safeToResume = response?.safe_to_resume === true;
        reject(failure);
      } else {
        resolve(response);
      }
    });
  });
}

const handoff = new DownloadHandoff(chrome, sendNative, browserOnly);
const decide = (id, action) => handoff.choose(id, action);
chrome.windows.onRemoved.addListener(id => { handoff.closed(id).catch(() => {}); });

// Tell SDM this extension is installed and can reach it (shown in SDM's setup wizard).
function announce() {
  const brands = (navigator.userAgentData && navigator.userAgentData.brands || []).map(b => b.brand);
  const browserName = brands.find(b => /Edge|Opera|Brave|Vivaldi|Yandex/i.test(b)) || brands.find(b => /Chrome|Chromium/i.test(b)) || "Chromium";
  chrome.runtime.sendNativeMessage(HOST, {type: "hello", version: chrome.runtime.getManifest().version, browser: browserName}, () => {
    void chrome.runtime.lastError; // SDM not installed yet: nothing to announce to.
  });
}
chrome.runtime.onInstalled.addListener(announce);
if (chrome.runtime.onStartup) chrome.runtime.onStartup.addListener(announce);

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
  const prompt = await chrome.windows.create({
    url: chrome.runtime.getURL(`prompt.html?${query}`),
    type: "popup",
    width: 520,
    height: 400,
    focused: true
  });
  await handoff.track(downloadId, prompt.id);
}

chrome.downloads.onCreated.addListener(async (item) => {
  if (!isHttpUrl(item.finalUrl || item.url) || item.byExtensionId === chrome.runtime.id) return;
  if (browserOnly(item)) return;
  const prepared = await handoff.prepare(item.id, item.finalUrl || item.url);
  if (prepared.duplicate) {
    // Same link again while it is being handled: bring the existing prompt forward.
    if (prepared.windowId) chrome.windows.update(prepared.windowId, {focused: true}).catch(() => {});
    return;
  }
  if (!prepared.prompt) return;
  try {
    if (await preference() === "sdm") {
      const result = await decide(item.id, "sdm");
      if (result.fallback || result.pending || result.warning) await showPrompt(item.id, result.error || result.warning || "");
      return;
    }
    await showPrompt(item.id);
  } catch (_error) {
    await decide(item.id, "dismiss");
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

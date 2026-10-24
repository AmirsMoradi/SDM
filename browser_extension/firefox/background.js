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
  let response;
  try { response = await browser.runtime.sendNativeMessage(HOST, {
    url,
    auto_start: true,
    referrer: tab && tab.url ? tab.url : "",
    title: tab && tab.title ? tab.title : "",
    headers
  }); } catch (error) {
    error.safeToResume = /host not found|forbidden|failed to start|No such native application/i.test(error.message);
    throw error;
  }
  if (!response || !response.ok) {
    const failure = new Error(response && response.error ? response.error : "SDM did not accept the download.");
    failure.safeToResume = response?.safe_to_resume === true;
    throw failure;
  }
  return response;
}

const handoff = new DownloadHandoff(browser, sendNative, browserOnly);
const decide = (id, action) => handoff.choose(id, action);
browser.windows.onRemoved.addListener(id => { handoff.closed(id).catch(() => {}); });

// Tell SDM this extension is installed and can reach it (shown in SDM's setup wizard).
function announce() {
  browser.runtime.sendNativeMessage(HOST, {type: "hello", version: browser.runtime.getManifest().version, browser: "Firefox"}).catch(() => {});
}
browser.runtime.onInstalled.addListener(announce);
if (browser.runtime.onStartup) browser.runtime.onStartup.addListener(announce);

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
  const prepared = await handoff.prepare(item.id, item.finalUrl || item.url);
  if (prepared.duplicate) {
    // Same link again while it is being handled: bring the existing prompt forward.
    if (prepared.windowId) browser.windows.update(prepared.windowId, {focused: true}).catch(() => {});
    return;
  }
  if (!prepared.prompt) return;
  try {
    const prompt = await browser.windows.create({
      url: browser.runtime.getURL(`prompt.html?id=${encodeURIComponent(item.id)}`),
      type: "popup", width: 510, height: 330, focused: true
    });
    await handoff.track(item.id, prompt.id);
  } catch (_error) {
    await decide(item.id, "dismiss");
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

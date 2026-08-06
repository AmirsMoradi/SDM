const HOST = "com.surena.sdm";

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "download-with-sdm",
    title: "Download with SDM",
    contexts: ["link", "video", "audio", "image"]
  });
});

function send(url, tab) {
  if (!url || !(url.startsWith("http://") || url.startsWith("https://"))) return;
  chrome.runtime.sendNativeMessage(HOST, {
    url: url,
    referrer: tab && tab.url ? tab.url : "",
    title: tab && tab.title ? tab.title : ""
  }, () => void chrome.runtime.lastError);
}

chrome.contextMenus.onClicked.addListener((info, tab) => {
  send(info.linkUrl || info.srcUrl, tab);
});

chrome.action.onClicked.addListener((tab) => send(tab.url, tab));

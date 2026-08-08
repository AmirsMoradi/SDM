const HOST = "com.surena.sdm";

function isHttpUrl(url) {
  return typeof url === "string" && (url.startsWith("http://") || url.startsWith("https://"));
}

function sendNative(url, tab) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendNativeMessage(HOST, {
      url,
      auto_start: true,
      referrer: tab && tab.url ? tab.url : "",
      title: tab && tab.title ? tab.title : ""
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

async function decide(downloadId, action) {
  const matches = await chrome.downloads.search({id: downloadId});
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
    await sendNative(url, null);
    await chrome.downloads.cancel(downloadId);
    await chrome.downloads.erase({id: downloadId});
    return {ok: true};
  } catch (error) {
    return {ok: false, error: error instanceof Error ? error.message : String(error)};
  }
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

chrome.downloads.onCreated.addListener(async (item) => {
  if (!isHttpUrl(item.finalUrl || item.url) || item.byExtensionId === chrome.runtime.id) return;
  try {
    await chrome.downloads.pause(item.id);
    await chrome.windows.create({
      url: chrome.runtime.getURL(`prompt.html?id=${encodeURIComponent(item.id)}`),
      type: "popup",
      width: 510,
      height: 330,
      focused: true
    });
  } catch (_error) {
    await resumeSafely(item.id);
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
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

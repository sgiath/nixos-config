importScripts("url_policy.js");

const NATIVE_HOST = "@nativeHostName@";
const EXEMPT_TABS_KEY = "exemptTabIds";

// Tabs allowed to stay in this profile for their lifetime (Matrix auth popups
// and failed/fallback handoffs), persisted across MV3 service worker restarts.
const exemptTabIds = new Set();
const removedTabIds = new Set();
const inFlightTabIds = new Set();
const closingTabIds = new Set();
const pendingFallbacks = [];

async function persistExemptTabs() {
  try {
    await chrome.storage.session.set({ [EXEMPT_TABS_KEY]: Array.from(exemptTabIds) });
  } catch {
    // Session storage unavailable; in-memory set remains authoritative while awake.
  }
}

async function loadExemptTabs() {
  try {
    const [stored, openTabs] = await Promise.all([
      chrome.storage.session.get(EXEMPT_TABS_KEY),
      chrome.tabs.query({}),
    ]);
    const openIds = new Set(openTabs.map((tab) => tab.id));
    let pruned = false;
    for (const id of stored[EXEMPT_TABS_KEY] || []) {
      if (openIds.has(id) && !removedTabIds.has(id)) {
        exemptTabIds.add(id);
      } else {
        pruned = true;
      }
    }
    if (pruned) {
      await persistExemptTabs();
    }
  } catch {
    // Session storage unavailable; continue with in-memory set.
  }
}

const exemptTabsReady = loadExemptTabs();
let persistQueue = Promise.resolve();

function originContentSettingPattern(origin) {
  const parsed = new URL(origin);
  const port = parsed.port || (parsed.protocol === "https:" ? "443" : "80");
  return `${parsed.protocol}//${parsed.hostname}:${port}/*`;
}

function allowCinnyNotifications() {
  if (!chrome.contentSettings?.notifications) return;
  const primaryPattern = originContentSettingPattern(globalThis.CINNY_ORIGIN);
  chrome.contentSettings.notifications.get(
    { primaryUrl: `${globalThis.CINNY_ORIGIN}/` },
    (details) => {
      if (chrome.runtime.lastError) {
        console.error(
          "cinny-open-external: failed to query notification setting:",
          chrome.runtime.lastError.message,
        );
        return;
      }
      if (details?.setting === "allow") return;
      chrome.contentSettings.notifications.set(
        {
          primaryPattern,
          setting: "allow",
        },
        () => {
          if (chrome.runtime.lastError) {
            console.error(
              "cinny-open-external: failed to allow notifications:",
              chrome.runtime.lastError.message,
            );
          }
        },
      );
    },
  );
}

allowCinnyNotifications();
chrome.runtime.onInstalled.addListener(allowCinnyNotifications);
chrome.runtime.onStartup.addListener(allowCinnyNotifications);

function enqueuePersistExemptTabs() {
  persistQueue = persistQueue.then(async () => {
    await exemptTabsReady;
    await persistExemptTabs();
  });
  return persistQueue;
}

async function markExemptTab(tabId) {
  if (typeof tabId !== "number" || tabId < 0) return;
  removedTabIds.delete(tabId);
  const added = !exemptTabIds.has(tabId);
  exemptTabIds.add(tabId);
  if (added) {
    await enqueuePersistExemptTabs();
  } else {
    await persistQueue;
  }
}

async function unmarkExemptTab(tabId) {
  removedTabIds.add(tabId);
  const hadSync = exemptTabIds.delete(tabId);
  await exemptTabsReady;
  const hadAfterLoad = exemptTabIds.delete(tabId);
  if (hadSync || hadAfterLoad) {
    await enqueuePersistExemptTabs();
  }
}

function isCinnySender(sender) {
  if (!sender?.tab || typeof sender.url !== "string") return false;
  try {
    return new URL(sender.url).origin === globalThis.CINNY_ORIGIN;
  } catch {
    return false;
  }
}

function openExternal(url) {
  return new Promise((resolve) => {
    chrome.runtime.sendNativeMessage(NATIVE_HOST, { url }, (response) => {
      if (chrome.runtime.lastError) {
        const error = chrome.runtime.lastError.message || "native messaging failed";
        console.error("cinny-open-external:", error);
        resolve({ ok: false, error });
        return;
      }
      if (!response || response.ok !== true) {
        const error = response?.error || "native host rejected url";
        console.error("cinny-open-external:", error);
        resolve({ ok: false, error });
        return;
      }
      resolve({ ok: true });
    });
  });
}

function claimPendingFallback(url) {
  const index = pendingFallbacks.findIndex((entry) => entry.url === url);
  if (index === -1) return false;
  pendingFallbacks.splice(index, 1);
  return true;
}

async function openFallbackWindow(url) {
  const entry = { url };
  pendingFallbacks.push(entry);
  try {
    const win = await chrome.windows.create({ url, type: "normal" });
    await Promise.all(
      (win.tabs || [])
        .filter((tab) => typeof tab.id === "number")
        .map((tab) => markExemptTab(tab.id)),
    );
  } catch (err) {
    console.error("cinny-open-external: fallback window failed:", err);
  } finally {
    const index = pendingFallbacks.indexOf(entry);
    if (index !== -1) {
      pendingFallbacks.splice(index, 1);
    }
  }
}

async function closeExternalTab(tabId, windowId) {
  closingTabIds.add(tabId);
  try {
    const win = await chrome.windows.get(windowId, { populate: true });
    if (win.type === "app") return;
    const remaining = (win.tabs || []).filter(
      (tab) => tab.id !== tabId && !closingTabIds.has(tab.id),
    );
    if (remaining.length === 0) {
      await chrome.windows.remove(win.id);
    } else {
      await chrome.tabs.remove(tabId);
    }
  } catch {
    // Tab or window may already be closed.
  }
}

async function maybeHandleExternalTab(tabId, rawUrl) {
  if (typeof tabId !== "number" || tabId < 0) return;

  if (globalThis.cinnyIsMatrixAuthUrl(rawUrl)) {
    await markExemptTab(tabId);
    return;
  }

  const url = globalThis.cinnyIsExternalHttpUrl(rawUrl);
  if (
    !url ||
    exemptTabIds.has(tabId) ||
    inFlightTabIds.has(tabId) ||
    closingTabIds.has(tabId)
  ) {
    return;
  }

  if (claimPendingFallback(url)) {
    await markExemptTab(tabId);
    return;
  }

  inFlightTabIds.add(tabId);
  try {
    await exemptTabsReady;
    if (exemptTabIds.has(tabId)) {
      return;
    }
    const tab = await chrome.tabs.get(tabId);
    const win = await chrome.windows.get(tab.windowId);
    if (win.type === "app") {
      return;
    }
    const result = await openExternal(url);
    if (result.ok) {
      await closeExternalTab(tabId, tab.windowId);
    } else {
      await markExemptTab(tabId);
    }
  } catch {
    // Tab or window vanished before handoff completed.
  } finally {
    inFlightTabIds.delete(tabId);
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type !== "openExternal") return false;
  const url = isCinnySender(sender) ? globalThis.cinnyIsExternalHttpUrl(message.url) : null;
  if (!url) {
    sendResponse({ ok: false, error: "invalid url" });
    return false;
  }
  openExternal(url).then(async (result) => {
    if (!result.ok) {
      await openFallbackWindow(url);
    }
    sendResponse(result);
  });
  return true;
});

chrome.webNavigation.onCreatedNavigationTarget.addListener((details) => {
  maybeHandleExternalTab(details.tabId, details.url);
});

chrome.webNavigation.onBeforeNavigate.addListener((details) => {
  if (details.frameId === 0) {
    maybeHandleExternalTab(details.tabId, details.url);
  }
});

chrome.tabs.onCreated.addListener((tab) => {
  maybeHandleExternalTab(tab.id, tab.pendingUrl || tab.url);
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  const url = changeInfo.url || tab.pendingUrl;
  if (url) {
    maybeHandleExternalTab(tabId, url);
  }
});

chrome.tabs.onRemoved.addListener((tabId) => {
  inFlightTabIds.delete(tabId);
  closingTabIds.delete(tabId);
  unmarkExemptTab(tabId);
});

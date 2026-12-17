const API_URL = "http://127.0.0.1:5000/api/active-tab";
const ALARM_NAME = "wellbeing-keepalive";

function extractDomain(rawUrl) {
  if (!rawUrl) return "";
  try {
    const parsed = new URL(rawUrl);
    if (parsed.protocol === "http:" || parsed.protocol === "https:") {
      return parsed.hostname.replace(/^www\./i, "").toLowerCase();
    }
    if (parsed.protocol === "file:") {
      return "local-file";
    }
    return "";
  } catch {
    return "";
  }
}

async function sendActiveTab(reason) {
  try {
    const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    if (!tabs || !tabs.length) return;
    const tab = tabs[0];

    const payload = tab.incognito
      ? { domain: "", title: "", incognito: true, reason }
      : {
          domain: extractDomain(tab.url || tab.pendingUrl || ""),
          title: (tab.title || "").slice(0, 240),
          incognito: false,
          reason,
        };

    await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    // Local server may not be running yet; ignore quietly
  }
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create(ALARM_NAME, { periodInMinutes: 1 });
  sendActiveTab("installed");
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create(ALARM_NAME, { periodInMinutes: 1 });
  sendActiveTab("startup");
});

chrome.tabs.onActivated.addListener(() => {
  sendActiveTab("activated");
});

chrome.tabs.onUpdated.addListener((_tabId, changeInfo, tab) => {
  if (tab.active && (changeInfo.url || changeInfo.title || changeInfo.status === "complete")) {
    sendActiveTab("updated");
  }
});

chrome.windows.onFocusChanged.addListener((windowId) => {
  if (windowId !== chrome.windows.WINDOW_ID_NONE) {
    sendActiveTab("focus");
  }
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM_NAME) {
    sendActiveTab("keepalive");
  }
});

/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Tech-Web MV3 Shell Bridge - Service Worker (no remote debugging port required) */
importScripts("config.js");

const BRIDGE = (typeof TECHWEB_BRIDGE_URL === "string" && TECHWEB_BRIDGE_URL)
  ? TECHWEB_BRIDGE_URL
  : "http://127.0.0.1:19223";
const IS_CHILD = (typeof TECHWEB_IS_CHILD === "boolean") ? TECHWEB_IS_CHILD : false;
const BLOCK_INTERNAL = (typeof TECHWEB_BLOCK_INTERNAL === "boolean") ? TECHWEB_BLOCK_INTERNAL : true;
const HOME_URL = (typeof TECHWEB_HOME_URL === "string" && TECHWEB_HOME_URL)
  ? TECHWEB_HOME_URL
  : "https://www.google.com";

const BLOCKED_INTERNAL_PREFIXES = [
  "chrome://settings",
  "chrome://extensions",
  "chrome://flags",
  "chrome://policy",
  "chrome://inspect",
  "chrome://net-internals",
  "chrome://chrome-urls",
  "chrome-extension://",
  "view-source:"
];

let polling = false;
const lastLoggedUrlByTab = new Map();

function isBlockedInternalUrl(u) {
  if (!IS_CHILD || !BLOCK_INTERNAL || !u) return false;
  const low = String(u).trim().toLowerCase();
  return BLOCKED_INTERNAL_PREFIXES.some((p) => low.startsWith(p));
}

async function postJson(path, body) {
  try {
    await fetch(BRIDGE + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    });
  } catch (e) {
    // Bridge may be restarting
  }
}

async function pushTabsState() {
  try {
    const allTabs = await chrome.tabs.query({ currentWindow: true });
    const active = allTabs.find((t) => t.active) || allTabs[0] || null;
    const tabs = allTabs.map((t) => ({
      id: String(t.id),
      title: String(t.title || t.url || "Tab").slice(0, 60),
      url: String(t.url || ""),
      active: !!(active && t.id === active.id)
    }));
    await postJson("/ext/state", {
      url: active ? String(active.url || "") : "",
      title: active ? String(active.title || "Tech-Web") : "Tech-Web",
      canGoBack: true,
      canGoForward: true,
      tabs
    });
  } catch (e) {
    // Ignore transient query errors
  }
}

async function getActiveTab() {
  const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
  return tabs && tabs.length ? tabs[0] : null;
}

async function executeCommand(cmd) {
  if (!cmd || !cmd.action) return;
  const tab = await getActiveTab();
  try {
    switch (cmd.action) {
      case "navigate":
        if (tab) {
          await chrome.tabs.update(tab.id, { url: cmd.url });
        } else {
          await chrome.tabs.create({ url: cmd.url });
        }
        break;
      case "back":
        if (tab) await chrome.tabs.goBack(tab.id).catch(() => {});
        break;
      case "forward":
        if (tab) await chrome.tabs.goForward(tab.id).catch(() => {});
        break;
      case "reload":
        if (tab) await chrome.tabs.reload(tab.id);
        break;
      case "newtab": {
        const opts = { url: cmd.url || HOME_URL, active: true };
        if (tab && typeof tab.windowId === "number") {
          opts.windowId = tab.windowId;
        }
        await chrome.tabs.create(opts);
        break;
      }
      case "openapp": {
        const targetUrl = String(cmd.url || HOME_URL);
        let targetHost = "";
        try {
          targetHost = new URL(targetUrl).hostname.replace(/^www\./, "").toLowerCase();
        } catch (e) {}
        const all = await chrome.tabs.query({ currentWindow: true });
        let match = null;
        if (targetHost) {
          match = all.find((t) => {
            try {
              return new URL(String(t.url || "")).hostname.replace(/^www\./, "").toLowerCase() === targetHost;
            } catch (e) {
              return false;
            }
          }) || null;
        }
        if (match) {
          await chrome.tabs.update(match.id, { active: true });
        } else if (tab) {
          await chrome.tabs.update(tab.id, { url: targetUrl });
        } else {
          await chrome.tabs.create({ url: targetUrl, active: true });
        }
        break;
      }
      case "switchtab":
        if (cmd.id) await chrome.tabs.update(Number(cmd.id), { active: true });
        break;
      case "closetab":
        if (cmd.id) await chrome.tabs.remove(Number(cmd.id));
        break;
      case "text":
      case "key":
      case "blur":
      case "otp":
        if (tab) {
          await chrome.tabs.sendMessage(tab.id, cmd).catch(() => {});
        }
        return;
      case "capture_calendar": {
        let captured = null;
        if (tab) {
          captured = await new Promise((resolve) => {
            try {
              chrome.tabs.sendMessage(tab.id, { action: "capture_calendar" }, (resp) => {
                if (chrome.runtime.lastError) resolve(null);
                else resolve(resp || null);
              });
            } catch (e) {
              resolve(null);
            }
          });
        }
        await postJson("/calendar/draft", captured || {
          title: tab ? String(tab.title || "Tech-Web") : "Tech-Web",
          url: tab ? String(tab.url || "") : "",
          selection: ""
        });
        return;
      }
    }
  } catch (e) {
    // Ignore command failures on restricted chrome:// tabs
  }
  await pushTabsState();
}

async function pollLoop() {
  if (polling) return;
  polling = true;
  while (polling) {
    try {
      const resp = await fetch(BRIDGE + "/ext/poll", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        if (data && Array.isArray(data.commands)) {
          for (const cmd of data.commands) {
            await executeCommand(cmd);
          }
        }
      } else {
        await new Promise((r) => setTimeout(r, 400));
      }
    } catch (e) {
      await new Promise((r) => setTimeout(r, 500));
    }
  }
}

chrome.tabs.onUpdated.addListener((tabId, info, tab) => {
  const curUrl = String(info.url || (tab && tab.url) || "");
  if (IS_CHILD && curUrl) {
    if (isBlockedInternalUrl(curUrl)) {
      postJson("/ext/bypass", { context: "internal_page", details: curUrl });
      postJson("/ext/visit", {
        url: curUrl,
        title: "Blocked internal page",
        status: "blocked",
        reason: "internal_url_blocked"
      });
      chrome.tabs.update(tabId, { url: HOME_URL }).catch(() => {});
      return;
    }
    if ((info.status === "complete" || info.url) && /^https?:\/\//i.test(curUrl)) {
      const prev = lastLoggedUrlByTab.get(tabId) || "";
      if (info.status === "complete" || curUrl !== prev) {
        lastLoggedUrlByTab.set(tabId, curUrl);
        postJson("/ext/visit", {
          url: curUrl,
          title: String((tab && tab.title) || ""),
          status: "allowed",
          reason: ""
        });
      }
    }
  }
  if (info.url) postJson("/ext/calendar", { hasEvent: false });
  if (info.status || info.title || info.url) pushTabsState();
});
chrome.tabs.onActivated.addListener(() => {
  postJson("/ext/calendar", { hasEvent: false });
  pushTabsState();
});
chrome.tabs.onCreated.addListener(() => pushTabsState());
chrome.tabs.onRemoved.addListener((tabId) => {
  lastLoggedUrlByTab.delete(tabId);
  pushTabsState();
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg) return;
  if (msg.type === "focus") {
    postJson("/ext/focus", {
      focused: !!msg.focused,
      placeholder: String(msg.placeholder || ""),
      isPassword: !!msg.isPassword
    });
  } else if (msg.type === "calendar_detect") {
    if (sender && sender.tab && sender.tab.active === false) return;
    if (msg.event && msg.event.title) {
      postJson("/ext/calendar", {
        hasEvent: true,
        event: msg.event,
        pageUrl: String(msg.url || "")
      });
    } else {
      postJson("/ext/calendar", { hasEvent: false });
    }
  } else if (msg.type === "longpress_action") {
    if (sender && sender.tab && sender.tab.active === false) return;
    if (msg.url) {
      postJson("/ext/longpress", {
        url: String(msg.url || ""),
        title: String(msg.title || ""),
        isLink: !!msg.isLink
      });
    }
  } else if (msg.type === "nav") {
    executeCommand({ action: msg.dir === "forward" ? "forward" : "back" });
  } else if (msg.type === "sensor") {
    const kind = String(msg.kind || "");
    const params = msg.params || {};
    let endpoint = "";
    if (kind === "location") {
      const hi = params.highAccuracy ? "1" : "0";
      const mw = Number(params.maxWait) || 3.0;
      endpoint = `/sensors/location?highAccuracy=${hi}&maxWait=${encodeURIComponent(String(mw))}`;
    } else if (kind === "motion") {
      endpoint = "/sensors/motion";
    }
    if (!endpoint) {
      sendResponse({ ok: false });
      return false;
    }
    fetch(BRIDGE + endpoint, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : { ok: false, code: 2 }))
      .then((data) => sendResponse(data || { ok: false }))
      .catch(() => sendResponse({ ok: false, code: 2, message: "Bridge unreachable" }));
    return true;
  }
});

chrome.runtime.onConnect.addListener((port) => {
  if (port && port.name === "techweb-keepalive") {
    pollLoop();
  }
});

if (chrome.alarms) {
  chrome.alarms.create("techweb-keepalive", { periodInMinutes: 0.4 });
  chrome.alarms.onAlarm.addListener(() => {
    pollLoop();
  });
}

if (chrome.scripting && chrome.scripting.registerContentScripts) {
  chrome.scripting.registerContentScripts([{
    id: "techweb-main-sensors",
    matches: ["<all_urls>"],
    js: ["page-sensors.js"],
    runAt: "document_start",
    world: "MAIN",
    allFrames: true
  }]).catch(() => {});
}

pushTabsState();
pollLoop();

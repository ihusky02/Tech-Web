// SPDX-License-Identifier: GPL-3.0-or-later
// background.js - MV3 service worker for automatic Tech-Web <-> Chrome E2EE bookmark & vault sync

import { encryptEnvelope, decryptEnvelope } from "./crypto.js";
import { getGoogleToken, downloadRemoteEnvelope, uploadRemoteEnvelope } from "./gdrive.js";

async function collectChromeBookmarks() {
  const tree = await chrome.bookmarks.getTree();
  const out = [];
  function walk(nodes, folderName) {
    for (const n of nodes || []) {
      if (n.url && /^https?:\/\//i.test(n.url)) {
        out.push({
          id: "chrome_" + n.id,
          title: n.title || n.url,
          url: n.url,
          folder: folderName || "Bookmarks",
          updatedAt: Math.floor((n.dateAdded || Date.now()) / 1000)
        });
      }
      if (n.children) walk(n.children, n.title || folderName);
    }
  }
  walk(tree, "Bookmarks");
  return out;
}

function mergeByUrlAndId(localBms, remoteBms) {
  const byUrl = new Map();
  for (const b of [...(remoteBms || []), ...(localBms || [])]) {
    if (!b || !b.url) continue;
    const prev = byUrl.get(b.url);
    if (!prev || (b.updatedAt || 0) >= (prev.updatedAt || 0)) {
      byUrl.set(b.url, b);
    }
  }
  return Array.from(byUrl.values());
}

function mergeById(localItems, remoteItems) {
  const byId = new Map();
  for (const item of [...(remoteItems || []), ...(localItems || [])]) {
    if (!item || !item.id) continue;
    const prev = byId.get(item.id);
    if (!prev || (item.updatedAt || 0) >= (prev.updatedAt || 0)) {
      byId.set(item.id, item);
    }
  }
  return Array.from(byId.values());
}

export async function runSync(interactive = false) {
  const session = await chrome.storage.session.get(["masterPassword"]);
  const masterPassword = session.masterPassword || "";
  if (!masterPassword) {
    return { ok: false, error: "Unlock with your master password in the popup first." };
  }
  const localData = await chrome.storage.local.get(["importedPasswords"]);
  const localPws = localData.importedPasswords || [];

  const token = await getGoogleToken(interactive);
  const { fileId, envelope } = await downloadRemoteEnvelope(token);

  let remoteBms = [];
  let remotePws = [];
  if (envelope) {
    const plain = await decryptEnvelope(envelope, masterPassword);
    remoteBms = plain.bookmarks || [];
    remotePws = plain.passwords || [];
  }

  const chromeBms = await collectChromeBookmarks();
  const mergedBms = mergeByUrlAndId(chromeBms, remoteBms);
  const mergedPws = mergeById(localPws, remotePws);

  // Add any remote-only Sailfish bookmarks into a "Tech-Web (Sailfish)" folder in Chrome
  const chromeUrls = new Set(chromeBms.map((b) => b.url));
  const toImport = mergedBms.filter((b) => !b.deleted && !chromeUrls.has(b.url));
  if (toImport.length > 0) {
    const existing = await chrome.bookmarks.search({ title: "Tech-Web (Sailfish)" });
    let folder = existing.find((x) => !x.url);
    if (!folder) {
      folder = await chrome.bookmarks.create({ title: "Tech-Web (Sailfish)" });
    }
    for (const bm of toImport) {
      await chrome.bookmarks.create({ parentId: folder.id, title: bm.title, url: bm.url });
    }
  }

  const payload = {
    schema: 1,
    updatedAt: Math.floor(Date.now() / 1000),
    bookmarks: mergedBms,
    passwords: mergedPws
  };
  const newEnv = await encryptEnvelope(payload, masterPassword);
  await uploadRemoteEnvelope(token, fileId, newEnv);

  const nowStr = new Date().toLocaleString();
  await chrome.storage.local.set({
    importedPasswords: mergedPws,
    lastSyncText: nowStr
  });

  return {
    ok: true,
    bookmarksCount: mergedBms.filter((b) => !b.deleted).length,
    passwordsCount: mergedPws.filter((p) => !p.deleted).length,
    lastSyncText: nowStr
  };
}

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "SYNC_NOW") {
    runSync(!!msg.interactive)
      .then((res) => sendResponse(res))
      .catch((err) => sendResponse({ ok: false, error: String(err.message || err) }));
    return true;
  }
});

chrome.alarms.create("techwebAutoSync", { periodInMinutes: 15 });
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "techwebAutoSync") {
    runSync(false).catch(() => {});
  }
});

chrome.bookmarks.onCreated.addListener(() => runSync(false).catch(() => {}));
chrome.bookmarks.onRemoved.addListener(() => runSync(false).catch(() => {}));
chrome.bookmarks.onChanged.addListener(() => runSync(false).catch(() => {}));

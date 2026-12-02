import { BACKEND_BASE_URL, PLATFORM_ADAPTERS } from "./adapters.js";

const SCAN_ALARM_NAME = "radar_scan_alarm";
const HEALTH_ALARM_NAME = "radar_health_alarm";
const STALE_SCAN_MS = 2 * 60 * 1000; // Auto-recover lock if MV3 worker was killed mid-scan
const DETAIL_CHUNK_SIZE = 3; // Keep every executeScript call well under Brave's 30s MV3 limit

const DEFAULT_STATE = {
  paused: false,
  minMinutes: 8,
  maxMinutes: 10,
  tabIds: {},
  lastScanAt: null,
  lastStatus: "starting",
  lastError: "",
  blockedPlatform: null,
  isScanning: false,
  scanStartedAt: null,
};

async function getState() {
  const stored = await chrome.storage.local.get(Object.keys(DEFAULT_STATE));
  const merged = { ...DEFAULT_STATE, ...stored };
  // Auto-heal stale scanning lock if the MV3 service worker was terminated unexpectedly
  if (
    merged.isScanning &&
    (!merged.scanStartedAt || Date.now() - merged.scanStartedAt > STALE_SCAN_MS)
  ) {
    merged.isScanning = false;
    merged.scanStartedAt = null;
    await chrome.storage.local.set({ isScanning: false, scanStartedAt: null });
  }
  return merged;
}

async function setState(patch) {
  await chrome.storage.local.set(patch);
}

async function updateBadge(status) {
  const styles = {
    ok: { text: "ON", color: "#16a34a" },
    scanning: { text: "...", color: "#2563eb" },
    paused: { text: "PAU", color: "#64748b" },
    offline: { text: "OFF", color: "#dc2626" },
    blocked: { text: "!", color: "#d97706" },
  };
  const chosen = styles[status] || styles.offline;
  await chrome.action.setBadgeText({ text: chosen.text });
  await chrome.action.setBadgeBackgroundColor({ color: chosen.color });
}

function randomIntervalMinutes(minMinutes, maxMinutes) {
  const minVal = Math.max(2, Number(minMinutes) || 8);
  const maxVal = Math.max(minVal, Number(maxMinutes) || 10);
  return minVal + Math.random() * (maxVal - minVal);
}

async function scheduleNextScan(stateOverride = null) {
  const state = stateOverride || (await getState());
  await chrome.alarms.clear(SCAN_ALARM_NAME);
  if (state.paused) return;

  const delay = randomIntervalMinutes(state.minMinutes, state.maxMinutes);
  await chrome.alarms.create(SCAN_ALARM_NAME, { delayInMinutes: delay });
}

async function ensureHealthAlarm() {
  const existing = await chrome.alarms.get(HEALTH_ALARM_NAME);
  if (!existing) {
    await chrome.alarms.create(HEALTH_ALARM_NAME, { periodInMinutes: 2 });
  }
}

async function backendFetch(path, options = {}) {
  const resp = await fetch(`${BACKEND_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    throw new Error(`HTTP ${resp.status}`);
  }
  return resp.json();
}

async function checkBackendHealth() {
  const state = await getState();
  try {
    const health = await backendFetch("/api/health");
    if (state.isScanning) {
      await updateBadge("scanning");
    } else if (state.paused) {
      await updateBadge("paused");
    } else if (state.lastStatus === "blocked") {
      await updateBadge("blocked");
    } else {
      await setState({ lastStatus: "ok", lastError: "" });
      await updateBadge("ok");
    }
    return health;
  } catch (_err) {
    await setState({
      lastStatus: "offline",
      lastError: "خادم الـ Python المحلي غير شغال على 127.0.0.1:8765",
    });
    await updateBadge("offline");
    return null;
  }
}

function waitForTabComplete(tabId, timeoutMs = 20000) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (ok) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      chrome.tabs.onUpdated.removeListener(onUpdated);
      resolve(ok);
    };

    const onUpdated = (updatedId, changeInfo) => {
      if (updatedId === tabId && changeInfo.status === "complete") {
        finish(true);
      }
    };

    const timer = setTimeout(() => finish(false), timeoutMs);
    chrome.tabs.onUpdated.addListener(onUpdated);

    chrome.tabs.get(tabId, (tab) => {
      if (chrome.runtime.lastError) {
        finish(false);
        return;
      }
      if (tab && tab.status === "complete") {
        finish(true);
      }
    });
  });
}

async function ensurePinnedTab(adapter) {
  const state = await getState();
  const tabIds = { ...(state.tabIds || {}) };
  let tabId = tabIds[adapter.id];

  if (tabId) {
    try {
      const existing = await chrome.tabs.get(tabId);
      if (!existing || !existing.url || !existing.url.startsWith(adapter.urlPrefix)) {
        tabId = null;
      }
    } catch (_err) {
      tabId = null;
    }
  }

  if (!tabId) {
    const allTabs = await chrome.tabs.query({ pinned: true });
    const found = allTabs.find((t) => t.url && t.url.startsWith(adapter.urlPrefix));
    if (found && found.id) {
      tabId = found.id;
    }
  }

  if (!tabId) {
    const created = await chrome.tabs.create({
      url: adapter.listingUrl,
      active: false,
      pinned: true,
    });
    tabId = created.id;
    tabIds[adapter.id] = tabId;
    await setState({ tabIds });
    await waitForTabComplete(tabId);
  } else {
    tabIds[adapter.id] = tabId;
    await setState({ tabIds });
    await chrome.tabs.reload(tabId);
    await waitForTabComplete(tabId);
  }

  return tabId;
}

async function scanPlatform(adapter) {
  const tabId = await ensurePinnedTab(adapter);

  await chrome.scripting.executeScript({
    target: { tabId },
    files: [adapter.parserFile],
  });

  // Step 1: Extract listing cards from page DOM
  const [listExec] = await chrome.scripting.executeScript({
    target: { tabId },
    func: (globalKey) => window[globalKey].extractListings(),
    args: [adapter.globalKey],
  });

  const listResult = listExec?.result || { blocked: false, items: [] };
  if (listResult.blocked) {
    await setState({
      lastStatus: "blocked",
      blockedPlatform: adapter.id,
      lastError: listResult.reason,
    });
    await updateBadge("blocked");
    await backendFetch("/api/system-alert", {
      method: "POST",
      body: JSON.stringify({
        platform: adapter.id,
        alert_key: `cloudflare_${adapter.id}`,
        title: `توقف مؤقت في فحص ${adapter.nameAr}`,
        details: listResult.reason,
      }),
    }).catch(() => {});
    return { platform: adapter.id, blocked: true, notified: 0 };
  }

  const items = listResult.items || [];
  if (items.length === 0) {
    return { platform: adapter.id, blocked: false, scanned: 0, notified: 0 };
  }

  // Step 2: Ask Python backend to deduplicate & run Stage 1 fast pre-filter
  const prefilterResp = await backendFetch("/api/prefilter", {
    method: "POST",
    body: JSON.stringify({
      platform: adapter.id,
      items,
    }),
  });

  const candidateIdSet = new Set(prefilterResp.candidate_ids || []);
  const candidates = items.filter((it) => candidateIdSet.has(it.external_id));
  if (candidates.length === 0) {
    return {
      platform: adapter.id,
      blocked: false,
      scanned: items.length,
      candidates: 0,
      notified: 0,
    };
  }

  // Step 3 & 4: Process candidates in small chunks of 3 so MV3 service worker stays alive
  // and sends alerts progressively instead of waiting for a 40s monolithic batch.
  let totalNotified = 0;
  let totalProcessed = 0;

  for (let i = 0; i < candidates.length; i += DETAIL_CHUNK_SIZE) {
    const chunk = candidates.slice(i, i + DETAIL_CHUNK_SIZE);
    // Refresh scan heartbeat so stale-lock detector knows scan is actively progressing
    await setState({ scanStartedAt: Date.now() });

    const [detailExec] = await chrome.scripting.executeScript({
      target: { tabId },
      func: (globalKey, candidateItems) => window[globalKey].fetchDetails(candidateItems),
      args: [adapter.globalKey, chunk],
    });

    const detailResult = detailExec?.result || { blocked: false, items: [] };
    const enrichedItems = detailResult.items || [];

    if (enrichedItems.length > 0) {
      const ingestResp = await backendFetch("/api/ingest", {
        method: "POST",
        body: JSON.stringify({
          platform: adapter.id,
          items: enrichedItems,
        }),
      });
      totalNotified += ingestResp.notified || 0;
      totalProcessed += ingestResp.processed || 0;
    }

    if (detailResult.blocked) {
      await setState({
        lastStatus: "blocked",
        blockedPlatform: adapter.id,
        lastError: detailResult.reason,
      });
      await updateBadge("blocked");
      await backendFetch("/api/system-alert", {
        method: "POST",
        body: JSON.stringify({
          platform: adapter.id,
          alert_key: `cloudflare_${adapter.id}`,
          title: `تحقق مطلوب على ${adapter.nameAr}`,
          details: detailResult.reason,
        }),
      }).catch(() => {});
      return {
        platform: adapter.id,
        blocked: true,
        scanned: items.length,
        candidates: totalProcessed,
        notified: totalNotified,
      };
    }
  }

  return {
    platform: adapter.id,
    blocked: false,
    scanned: items.length,
    candidates: totalProcessed,
    notified: totalNotified,
  };
}

async function runFullScan({ force = false } = {}) {
  const state = await getState();
  if (state.isScanning && !force) {
    return { skipped: true, reason: "already_scanning" };
  }
  if (state.paused && !force) {
    await updateBadge("paused");
    return { skipped: true, reason: "paused" };
  }

  const health = await checkBackendHealth();
  if (!health) {
    await scheduleNextScan(state);
    return { skipped: true, reason: "backend_offline" };
  }

  await setState({
    isScanning: true,
    scanStartedAt: Date.now(),
    blockedPlatform: null,
    lastError: "",
  });
  await updateBadge("scanning");

  const results = [];
  let anyBlocked = false;

  try {
    for (const adapter of PLATFORM_ADAPTERS) {
      try {
        const res = await scanPlatform(adapter);
        results.push(res);
        if (res.blocked) anyBlocked = true;
        // Record progress timestamp after each completed platform
        await setState({ lastScanAt: new Date().toISOString() });
      } catch (err) {
        results.push({ platform: adapter.id, error: String(err) });
      }
    }
  } finally {
    const latestState = await getState();
    const finalStatus = anyBlocked
      ? "blocked"
      : latestState.paused
      ? "paused"
      : "ok";

    await setState({
      isScanning: false,
      scanStartedAt: null,
      lastScanAt: new Date().toISOString(),
      lastStatus: finalStatus,
    });
    await updateBadge(finalStatus);
    await scheduleNextScan(latestState);
  }

  return { skipped: false, results };
}

chrome.runtime.onInstalled.addListener(async () => {
  await setState({ isScanning: false, scanStartedAt: null });
  await ensureHealthAlarm();
  await scheduleNextScan();
  await runFullScan();
});

chrome.runtime.onStartup.addListener(async () => {
  await setState({ isScanning: false, scanStartedAt: null });
  await ensureHealthAlarm();
  await scheduleNextScan();
  await runFullScan();
});

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === SCAN_ALARM_NAME) {
    await runFullScan();
  } else if (alarm.name === HEALTH_ALARM_NAME) {
    await checkBackendHealth();
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  (async () => {
    if (message.type === "GET_DASHBOARD") {
      const state = await getState();
      let backend = null;
      try {
        backend = await backendFetch("/api/dashboard");
        if (!state.paused && !state.isScanning && state.lastStatus === "offline") {
          await setState({ lastStatus: "ok", lastError: "" });
          await updateBadge("ok");
        }
      } catch (_err) {
        backend = null;
        await setState({
          lastStatus: "offline",
          lastError: "خادم الـ Python المحلي غير شغال على 127.0.0.1:8765",
        });
        await updateBadge("offline");
      }
      const updatedState = await getState();
      sendResponse({ state: updatedState, backend });
      return;
    }

    if (message.type === "SCAN_NOW") {
      const outcome = await runFullScan({ force: true });
      sendResponse(outcome);
      return;
    }

    if (message.type === "TOGGLE_PAUSE") {
      const state = await getState();
      const nextPaused = !state.paused;
      await setState({
        paused: nextPaused,
        lastStatus: nextPaused ? "paused" : "ok",
      });
      if (nextPaused) {
        await chrome.alarms.clear(SCAN_ALARM_NAME);
        await updateBadge("paused");
      } else {
        await scheduleNextScan({ ...state, paused: false });
        await checkBackendHealth();
      }
      sendResponse({ paused: nextPaused });
      return;
    }

    if (message.type === "UPDATE_INTERVAL") {
      const minVal = Math.max(2, Math.min(60, Number(message.minMinutes) || 8));
      const maxVal = Math.max(minVal, Math.min(90, Number(message.maxMinutes) || 10));
      await setState({ minMinutes: minVal, maxMinutes: maxVal });
      const state = await getState();
      await scheduleNextScan(state);
      sendResponse({ minMinutes: minVal, maxMinutes: maxVal });
      return;
    }

    if (message.type === "TEST_TELEGRAM") {
      try {
        const res = await backendFetch("/api/test-telegram", { method: "POST" });
        sendResponse({ ok: true, ...res });
      } catch (err) {
        sendResponse({ ok: false, error: String(err) });
      }
      return;
    }

    if (message.type === "FOCUS_BLOCKED_TAB") {
      const state = await getState();
      const tabId = state.blockedPlatform ? state.tabIds?.[state.blockedPlatform] : null;
      if (tabId) {
        await chrome.tabs.update(tabId, { active: true }).catch(() => {});
      }
      sendResponse({ ok: true });
      return;
    }
  })();

  return true;
});

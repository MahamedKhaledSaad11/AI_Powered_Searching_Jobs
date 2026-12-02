const statusBadge = document.getElementById("statusBadge");
const warningBanner = document.getElementById("warningBanner");
const statScanned = document.getElementById("statScanned");
const statNotified = document.getElementById("statNotified");
const statRejected = document.getElementById("statRejected");
const scanNowBtn = document.getElementById("scanNowBtn");
const pauseBtn = document.getElementById("pauseBtn");
const testTgBtn = document.getElementById("testTgBtn");
const minMinutesInput = document.getElementById("minMinutesInput");
const maxMinutesInput = document.getElementById("maxMinutesInput");
const saveIntervalBtn = document.getElementById("saveIntervalBtn");
const lastScanText = document.getElementById("lastScanText");
const rejectedList = document.getElementById("rejectedList");

const PLATFORM_NAMES = {
  mostaql: "مستقل",
  khamsat: "خمسات",
};

function sendMessage(payload) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(payload, (response) => resolve(response || {}));
  });
}

function formatTime(isoStr) {
  if (!isoStr) return "لم يبدأ بعد";
  try {
    return new Date(isoStr).toLocaleTimeString("ar-EG", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch (_err) {
    return isoStr;
  }
}

function renderStatus(state, backend) {
  warningBanner.classList.add("hidden");
  warningBanner.classList.remove("error");
  warningBanner.innerHTML = "";

  if (!backend) {
    statusBadge.textContent = "🔴 الخادم متوقف";
    statusBadge.className = "badge badge-offline";
    warningBanner.classList.remove("hidden");
    warningBanner.classList.add("error");
    warningBanner.textContent =
      "خادم الـ Python المحلي لا يعمل حالياً. شغّل ملف scripts/start_agent.bat أو فعّل التشغيل التلقائي.";
  } else if (state.lastStatus === "blocked") {
    statusBadge.textContent = "🟠 يحتاج تدخلك";
    statusBadge.className = "badge badge-blocked";
    warningBanner.classList.remove("hidden");
    const msg = document.createElement("div");
    msg.textContent = state.lastError || "ظهر تحقق Cloudflare على أحد التبويبات.";
    const focusBtn = document.createElement("button");
    focusBtn.textContent = "فتح التبويب الآن";
    focusBtn.addEventListener("click", async () => {
      await sendMessage({ type: "FOCUS_BLOCKED_TAB" });
      window.close();
    });
    warningBanner.appendChild(msg);
    warningBanner.appendChild(focusBtn);
  } else if (state.paused) {
    statusBadge.textContent = "⏸️ متوقف مؤقتاً";
    statusBadge.className = "badge badge-paused";
  } else if (state.isScanning) {
    statusBadge.textContent = "🔵 جاري الفحص...";
    statusBadge.className = "badge badge-ok";
  } else {
    statusBadge.textContent = "🟢 متصل ويعمل";
    statusBadge.className = "badge badge-ok";
  }

  if (backend && (!backend.telegram_configured || (!backend.gemini_configured && !backend.groq_configured))) {
    const missing = [];
    if (!backend.telegram_configured) missing.push("إعدادات تيليجرام");
    if (!backend.gemini_configured && !backend.groq_configured) {
      missing.push("مفتاح Gemini/Groq (يعمل الآن بالكلمات المفتاحية الاحتياطية)");
    }
    if (warningBanner.classList.contains("hidden")) {
      warningBanner.classList.remove("hidden");
      warningBanner.textContent = `ملاحظة: لم يتم ضبط ${missing.join(" و ")} في ملف .env بعد.`;
    }
  }

  pauseBtn.textContent = state.paused ? "▶️ استئناف" : "⏸️ إيقاف مؤقت";
  minMinutesInput.value = state.minMinutes ?? 8;
  maxMinutesInput.value = state.maxMinutes ?? 10;
  lastScanText.textContent = `آخر فحص: ${formatTime(state.lastScanAt)}`;
}

function renderRejected(items) {
  rejectedList.innerHTML = "";
  if (!items || items.length === 0) {
    const li = document.createElement("li");
    li.className = "empty-item";
    li.textContent = "لا توجد مشاريع مستبعدة بعد.";
    rejectedList.appendChild(li);
    return;
  }

  for (const job of items) {
    const li = document.createElement("li");
    li.className = "rejected-item";

    const top = document.createElement("div");
    top.className = "rejected-top";

    const link = document.createElement("a");
    link.className = "rejected-title";
    link.href = job.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = job.title;
    link.title = job.title;

    const chip = document.createElement("span");
    chip.className = "platform-chip";
    chip.textContent = PLATFORM_NAMES[job.platform] || job.platform;

    top.appendChild(link);
    top.appendChild(chip);

    const reason = document.createElement("div");
    reason.className = "rejected-reason";
    const scoreTag = job.status === "rejected_llm" ? ` [${job.score}/10]` : "";
    reason.textContent = `${job.reason_ar || "مستبعد"}${scoreTag}`;

    li.appendChild(top);
    li.appendChild(reason);
    rejectedList.appendChild(li);
  }
}

async function refreshDashboard() {
  const { state, backend } = await sendMessage({ type: "GET_DASHBOARD" });
  renderStatus(state || {}, backend);

  if (backend && backend.stats_today) {
    statScanned.textContent = backend.stats_today.scanned_today ?? 0;
    statNotified.textContent = backend.stats_today.notified_today ?? 0;
    statRejected.textContent = backend.stats_today.rejected_today ?? 0;
    renderRejected(backend.recent_rejected || []);
  } else {
    statScanned.textContent = "-";
    statNotified.textContent = "-";
    statRejected.textContent = "-";
    renderRejected([]);
  }
}

scanNowBtn.addEventListener("click", async () => {
  scanNowBtn.disabled = true;
  scanNowBtn.textContent = "⏳ جاري الفحص...";
  await sendMessage({ type: "SCAN_NOW" });
  scanNowBtn.disabled = false;
  scanNowBtn.textContent = "🔍 فحص الآن";
  await refreshDashboard();
});

pauseBtn.addEventListener("click", async () => {
  await sendMessage({ type: "TOGGLE_PAUSE" });
  await refreshDashboard();
});

saveIntervalBtn.addEventListener("click", async () => {
  const minVal = Number(minMinutesInput.value) || 8;
  const maxVal = Number(maxMinutesInput.value) || 10;
  saveIntervalBtn.disabled = true;
  await sendMessage({
    type: "UPDATE_INTERVAL",
    minMinutes: minVal,
    maxMinutes: maxVal,
  });
  saveIntervalBtn.textContent = "تم ✓";
  setTimeout(() => {
    saveIntervalBtn.textContent = "حفظ";
    saveIntervalBtn.disabled = false;
  }, 1000);
});

testTgBtn.addEventListener("click", async () => {
  testTgBtn.disabled = true;
  const res = await sendMessage({ type: "TEST_TELEGRAM" });
  testTgBtn.textContent = res.sent ? "✅ أُرسل" : "❌ تحقق من .env";
  setTimeout(() => {
    testTgBtn.textContent = "📨 اختبار";
    testTgBtn.disabled = false;
  }, 2000);
});

refreshDashboard();

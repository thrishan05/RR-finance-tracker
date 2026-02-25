/* ── Exora Expense Tracker — Frontend JS ───────────────────── */

const API = "";  // same origin
let allTxs = [];
let summary = {};
let curType = "in";
let curFilter = "all";
let pendingDeleteId = null;

// ── Init ──────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  setDate();
  setDefaultDates();
  loadCompanies();
  loadAll();
  navigate("dashboard", document.querySelector('[data-page="dashboard"]'));
});

function setDate() {
  const d = new Date();
  const opts = { weekday: "short", year: "numeric", month: "long", day: "numeric" };
  document.getElementById("sideDate").textContent = d.toLocaleDateString("en-US", opts);
}

function setDefaultDates() {
  const today = new Date().toISOString().split("T")[0];
  document.getElementById("fDate").value = today;
  document.getElementById("fNext").value = today;
}

// ── Navigation ────────────────────────────────────────────────
const PAGE_TITLES = {
  dashboard: "Dashboard",
  add: "Add Transaction",
  ledger: "Transaction Ledger",
  autopay: "Auto Payments",
};

function navigate(page, btn) {
  // Pages
  document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
  document.getElementById("page-" + page).classList.add("active");

  // Nav
  document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
  if (btn) btn.classList.add("active");

  // Title
  document.getElementById("pageTitle").textContent = PAGE_TITLES[page] || page;

  // Search bar only on ledger
  document.getElementById("globalSearchWrap").style.display = page === "ledger" ? "flex" : "none";

  // Load page data
  if (page === "dashboard") renderDashboard();
  if (page === "ledger") renderLedger();
  if (page === "autopay") renderAutopay();
}

// ── API Calls ─────────────────────────────────────────────────
async function apiFetch(path, opts = {}) {
  try {
    const res = await fetch(API + path, {
      headers: { "Content-Type": "application/json" },
      ...opts,
    });
    return await res.json();
  } catch (e) {
    showToast("Connection error — is the server running?", "err");
    return null;
  }
}

async function loadAll() {
  const [txs, sum] = await Promise.all([
    apiFetch("/api/transactions"),
    apiFetch("/api/summary"),
  ]);
  if (txs) allTxs = txs;
  if (sum) summary = sum;
  renderDashboard();
}

async function refresh() {
  await loadAll();
  const active = document.querySelector(".page.active");
  if (active?.id === "page-ledger") renderLedger();
  if (active?.id === "page-autopay") renderAutopay();
  showToast("Data refreshed", "in");
}

async function doLogout() {
  await fetch("/api/logout", { method: "POST" });
  window.location.href = "/login";
}

async function loadCompanies() {
  const cos = await apiFetch("/api/companies");
  if (!cos) return;
  const dl = document.getElementById("coList");
  dl.innerHTML = cos.map(c => `<option value="${esc(c)}">`).join("");
}

async function processAutopayNow() {
  const btn = document.getElementById("processBtn");
  if (btn) { btn.disabled = true; btn.textContent = "Processing..."; }

  const res = await apiFetch("/api/autopay/process", { method: "POST" });

  if (btn) { btn.disabled = false; btn.innerHTML = "↻ Process Now"; }

  if (res?.success) {
    showToast("Auto-pay processing complete!", "in");
    await loadAll();
    renderAutopay();
  } else {
    showToast(res?.error || "Auto-pay processing failed.", "err");
  }
}

// ── Type Toggle ───────────────────────────────────────────────
function setType(t) {
  curType = t;
  ["in", "out", "auto"].forEach(x => {
    const id = "tab" + x.charAt(0).toUpperCase() + x.slice(1);
    document.getElementById(id).classList.remove("active");
  });
  document.getElementById("tab" + t.charAt(0).toUpperCase() + t.slice(1)).classList.add("active");
  document.getElementById("recurFields").style.display = t === "auto" ? "block" : "none";

  // Update submit button label
  const labels = { in: "Record Inflow", out: "Record Outflow", auto: "Schedule Auto Pay" };
  document.getElementById("submitLabel").textContent = labels[t];
}

// ── Form Submit ───────────────────────────────────────────────
async function submitTransaction() {
  const co = document.getElementById("fCo").value.trim();
  const amt = parseFloat(document.getElementById("fAmt").value);
  const cat = document.getElementById("fCat").value;
  const reason = document.getElementById("fReason").value.trim();
  const date = document.getElementById("fDate").value;
  const freq = document.getElementById("fFreq").value;
  const next = document.getElementById("fNext").value;

  if (!co) return showToast("Please enter a company or entity name.", "err");
  if (!amt || amt <= 0) return showToast("Please enter a valid amount.", "err");
  if (!reason) return showToast("Please provide a reason or description.", "err");

  const btn = document.querySelector(".btn-gold");
  btn.disabled = true;

  const payload = { type: curType, company: co, amount: amt, category: cat || "Uncategorized", reason, date };
  if (curType === "auto") { payload.frequency = freq; payload.next_due = next; }

  const result = await apiFetch("/api/transactions", {
    method: "POST",
    body: JSON.stringify(payload),
  });

  btn.disabled = false;

  if (result && result.id) {
    allTxs.unshift(result);
    await loadAll();
    clearForm();
    loadCompanies();
    const msgs = { in: `Inflow recorded — ${co}`, out: `Outflow recorded — ${co}`, auto: `Auto pay scheduled — ${co}` };
    showToast(msgs[curType], curType);
    navigate("ledger", document.querySelector('[data-page="ledger"]'));
  } else {
    showToast(result?.error || "Failed to save transaction.", "err");
  }
}

function clearForm() {
  document.getElementById("fCo").value = "";
  document.getElementById("fAmt").value = "";
  document.getElementById("fCat").value = "";
  document.getElementById("fReason").value = "";
  document.getElementById("fDate").value = new Date().toISOString().split("T")[0];
}

// ── Delete ────────────────────────────────────────────────────
function confirmDelete(id) {
  pendingDeleteId = id;
  document.getElementById("modalOverlay").style.display = "flex";
  document.getElementById("modalConfirm").onclick = doDelete;
}

async function doDelete() {
  closeModal();
  if (!pendingDeleteId) return;

  const res = await apiFetch(`/api/transactions/${pendingDeleteId}`, { method: "DELETE" });
  if (res?.success) {
    allTxs = allTxs.filter(t => t.id !== pendingDeleteId);
    await loadAll();
    renderLedger();
    renderAutopay();
    showToast("Transaction deleted.", "out");
  } else {
    showToast("Could not delete transaction.", "err");
  }
  pendingDeleteId = null;
}

function closeModal() {
  document.getElementById("modalOverlay").style.display = "none";
}

// ── Filter / Search ───────────────────────────────────────────
function setFilter(f, btn) {
  curFilter = f;
  document.querySelectorAll(".ftab").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  renderLedger();
}

function searchChanged() {
  renderLedger();
}

// ── Dashboard ─────────────────────────────────────────────────
function renderDashboard() {
  // KPIs
  document.getElementById("kBalance").textContent = fmt(summary.balance || 0);
  document.getElementById("kInflow").textContent = fmt(summary.inflow || 0);
  document.getElementById("kOutflow").textContent = fmt(summary.outflow || 0);
  document.getElementById("kAuto").textContent = fmt(summary.autopay || 0);
  document.getElementById("kTxTotal").textContent = `${summary.total_transactions || 0} transactions`;
  document.getElementById("kInCount").textContent = `${summary.in_count || 0} entries`;
  document.getElementById("kOutCount").textContent = `${summary.out_count || 0} entries`;
  document.getElementById("kAutoCount").textContent = `${summary.auto_count || 0} recurring`;

  // Recent (last 8)
  const recent = allTxs.slice(0, 8);
  const rl = document.getElementById("recentList");
  if (!recent.length) {
    rl.innerHTML = emptyState("No transactions yet", "Add your first entry using the form");
  } else {
    rl.innerHTML = recent.map(t => `
    <div class="recent-item">
      <div class="r-badge ${t.type}">${SYM[t.type]}</div>
      <div class="r-info">
        <div class="r-co">${esc(t.company)}</div>
        <div class="r-re">${esc(t.reason)}</div>
      </div>
      <div class="r-amt ${t.type}">${SIGN[t.type]}${fmt(t.amount)}</div>
    </div>`).join("");
  }

  // Category breakdown
  const cats = summary.categories || {};
  const sorted = Object.entries(cats).sort((a, b) => b[1] - a[1]).slice(0, 8);
  const max = sorted[0]?.[1] || 1;
  const cb = document.getElementById("catBreakdown");

  if (!sorted.length) {
    cb.innerHTML = `<div class="loading">No category data yet</div>`;
    return;
  }
  cb.innerHTML = sorted.map(([name, val]) => `
    <div class="cat-item">
      <div class="cat-row">
        <span class="cat-name">${esc(name)}</span>
        <span class="cat-val">${fmt(val)}</span>
      </div>
      <div class="cat-bar-bg">
        <div class="cat-bar-fill" style="width:${Math.round((val / max) * 100)}%"></div>
      </div>
    </div>`).join("");
}

// ── Ledger ────────────────────────────────────────────────────
function renderLedger() {
  const q = (document.getElementById("globalSearch")?.value || "").toLowerCase();
  const cat = document.getElementById("filterCat")?.value || "";

  let list = [...allTxs];
  if (curFilter !== "all") list = list.filter(t => t.type === curFilter);
  if (q) list = list.filter(t =>
    t.company.toLowerCase().includes(q) ||
    t.reason.toLowerCase().includes(q) ||
    (t.category || "").toLowerCase().includes(q));
  if (cat) list = list.filter(t => t.category === cat);

  // Populate category filter
  populateCatFilter();

  const rows = document.getElementById("ledgerRows");
  if (!list.length) {
    rows.innerHTML = emptyState("No transactions found", "Try adjusting your filters or search query");
    return;
  }

  rows.innerHTML = list.map(t => `
    <div class="tx-row">
      <div><span class="tx-badge ${t.type}">${SYM[t.type]}</span></div>
      <div class="tx-main">
        <div class="tx-co">${esc(t.company)}</div>
        <div class="tx-re">${esc(t.reason)}</div>
      </div>
      <div><span class="cat-pill">${esc(t.category || "—")}</span></div>
      <div class="tx-date-c">${fmtDate(t.date)}</div>
      <div class="tx-amt ${t.type}">${SIGN[t.type]}${fmt(t.amount)}</div>
      <div class="tx-type-c ${t.type}">${TYPE_NAME[t.type]}</div>
      <div><button class="del-btn" onclick="confirmDelete(${t.id})" title="Delete">✕</button></div>
    </div>`).join("");
}

function populateCatFilter() {
  const cats = [...new Set(allTxs.map(t => t.category).filter(Boolean))].sort();
  const sel = document.getElementById("filterCat");
  const cur = sel.value;
  sel.innerHTML = `<option value="">All Categories</option>` +
    cats.map(c => `<option value="${esc(c)}" ${c === cur ? "selected" : ""}>${esc(c)}</option>`).join("");
}

// ── Autopay ───────────────────────────────────────────────────
function renderAutopay() {
  const autos = allTxs.filter(t => t.type === "auto");
  const rows = document.getElementById("autopayRows");

  if (!autos.length) {
    rows.innerHTML = emptyState("No auto payments set up", "Add a recurring payment using Money In / Out form with Auto Pay selected");
    document.getElementById("autoSummary").innerHTML = "";
    return;
  }

  rows.innerHTML = autos.map(t => `
    <div class="tx-row auto-cols">
      <div class="tx-main">
        <div class="tx-co">${esc(t.company)}</div>
        <div class="tx-re">${esc(t.reason)}</div>
      </div>
      <div><span class="cat-pill">${esc(t.category || "—")}</span></div>
      <div class="auto-freq-c">${esc(t.frequency || "Monthly")}</div>
      <div class="auto-next-c">${fmtDate(t.next_due)}</div>
      <div class="tx-amt auto">${fmt(t.amount)}</div>
      <div><button class="del-btn" onclick="confirmDelete(${t.id})" title="Delete">✕</button></div>
    </div>`).join("");

  // Summary
  const total = autos.reduce((s, t) => s + t.amount, 0);
  const monthly = autos.filter(t => (t.frequency || "Monthly") === "Monthly").reduce((s, t) => s + t.amount, 0);
  document.getElementById("autoSummary").innerHTML = `
    <div class="auto-sum-item"><div class="auto-sum-label">Total Recurring</div><div class="auto-sum-val">${fmt(total)}</div></div>
    <div class="auto-sum-item"><div class="auto-sum-label">Monthly Commitment</div><div class="auto-sum-val">${fmt(monthly)}</div></div>
    <div class="auto-sum-item"><div class="auto-sum-label">Schedules Active</div><div class="auto-sum-val">${autos.length}</div></div>`;
}

// ── Helpers ───────────────────────────────────────────────────
const SYM = { in: "↑", out: "↓", auto: "↻" };
const SIGN = { in: "+", out: "−", auto: "−" };
const TYPE_NAME = { in: "Inflow", out: "Outflow", auto: "Auto" };

function fmt(n) {
  return "₹" + Math.abs(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function fmtDate(d) {
  if (!d) return "—";
  return new Date(d + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
}

function esc(s) {
  return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function emptyState(head, sub) {
  return `<div class="empty-state">
    <div class="empty-ico">◈</div>
    <div class="empty-head">${head}</div>
    <div class="empty-sub">${sub}</div>
  </div>`;
}

function showToast(msg, type) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.className = "toast show " + (
    type === "in" ? "in-t" : type === "out" ? "out-t" :
      type === "auto" ? "au-t" : "err-t");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.className = "toast", 3500);
}

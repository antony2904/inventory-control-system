/* VoltStock Frontend Controller */

const state = {
  products: [],
  activeTab: "catalog",
  selectedCategory: "ALL",
  searchQuery: "",
  includeInactive: false,
  movementType: "RECEIVE",
};

const els = {
  themeToggleBtn: document.getElementById("themeToggleBtn"),
  themeIcon: document.getElementById("themeIcon"),
  themeLabel: document.getElementById("themeLabel"),
  openAddProductBtn: document.getElementById("openAddProductBtn"),
  kpiActiveSkus: document.getElementById("kpiActiveSkus"),
  kpiTotalSkusHint: document.getElementById("kpiTotalSkusHint"),
  kpiTotalUnits: document.getElementById("kpiTotalUnits"),
  kpiLowStock: document.getElementById("kpiLowStock"),
  kpiStockValue: document.getElementById("kpiStockValue"),
  lowStockBanner: document.getElementById("lowStockBanner"),
  lowStockBannerText: document.getElementById("lowStockBannerText"),
  lowStockTabBadge: document.getElementById("lowStockTabBadge"),
  viewLowStockFromBanner: document.getElementById("viewLowStockFromBanner"),
  searchInput: document.getElementById("searchInput"),
  categoryPills: document.getElementById("categoryPills"),
  showInactiveToggle: document.getElementById("showInactiveToggle"),
  catalogTableBody: document.getElementById("catalogTableBody"),
  catalogEmptyState: document.getElementById("catalogEmptyState"),
  lowStockTableBody: document.getElementById("lowStockTableBody"),
  lowStockEmptyState: document.getElementById("lowStockEmptyState"),
  dailyDateInput: document.getElementById("dailyDateInput"),
  dailyTotalReceived: document.getElementById("dailyTotalReceived"),
  dailyTotalIssued: document.getElementById("dailyTotalIssued"),
  dailyNetChange: document.getElementById("dailyNetChange"),
  dailySummaryBody: document.getElementById("dailySummaryBody"),
  dailySummaryEmpty: document.getElementById("dailySummaryEmpty"),
  dailyTimeline: document.getElementById("dailyTimeline"),
  dailyTimelineEmpty: document.getElementById("dailyTimelineEmpty"),
  productModalBackdrop: document.getElementById("productModalBackdrop"),
  productModalTitle: document.getElementById("productModalTitle"),
  productForm: document.getElementById("productForm"),
  productEditMode: document.getElementById("productEditMode"),
  productOriginalSku: document.getElementById("productOriginalSku"),
  prodSku: document.getElementById("prodSku"),
  prodName: document.getElementById("prodName"),
  prodCategory: document.getElementById("prodCategory"),
  prodPrice: document.getElementById("prodPrice"),
  prodReorder: document.getElementById("prodReorder"),
  movementModalBackdrop: document.getElementById("movementModalBackdrop"),
  movementForm: document.getElementById("movementForm"),
  moveSku: document.getElementById("moveSku"),
  moveCurrentStock: document.getElementById("moveCurrentStock"),
  moveProductSkuLabel: document.getElementById("moveProductSkuLabel"),
  moveProductNameLabel: document.getElementById("moveProductNameLabel"),
  moveAvailableLabel: document.getElementById("moveAvailableLabel"),
  moveQty: document.getElementById("moveQty"),
  moveRef: document.getElementById("moveRef"),
  movePreviewText: document.getElementById("movePreviewText"),
  historyDrawerBackdrop: document.getElementById("historyDrawerBackdrop"),
  historyDrawerTitle: document.getElementById("historyDrawerTitle"),
  historyDrawerSubtitle: document.getElementById("historyDrawerSubtitle"),
  historyDrawerBody: document.getElementById("historyDrawerBody"),
  closeHistoryDrawerBtn: document.getElementById("closeHistoryDrawerBtn"),
  toastContainer: document.getElementById("toastContainer"),
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showToast(message, type = "success") {
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  els.toastContainer.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateX(20px)";
    toast.style.transition = "all 0.25s ease";
    setTimeout(() => toast.remove(), 260);
  }, 3400);
}

async function apiRequest(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error || `Request failed (${response.status})`);
  }
  return payload;
}

function animateNumber(el, target, formatter = (v) => String(Math.round(v))) {
  const start = Number(el.dataset.value || 0);
  const duration = 360;
  const startTime = performance.now();

  function tick(now) {
    const progress = Math.min((now - startTime) / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 3);
    const current = start + (target - start) * eased;
    el.textContent = formatter(current);
    if (progress < 1) {
      requestAnimationFrame(tick);
    } else {
      el.dataset.value = String(target);
      el.textContent = formatter(target);
    }
  }

  requestAnimationFrame(tick);
}

// ---------------------------------------------------------------------------
// Theme Management
// ---------------------------------------------------------------------------

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("voltstock_theme", theme);
  const isDark = theme === "dark";
  els.themeIcon.textContent = isDark ? "☀" : "☾";
  els.themeLabel.textContent = isDark ? "Light" : "Dark";
}

function initTheme() {
  const saved = localStorage.getItem("voltstock_theme") || "dark";
  applyTheme(saved);
}

// ---------------------------------------------------------------------------
// Data Loading & Rendering
// ---------------------------------------------------------------------------

async function loadAllData() {
  try {
    const data = await apiRequest("/api/products?include_inactive=true");
    state.products = data.products || [];
    renderKPIs();
    renderCategoryPills();
    renderCatalogTable();
    renderLowStockTable();
    if (state.activeTab === "daily") {
      await loadDailySummary();
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderKPIs() {
  const active = state.products.filter((p) => p.is_active);
  const totalUnits = active.reduce((sum, p) => sum + p.current_stock, 0);
  const lowItems = active.filter((p) => p.is_low_stock);
  const totalValue = active.reduce((sum, p) => sum + p.stock_value, 0);

  animateNumber(els.kpiActiveSkus, active.length);
  els.kpiTotalSkusHint.textContent = `${state.products.length} total registered`;
  animateNumber(els.kpiTotalUnits, totalUnits);
  animateNumber(els.kpiLowStock, lowItems.length);
  animateNumber(els.kpiStockValue, totalValue, (v) => `$${v.toFixed(2)}`);

  if (lowItems.length > 0) {
    els.lowStockBanner.classList.remove("hidden");
    els.lowStockBannerText.textContent = `${lowItems.length} active product${lowItems.length > 1 ? "s are" : " is"} at or below reorder threshold.`;
    els.lowStockTabBadge.textContent = String(lowItems.length);
    els.lowStockTabBadge.classList.remove("hidden");
  } else {
    els.lowStockBanner.classList.add("hidden");
    els.lowStockTabBadge.classList.add("hidden");
  }
}

function renderCategoryPills() {
  const categories = ["ALL", ...new Set(state.products.map((p) => p.category))].sort((a, b) =>
    a === "ALL" ? -1 : b === "ALL" ? 1 : a.localeCompare(b)
  );
  if (!categories.includes(state.selectedCategory)) {
    state.selectedCategory = "ALL";
  }

  els.categoryPills.innerHTML = categories
    .map(
      (cat) => `
      <button type="button" class="pill-btn ${cat === state.selectedCategory ? "active" : ""}" data-category="${escapeHtml(cat)}">
        ${escapeHtml(cat === "ALL" ? "All Categories" : cat)}
      </button>
    `
    )
    .join("");
}

function getFilteredProducts() {
  const q = state.searchQuery.trim().toLowerCase();
  return state.products.filter((p) => {
    if (!state.includeInactive && !p.is_active) return false;
    if (state.selectedCategory !== "ALL" && p.category !== state.selectedCategory) return false;
    if (!q) return true;
    return (
      p.sku.toLowerCase().includes(q) ||
      p.name.toLowerCase().includes(q) ||
      p.category.toLowerCase().includes(q)
    );
  });
}

function renderCatalogTable() {
  const rows = getFilteredProducts();
  if (rows.length === 0) {
    els.catalogTableBody.innerHTML = "";
    els.catalogEmptyState.classList.remove("hidden");
    return;
  }

  els.catalogEmptyState.classList.add("hidden");
  els.catalogTableBody.innerHTML = rows
    .map((item, idx) => {
      const cap = Math.max(item.reorder_level * 2, item.current_stock, 1);
      const pct = Math.min(100, Math.round((item.current_stock / cap) * 100));
      const meterClass = item.is_low_stock ? "meter-low" : "meter-ok";

      let statusHtml = '<span class="status-badge status-ok">OK</span>';
      if (!item.is_active) {
        statusHtml = '<span class="status-badge status-inactive">INACTIVE</span>';
      } else if (item.is_low_stock) {
        statusHtml = '<span class="status-badge status-low">LOW STOCK</span>';
      }

      const toggleAction = item.is_active
        ? `<button class="btn btn-xs btn-danger-ghost" data-action="deactivate" data-sku="${escapeHtml(item.sku)}" type="button">Deactivate</button>`
        : `<button class="btn btn-xs btn-receive" data-action="activate" data-sku="${escapeHtml(item.sku)}" type="button">Reactivate</button>`;

      return `
        <tr class="${item.is_active ? "" : "inactive-row"}" style="--row-delay: ${Math.min(idx * 25, 220)}ms">
          <td><span class="sku-pill">${escapeHtml(item.sku)}</span></td>
          <td><strong>${escapeHtml(item.name)}</strong></td>
          <td><span class="cat-badge">${escapeHtml(item.category)}</span></td>
          <td class="num">$${item.unit_price.toFixed(2)}</td>
          <td>
            <div class="stock-meter">
              <div class="stock-meter-top">
                <strong>${item.current_stock}</strong>
                <span class="muted">min ${item.reorder_level}</span>
              </div>
              <div class="meter-track">
                <div class="meter-fill ${meterClass}" style="width: ${pct}%"></div>
              </div>
            </div>
          </td>
          <td>${statusHtml}</td>
          <td class="actions-col">
            <div class="row-actions">
              ${
                item.is_active
                  ? `
                    <button class="btn btn-xs btn-receive" data-action="receive" data-sku="${escapeHtml(item.sku)}" type="button">+ In</button>
                    <button class="btn btn-xs btn-issue" data-action="issue" data-sku="${escapeHtml(item.sku)}" type="button">- Out</button>
                  `
                  : ""
              }
              <button class="btn btn-xs btn-ghost" data-action="history" data-sku="${escapeHtml(item.sku)}" type="button">History</button>
              <button class="btn btn-xs btn-ghost" data-action="edit" data-sku="${escapeHtml(item.sku)}" type="button">Edit</button>
              ${toggleAction}
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderLowStockTable() {
  const lowItems = state.products
    .filter((p) => p.is_low_stock)
    .sort((a, b) => a.current_stock - b.current_stock);

  if (lowItems.length === 0) {
    els.lowStockTableBody.innerHTML = "";
    els.lowStockEmptyState.classList.remove("hidden");
    return;
  }

  els.lowStockEmptyState.classList.add("hidden");
  els.lowStockTableBody.innerHTML = lowItems
    .map((item, idx) => {
      const shortfall = Math.max(0, item.reorder_level - item.current_stock);
      return `
        <tr style="--row-delay: ${Math.min(idx * 30, 220)}ms">
          <td><span class="sku-pill">${escapeHtml(item.sku)}</span></td>
          <td><strong>${escapeHtml(item.name)}</strong></td>
          <td><span class="cat-badge">${escapeHtml(item.category)}</span></td>
          <td class="num"><strong>${item.current_stock}</strong></td>
          <td class="num">${item.reorder_level}</td>
          <td class="num">${shortfall === 0 ? "At threshold" : `-${shortfall}`}</td>
          <td class="actions-col">
            <button class="btn btn-xs btn-receive" data-action="receive" data-sku="${escapeHtml(item.sku)}" type="button">
              + Receive Stock
            </button>
          </td>
        </tr>
      `;
    })
    .join("");
}

async function loadDailySummary() {
  const dateVal = els.dailyDateInput.value;
  try {
    const query = dateVal ? `?date=${encodeURIComponent(dateVal)}` : "";
    const data = await apiRequest(`/api/reports/daily${query}`);
    const summaries = data.summaries || [];
    const movements = data.movements || [];

    const totalIn = summaries.reduce((acc, s) => acc + s.total_received, 0);
    const totalOut = summaries.reduce((acc, s) => acc + s.total_issued, 0);
    const net = totalIn - totalOut;

    els.dailyTotalReceived.textContent = `+${totalIn}`;
    els.dailyTotalIssued.textContent = `-${totalOut}`;
    els.dailyNetChange.textContent = net > 0 ? `+${net}` : String(net);

    if (summaries.length === 0) {
      els.dailySummaryBody.innerHTML = "";
      els.dailySummaryEmpty.classList.remove("hidden");
    } else {
      els.dailySummaryEmpty.classList.add("hidden");
      els.dailySummaryBody.innerHTML = summaries
        .map(
          (row) => `
          <tr>
            <td><span class="sku-pill">${escapeHtml(row.sku)}</span></td>
            <td>${escapeHtml(row.product_name)}</td>
            <td class="num text-success">+${row.total_received}</td>
            <td class="num text-danger">-${row.total_issued}</td>
            <td class="num"><strong>${row.net_change > 0 ? `+${row.net_change}` : row.net_change}</strong></td>
          </tr>
        `
        )
        .join("");
    }

    if (movements.length === 0) {
      els.dailyTimeline.innerHTML = "";
      els.dailyTimelineEmpty.classList.remove("hidden");
    } else {
      els.dailyTimelineEmpty.classList.add("hidden");
      els.dailyTimeline.innerHTML = movements
        .map((m) => {
          const isIn = m.movement_type === "RECEIVE";
          return `
            <div class="timeline-item">
              <div class="timeline-meta">
                <strong>${escapeHtml(m.sku)} — ${escapeHtml(m.reference)}</strong>
                <small>${escapeHtml(m.movement_at.replace("T", " "))}</small>
              </div>
              <span class="status-badge ${isIn ? "status-ok" : "status-low"}">
                ${isIn ? `+${m.quantity} IN` : `-${m.quantity} OUT`}
              </span>
            </div>
          `;
        })
        .join("");
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

// ---------------------------------------------------------------------------
// Modals & History Drawer
// ---------------------------------------------------------------------------

function openAddProductModal() {
  els.productEditMode.value = "add";
  els.productOriginalSku.value = "";
  els.productModalTitle.textContent = "Add New Product";
  els.prodSku.disabled = false;
  els.prodSku.value = "";
  els.prodName.value = "";
  els.prodCategory.value = "";
  els.prodPrice.value = "";
  els.prodReorder.value = "5";
  els.productModalBackdrop.classList.remove("hidden");
  els.prodSku.focus();
}

function openEditProductModal(sku) {
  const product = state.products.find((p) => p.sku === sku);
  if (!product) return;

  els.productEditMode.value = "edit";
  els.productOriginalSku.value = product.sku;
  els.productModalTitle.textContent = `Edit ${product.sku}`;
  els.prodSku.value = product.sku;
  els.prodSku.disabled = true;
  els.prodName.value = product.name;
  els.prodCategory.value = product.category;
  els.prodPrice.value = product.unit_price.toFixed(2);
  els.prodReorder.value = String(product.reorder_level);
  els.productModalBackdrop.classList.remove("hidden");
  els.prodName.focus();
}

function openMovementModal(sku, type) {
  const product = state.products.find((p) => p.sku === sku);
  if (!product) return;

  els.moveSku.value = product.sku;
  els.moveCurrentStock.value = String(product.current_stock);
  els.moveProductSkuLabel.textContent = product.sku;
  els.moveProductNameLabel.textContent = product.name;
  els.moveAvailableLabel.textContent = String(product.current_stock);
  els.moveQty.value = "1";
  els.moveRef.value = "";
  setMovementType(type);
  els.movementModalBackdrop.classList.remove("hidden");
  els.moveQty.focus();
}

function setMovementType(type) {
  state.movementType = type;
  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.moveType === type);
  });
  updateMovementPreview();
}

function updateMovementPreview() {
  const current = Number(els.moveCurrentStock.value || 0);
  const qty = Number(els.moveQty.value || 0);
  if (!Number.isInteger(qty) || qty <= 0) {
    els.movePreviewText.textContent = "Enter a positive whole number.";
    els.movePreviewText.classList.add("danger");
    return;
  }

  const projected = state.movementType === "RECEIVE" ? current + qty : current - qty;
  if (projected < 0) {
    els.movePreviewText.textContent = `Blocked: cannot issue ${qty} when only ${current} available.`;
    els.movePreviewText.classList.add("danger");
  } else {
    els.movePreviewText.textContent = `Projected balance after transaction: ${projected}`;
    els.movePreviewText.classList.remove("danger");
  }
}

async function openHistoryDrawer(sku) {
  const product = state.products.find((p) => p.sku === sku);
  els.historyDrawerTitle.textContent = `Movement History — ${sku}`;
  els.historyDrawerSubtitle.textContent = product
    ? `${product.name} · Current stock: ${product.current_stock}`
    : "";
  els.historyDrawerBody.innerHTML = '<div class="empty-state">Loading history...</div>';
  els.historyDrawerBackdrop.classList.remove("hidden");

  try {
    const data = await apiRequest(`/api/products/${encodeURIComponent(sku)}/movements`);
    const moves = data.movements || [];
    if (moves.length === 0) {
      els.historyDrawerBody.innerHTML = '<div class="empty-state">No movements recorded yet.</div>';
      return;
    }

    els.historyDrawerBody.innerHTML = moves
      .map((m) => {
        const isIn = m.movement_type === "RECEIVE";
        return `
          <div class="timeline-item">
            <div class="timeline-meta">
              <strong>${escapeHtml(m.reference)}</strong>
              <small>${escapeHtml(m.movement_at.replace("T", " "))}</small>
            </div>
            <span class="status-badge ${isIn ? "status-ok" : "status-low"}">
              ${isIn ? `+${m.quantity} RECEIVE` : `-${m.quantity} ISSUE`}
            </span>
          </div>
        `;
      })
      .join("");
  } catch (err) {
    els.historyDrawerBody.innerHTML = `<div class="empty-state">${escapeHtml(err.message)}</div>`;
  }
}

function switchTab(tabName) {
  state.activeTab = tabName;
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    const active = panel.id === `tab-${tabName}`;
    panel.classList.toggle("active", active);
    panel.classList.toggle("hidden", !active);
  });
  if (tabName === "daily") {
    loadDailySummary();
  }
}

// ---------------------------------------------------------------------------
// Event Wiring
// ---------------------------------------------------------------------------

function wireEvents() {
  els.themeToggleBtn.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme");
    applyTheme(current === "dark" ? "light" : "dark");
  });

  els.openAddProductBtn.addEventListener("click", openAddProductModal);
  els.viewLowStockFromBanner.addEventListener("click", () => switchTab("low-stock"));

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  els.searchInput.addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    renderCatalogTable();
  });

  els.showInactiveToggle.addEventListener("change", (e) => {
    state.includeInactive = e.target.checked;
    renderCatalogTable();
  });

  els.categoryPills.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-category]");
    if (!btn) return;
    state.selectedCategory = btn.dataset.category;
    renderCategoryPills();
    renderCatalogTable();
  });

  document.body.addEventListener("click", async (e) => {
    const closeTarget = e.target.closest("[data-close-modal]");
    if (closeTarget) {
      document.getElementById(closeTarget.dataset.closeModal)?.classList.add("hidden");
      return;
    }

    const actionBtn = e.target.closest("[data-action]");
    if (!actionBtn) return;
    const { action, sku } = actionBtn.dataset;

    if (action === "receive") openMovementModal(sku, "RECEIVE");
    else if (action === "issue") openMovementModal(sku, "ISSUE");
    else if (action === "edit") openEditProductModal(sku);
    else if (action === "history") openHistoryDrawer(sku);
    else if (action === "deactivate" || action === "activate") {
      try {
        await apiRequest(`/api/products/${encodeURIComponent(sku)}/${action}`, { method: "POST" });
        showToast(`Product ${sku} ${action === "deactivate" ? "deactivated" : "reactivated"}.`);
        await loadAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    }
  });

  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) backdrop.classList.add("hidden");
    });
  });

  els.closeHistoryDrawerBtn.addEventListener("click", () => {
    els.historyDrawerBackdrop.classList.add("hidden");
  });
  els.historyDrawerBackdrop.addEventListener("click", (e) => {
    if (e.target === els.historyDrawerBackdrop) {
      els.historyDrawerBackdrop.classList.add("hidden");
    }
  });

  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => setMovementType(btn.dataset.moveType));
  });
  els.moveQty.addEventListener("input", updateMovementPreview);

  els.productForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const isEdit = els.productEditMode.value === "edit";
    const payload = {
      sku: els.prodSku.value,
      name: els.prodName.value,
      category: els.prodCategory.value,
      unit_price: Number(els.prodPrice.value),
      reorder_level: Number(els.prodReorder.value),
    };

    try {
      if (isEdit) {
        await apiRequest(`/api/products/${encodeURIComponent(els.productOriginalSku.value)}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showToast(`Updated ${els.productOriginalSku.value}.`);
      } else {
        const res = await apiRequest("/api/products", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast(`Added ${res.product.sku} (${res.product.name}).`);
      }
      els.productModalBackdrop.classList.add("hidden");
      await loadAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.movementForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiRequest("/api/movements", {
        method: "POST",
        body: JSON.stringify({
          sku: els.moveSku.value,
          movement_type: state.movementType,
          quantity: Number(els.moveQty.value),
          reference: els.moveRef.value,
        }),
      });
      els.movementModalBackdrop.classList.add("hidden");
      showToast(
        `${res.movement.movement_type} of ${res.movement.quantity} recorded for ${res.product.sku}. New stock: ${res.product.current_stock}.`
      );
      await loadAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  els.dailyDateInput.addEventListener("change", loadDailySummary);
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

function todayLocalIso() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  els.dailyDateInput.value = todayLocalIso();
  wireEvents();
  loadAllData();
});

"use strict";

const CART_KEY = "hayday_cart_v1";

const state = {
  categories: [],
  products: [],
  productById: new Map(),
  categoryById: new Map(),
  activeCategory: "all",
  search: "",
  cart: loadCart(),
  drafts: new Map(),
  configured: true,
  shopName: "Hay Day Shop",
  submitting: false,
  adminToken: "",
};

const els = {
  shopName: document.getElementById("shopName"),
  searchInput: document.getElementById("searchInput"),
  adminButton: document.getElementById("adminButton"),
  adminOverlay: document.getElementById("adminOverlay"),
  adminModal: document.getElementById("adminModal"),
  closeAdmin: document.getElementById("closeAdmin"),
  adminLoginForm: document.getElementById("adminLoginForm"),
  adminPassword: document.getElementById("adminPassword"),
  adminError: document.getElementById("adminError"),
  adminPanel: document.getElementById("adminPanel"),
  adminList: document.getElementById("adminList"),
  saveAdmin: document.getElementById("saveAdmin"),
  cartButton: document.getElementById("cartButton"),
  cartCount: document.getElementById("cartCount"),
  configBanner: document.getElementById("configBanner"),
  categoryChips: document.getElementById("categoryChips"),
  productGrid: document.getElementById("productGrid"),
  emptyState: document.getElementById("emptyState"),
  sectionTitle: document.getElementById("sectionTitle"),
  resultCount: document.getElementById("resultCount"),
  productCount: document.getElementById("productCount"),
  categoryCount: document.getElementById("categoryCount"),
  cartOverlay: document.getElementById("cartOverlay"),
  cartDrawer: document.getElementById("cartDrawer"),
  closeCart: document.getElementById("closeCart"),
  cartItems: document.getElementById("cartItems"),
  cartEmpty: document.getElementById("cartEmpty"),
  cartSummaryText: document.getElementById("cartSummaryText"),
  clearCart: document.getElementById("clearCart"),
  checkoutButton: document.getElementById("checkoutButton"),
  checkoutOverlay: document.getElementById("checkoutOverlay"),
  checkoutModal: document.getElementById("checkoutModal"),
  closeCheckout: document.getElementById("closeCheckout"),
  orderForm: document.getElementById("orderForm"),
  customerName: document.getElementById("customerName"),
  customerContact: document.getElementById("customerContact"),
  orderNotes: document.getElementById("orderNotes"),
  trapField: document.getElementById("trapField"),
  orderPreview: document.getElementById("orderPreview"),
  submitOrder: document.getElementById("submitOrder"),
  formError: document.getElementById("formError"),
  successOverlay: document.getElementById("successOverlay"),
  successModal: document.getElementById("successModal"),
  successOrderId: document.getElementById("successOrderId"),
  copyOrderId: document.getElementById("copyOrderId"),
  successClose: document.getElementById("successClose"),
  toast: document.getElementById("toast"),
};

/* ---------------- Storage ---------------- */

function loadCart() {
  try {
    const raw = localStorage.getItem(CART_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    const cart = {};
    for (const [id, qty] of Object.entries(parsed || {})) {
      const value = Number(qty);
      if (Number.isInteger(value) && value > 0) cart[id] = Math.min(999, value);
    }
    return cart;
  } catch {
    return {};
  }
}

function saveCart() {
  try {
    localStorage.setItem(CART_KEY, JSON.stringify(state.cart));
  } catch {
    /* Local storage may be disabled — ignore */
  }
}

/* ---------------- Helpers ---------------- */

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function cartCount() {
  return Object.values(state.cart).reduce((sum, qty) => sum + qty, 0);
}

function cartLines() {
  return Object.entries(state.cart).filter(([id]) => state.productById.has(id));
}

function totalPieces() {
  return cartLines().reduce((sum, [, qty]) => sum + qty, 0);
}

let toastTimer = null;
function toast(message) {
  els.toast.textContent = message;
  els.toast.hidden = false;
  requestAnimationFrame(() => els.toast.classList.add("show"));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    els.toast.classList.remove("show");
    setTimeout(() => (els.toast.hidden = true), 220);
  }, 2600);
}

function maxQty(product) {
  if (!product || product.available === false) return 1;
  return Math.max(1, Math.min(999, Number(product.stock) || 999));
}

function clampQty(value, product) {
  const number = Math.round(Number(value));
  if (!Number.isFinite(number)) return 1;
  return Math.max(1, Math.min(maxQty(product), number));
}

function draftFor(id) {
  const product = state.productById.get(id);
  const stored = state.drafts.get(id) || 1;
  return Math.min(stored, maxQty(product));
}

function setDraft(id, value) {
  state.drafts.set(id, clampQty(value, state.productById.get(id)));
}

function packLabel(product) {
  return product.pack_label || `Pack of ${product.pack_size || 50}`;
}

/* ---------------- Rendering ---------------- */

function renderChips() {
  els.categoryChips.replaceChildren();

  const all = el("button", "chip", "");
  all.type = "button";
  all.dataset.category = "all";
  all.append(el("span", null, "🗂️"), el("span", null, "All"));
  if (state.activeCategory === "all") all.classList.add("active");
  all.addEventListener("click", () => selectCategory("all"));
  els.categoryChips.append(all);

  for (const category of state.categories) {
    const chip = el("button", "chip", "");
    chip.type = "button";
    chip.dataset.category = category.id;
    chip.append(
      el("span", null, category.emoji || "📦"),
      el("span", null, category.name)
    );
    if (state.activeCategory === category.id) chip.classList.add("active");
    chip.addEventListener("click", () => selectCategory(category.id));
    els.categoryChips.append(chip);
  }
}

function selectCategory(id) {
  state.activeCategory = id;
  renderChips();
  renderProducts();
  const title =
    id === "all"
      ? "All products"
      : state.categoryById.get(id)?.name || "Products";
  els.sectionTitle.textContent = title;
}

function visibleProducts() {
  const term = state.search.trim().toLowerCase();
  return state.products.filter((product) => {
    if (state.activeCategory !== "all" && product.category !== state.activeCategory) {
      return false;
    }
    if (!term) return true;
    return product.name.toLowerCase().includes(term);
  });
}

function renderProducts() {
  const products = visibleProducts();
  els.productGrid.replaceChildren();

  els.resultCount.textContent = products.length
    ? `${products.length} items`
    : "";
  els.emptyState.hidden = products.length > 0;

  for (const product of products) {
    els.productGrid.append(buildCard(product));
  }
}

function thumbFor(product, extraClass = "") {
  const suffix = extraClass ? ` ${extraClass}` : "";
  if (product.image) {
    const img = document.createElement("img");
    img.className = `card-thumb${suffix}`;
    img.src = product.image;
    img.alt = product.name;
    img.loading = "lazy";
    img.decoding = "async";
    img.width = 46;
    img.height = 46;
    img.addEventListener("error", () => {
      img.replaceWith(
        el("span", `card-emoji${suffix}`, product.emoji || "📦")
      );
    });
    return img;
  }
  return el("span", `card-emoji${suffix}`, product.emoji || "📦");
}

function buildCard(product) {
  const inCart = state.cart[product.id] || 0;
  const card = el("article", "card");
  if (inCart) card.classList.add("in-cart");

  if (inCart) {
    const badge = el("span", "badge-in-cart", `In cart: ${inCart}`);
    card.append(badge);
  }
  if (!product.available) {
    card.classList.add("out-of-stock");
    card.append(el("span", "badge-unavailable", "Unavailable"));
  }

  const top = el("div", "card-top");
  top.append(
    thumbFor(product),
    (() => {
      const info = el("div", null);
      info.append(
        el("div", "card-name", product.name),
        el(
          "div",
          "card-cat",
          `${state.categoryById.get(product.category)?.name || ""} · ${packLabel(product)}`
        ),
        el(
          "div",
          "card-stock",
          product.available ? `Available: ${product.stock} packs` : "Currently out of stock"
        )
      );
      return info;
    })()
  );

  const controls = el("div", "card-controls");

  const stepper = el("div", "stepper");
  const minus = el("button", null, "−");
  minus.type = "button";
  minus.setAttribute("aria-label", "Decrease quantity");
  const input = el("input");
  input.type = "number";
  input.min = "1";
  input.max = "999";
  input.value = String(draftFor(product.id));
  input.setAttribute("aria-label", `Quantity of ${product.name}`);
  const plus = el("button", null, "+");
  plus.type = "button";
  plus.setAttribute("aria-label", "Increase quantity");

  minus.addEventListener("click", () => {
    const next = clampQty(draftFor(product.id) - 1, product);
    setDraft(product.id, next);
    input.value = String(next);
  });
  plus.addEventListener("click", () => {
    const next = clampQty(draftFor(product.id) + 1, product);
    setDraft(product.id, next);
    input.value = String(next);
  });
  input.addEventListener("change", () => {
    const next = clampQty(input.value, product);
    setDraft(product.id, next);
    input.value = String(next);
  });

  stepper.append(minus, input, plus);

  const add = el("button", "add-button", product.available ? "Add" : "Unavailable");
  add.type = "button";
  add.disabled = !product.available;
  add.addEventListener("click", () => {
    if (!product.available) return;
    const inCartNow = state.cart[product.id] || 0;
    const qty = draftFor(product.id);
    if (inCartNow + qty > product.stock) {
      toast(`Only ${product.stock} packs of ${product.name} available`);
      return;
    }
    state.cart[product.id] = inCartNow + qty;
    saveCart();
    updateCartBadge();
    renderProducts();
    renderCart();
    toast(`Added ${product.name} × ${qty} ${packLabel(product)}`);
  });

  controls.append(stepper, add);
  card.append(top, controls);
  return card;
}

function updateCartBadge() {
  const count = cartCount();
  els.cartCount.hidden = count === 0;
  els.cartCount.textContent = String(count);
  els.checkoutButton.disabled = count === 0 || !state.configured;
  els.checkoutButton.title = state.configured
    ? ""
    : "Ordering is not enabled right now";
}

function renderCart() {
  const lines = cartLines();
  els.cartItems.replaceChildren();
  els.cartEmpty.hidden = lines.length > 0;
  els.cartItems.hidden = lines.length === 0;

  for (const [id, qty] of lines) {
    const product = state.productById.get(id);
    const row = el("div", "cart-row");
    row.append(thumbFor(product));

    const info = el("div", "cart-row-info");
    info.append(
      el("div", "cart-row-name", product.name),
      el(
        "div",
        "cart-row-price",
        `${packLabel(product)} · ${state.categoryById.get(product.category)?.name || ""}`
      )
    );

    const stepper = el("div", "stepper");
    const minus = el("button", null, "−");
    minus.type = "button";
    const input = el("input");
    input.type = "number";
    input.min = "1";
    input.max = "999";
    input.value = String(qty);
    const plus = el("button", null, "+");
    plus.type = "button";

    const setQty = (value) => {
      const next = clampQty(value, product);
      state.cart[id] = next;
      saveCart();
      updateCartBadge();
      renderCart();
      renderProducts();
    };
    minus.addEventListener("click", () => setQty(qty - 1));
    plus.addEventListener("click", () => setQty(qty + 1));
    input.addEventListener("change", () => setQty(input.value));

    stepper.append(minus, input, plus);

    const remove = el("button", "remove-button", "🗑️");
    remove.type = "button";
    remove.setAttribute("aria-label", `Remove ${product.name}`);
    remove.addEventListener("click", () => {
      delete state.cart[id];
      saveCart();
      updateCartBadge();
      renderCart();
      renderProducts();
    });

    row.append(info, stepper, remove);
    els.cartItems.append(row);
  }

  const count = cartCount();
  const linesCount = lines.length;
  els.cartSummaryText.textContent =
    count === 0
      ? "Cart is empty"
      : `${linesCount} items · ${count} packs`;
  els.clearCart.hidden = linesCount === 0;
}

/* ---------------- Cart drawer ---------------- */

function openCart() {
  renderCart();
  els.cartOverlay.hidden = false;
  els.cartDrawer.classList.add("open");
  els.cartDrawer.setAttribute("aria-hidden", "false");
  document.body.style.overflow = "hidden";
  els.closeCart.focus();
}

function closeCart() {
  els.cartDrawer.classList.remove("open");
  els.cartDrawer.setAttribute("aria-hidden", "true");
  els.cartOverlay.hidden = true;
  document.body.style.overflow = "";
  els.cartButton.focus();
}

/* ---------------- Checkout ---------------- */

function openCheckout() {
  if (cartCount() === 0) return;
  if (!state.configured) {
    toast("Ordering is not enabled right now.");
    return;
  }
  closeCart();
  const lines = cartLines();
  const pieces = totalPieces();
  els.orderPreview.textContent = `${lines.length} items · ${pieces} packs`;
  els.formError.hidden = true;
  els.checkoutOverlay.hidden = false;
  els.checkoutModal.hidden = false;
  document.body.style.overflow = "hidden";
  els.customerName.focus();
}

function closeCheckout() {
  els.checkoutOverlay.hidden = true;
  els.checkoutModal.hidden = true;
  document.body.style.overflow = "";
  els.cartButton.focus();
}

function showFormError(message) {
  els.formError.textContent = message;
  els.formError.hidden = false;
}

async function submitOrder(event) {
  event.preventDefault();
  if (state.submitting) return;

  const name = els.customerName.value.trim();
  const contact = els.customerContact.value.trim();
  const notes = els.orderNotes.value.trim();

  if (name.length < 2) {
    showFormError("Enter your name (at least 2 characters).");
    els.customerName.focus();
    return;
  }
  const tgOk = /^@[A-Za-z0-9_]{3,32}$/.test(contact);
  if (!tgOk) {
    showFormError("Enter a valid Telegram username like @username (letters/numbers/underscore).");
    els.customerContact.focus();
    return;
  }
  if (cartCount() === 0) {
    showFormError("Your cart is empty.");
    return;
  }

  els.formError.hidden = true;
  state.submitting = true;
  els.submitOrder.disabled = true;
  els.submitOrder.textContent = "Sending...";

  try {
    const response = await fetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        contact,
        notes,
        website: els.trapField.value,
        items: cartLines().map(([id, quantity]) => ({ id, quantity })),
      }),
    });

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      showFormError(data.detail || "Could not send the order. Please try again.");
      return;
    }

    state.cart = {};
    saveCart();
    updateCartBadge();
    renderCart();
    renderProducts();
    els.orderForm.reset();

    els.checkoutOverlay.hidden = true;
    els.checkoutModal.hidden = true;
    els.successOrderId.textContent = data.order_id;
    els.successOverlay.hidden = false;
    els.successModal.hidden = false;
    document.body.style.overflow = "hidden";
    els.successClose.focus();
  } catch {
    showFormError("Could not reach the server. Check your connection and try again.");
  } finally {
    state.submitting = false;
    els.submitOrder.disabled = false;
    els.submitOrder.textContent = "Confirm & send";
  }
}

function closeSuccess() {
  els.successOverlay.hidden = true;
  els.successModal.hidden = true;
  document.body.style.overflow = "";
}

async function copyOrderId() {
  const value = els.successOrderId.textContent;
  try {
    await navigator.clipboard.writeText(value);
    toast("Order number copied");
  } catch {
    toast(value);
  }
}

/* ---------------- Admin ---------------- */

function openAdmin() {
  els.adminOverlay.hidden = false;
  els.adminModal.hidden = false;
  els.adminError.hidden = true;
  document.body.style.overflow = "hidden";
  if (state.adminToken) showAdminPanel();
  else {
    els.adminLoginForm.hidden = false;
    els.adminPanel.hidden = true;
    els.adminPassword.focus();
  }
}

function closeAdmin() {
  els.adminOverlay.hidden = true;
  els.adminModal.hidden = true;
  document.body.style.overflow = "";
  els.adminButton.focus();
}

function showAdminPanel() {
  els.adminLoginForm.hidden = true;
  els.adminPanel.hidden = false;
  renderAdminList();
}

function renderAdminList() {
  els.adminList.replaceChildren();
  for (const product of state.products) {
    const row = el("div", "admin-row");

    const name = el("div", null);
    name.append(
      el("div", "admin-row-name", product.name),
      el("div", "admin-row-pack", packLabel(product))
    );

    const availableLabel = el("label", null, "Available");
    const available = el("input");
    available.type = "checkbox";
    available.checked = Boolean(product.available);
    available.dataset.field = "available";
    available.dataset.id = product.id;

    const qty = el("input");
    qty.type = "number";
    qty.min = "0";
    qty.max = "999999";
    qty.value = String(product.stock || 0);
    qty.dataset.field = "quantity";
    qty.dataset.id = product.id;

    row.append(name, availableLabel, qty);
    availableLabel.append(available);
    els.adminList.append(row);
  }
}

async function adminLogin(event) {
  event.preventDefault();
  els.adminError.hidden = true;
  const password = els.adminPassword.value.trim();
  if (!password) return;
  try {
    const response = await fetch("/api/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      els.adminError.textContent = data.detail || "Incorrect password";
      els.adminError.hidden = false;
      return;
    }
    state.adminToken = data.token || "";
    els.adminPassword.value = "";
    showAdminPanel();
    toast("Signed in to admin");
  } catch {
    els.adminError.textContent = "Could not reach the server. Please try again.";
    els.adminError.hidden = false;
  }
}

async function saveAdmin() {
  const items = [];
  for (const input of els.adminList.querySelectorAll("input[data-id]")) {
    const entry = items.find((x) => x.id === input.dataset.id) || {
      id: input.dataset.id,
    };
    if (!items.includes(entry)) items.push(entry);
    if (input.dataset.field === "available") entry.available = input.checked;
    else entry.quantity = Number(input.value);
  }

  els.saveAdmin.disabled = true;
  els.saveAdmin.textContent = "Saving...";
  try {
    const response = await fetch("/api/admin/stock", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${state.adminToken}`,
      },
      body: JSON.stringify({ items }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      toast(data.detail || "Could not save changes");
      return;
    }
    await refreshCatalog();
    toast("Changes saved");
  } catch {
    toast("Could not reach the server. Please try again.");
  } finally {
    els.saveAdmin.disabled = false;
    els.saveAdmin.textContent = "Save changes";
  }
}

/* ---------------- Init ---------------- */

function pruneCart() {
  let changed = false;
  for (const id of Object.keys(state.cart)) {
    const product = state.productById.get(id);
    const limit = product ? Math.min(999, Number(product.stock) || 0) : 0;
    if (!product || !product.available || limit <= 0) {
      delete state.cart[id];
      changed = true;
    } else if (state.cart[id] > limit) {
      state.cart[id] = limit;
      changed = true;
    }
  }
  if (changed) saveCart();
}

async function refreshCatalog() {
  const response = await fetch("/api/catalog");
  if (!response.ok) throw new Error("catalog failed");
  const data = await response.json();

  state.categories = data.categories || [];
  state.products = data.products || [];
  state.configured = Boolean(data.configured);
  state.shopName = data.shop_name || state.shopName;

  state.productById = new Map(state.products.map((p) => [p.id, p]));
  state.categoryById = new Map(state.categories.map((c) => [c.id, c]));

  els.shopName.textContent = state.shopName;
  document.title = `${state.shopName} — Catalog & Order`;
  els.productCount.textContent = String(state.products.length);
  els.categoryCount.textContent = String(state.categories.length);
  els.configBanner.hidden = state.configured;

  pruneCart();
  renderChips();
  renderProducts();
  renderCart();
  updateCartBadge();
  if (!els.adminPanel.hidden) renderAdminList();
}

async function init() {
  try {
    await refreshCatalog();
  } catch {
    els.emptyState.hidden = false;
    els.emptyState.querySelector("p").textContent =
      "Could not load the catalog. Refresh the page.";
    els.checkoutButton.disabled = true;
  }
}

/* ---------------- Events ---------------- */

els.searchInput.addEventListener("input", () => {
  state.search = els.searchInput.value;
  renderProducts();
});

els.cartButton.addEventListener("click", openCart);
els.closeCart.addEventListener("click", closeCart);
els.cartOverlay.addEventListener("click", closeCart);
els.adminButton.addEventListener("click", openAdmin);
els.closeAdmin.addEventListener("click", closeAdmin);
els.adminOverlay.addEventListener("click", closeAdmin);
els.adminLoginForm.addEventListener("submit", adminLogin);
els.saveAdmin.addEventListener("click", saveAdmin);

els.clearCart.addEventListener("click", () => {
  state.cart = {};
  saveCart();
  updateCartBadge();
  renderCart();
  renderProducts();
  toast("Cart cleared");
});

els.checkoutButton.addEventListener("click", openCheckout);
els.closeCheckout.addEventListener("click", closeCheckout);
els.checkoutOverlay.addEventListener("click", closeCheckout);
els.orderForm.addEventListener("submit", submitOrder);

els.copyOrderId.addEventListener("click", copyOrderId);
els.successClose.addEventListener("click", closeSuccess);
els.successOverlay.addEventListener("click", closeSuccess);

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (!els.successModal.hidden) closeSuccess();
  else if (!els.checkoutModal.hidden) closeCheckout();
  else if (!els.adminModal.hidden) closeAdmin();
  else if (els.cartDrawer.classList.contains("open")) closeCart();
});

init();

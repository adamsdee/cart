import { sessionRequest } from "./shared/api/sessionRequest";

const SURFACE_THEME = {
  purple: "#8B81E1",
  purpleDark: "#3C3489",
  purpleDarker: "#26215C",
  bg: "#F6F4FE",
  card: "#FFFFFF",
  border: "#E4E1F7",
  text: "#26215C",
  textMuted: "#6B688F",
  mint: "#C7FAF3",
  mintDark: "#0F6E56",
  peach: "#F3D2BD",
  peachDark: "#854F0B",
  coral: "#FE8896",
  coralDark: "#993C1D",
};

const PROVIDER_STATUSES = [
  { key: "delivered", label: "Delivered" },
  { key: "customer_unavailable", label: "Customer unavailable" },
  { key: "returned", label: "Returned" },
];

const detectWorkspaceSurface = (hostname, pathname = "/") => {
  if (hostname === "provider.orders.buybetter.ng") return "provider";
  if (hostname === "pickup.orders.buybetter.ng") return "pickup";
  if (hostname === "orders-staging.buybetter.ng" && (pathname === "/provider" || pathname.startsWith("/provider/"))) return "provider";
  if (hostname === "orders-staging.buybetter.ng" && (pathname === "/pickup" || pathname.startsWith("/pickup/"))) return "pickup";
  return null;
};

const escapeHtml = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");

const createApiClient = () => {
  const apiBaseUrl = `${window.location.origin}/api`;

  const request = async (path, options = {}) => {
    const method = (options.method || "GET").toUpperCase();
    const headers = {
      ...(options.body && !(options.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    };
    const response = await sessionRequest(`${apiBaseUrl}${path}`, {
      ...options,
      method,
      headers,
    });
    if (response.status === 204) return null;
    const contentType = response.headers.get("content-type") || "";
    const payload = contentType.includes("application/json") ? await response.json() : await response.text();
    if (!response.ok) {
      const detail = typeof payload === "object" && payload ? payload.detail || payload.message : payload;
      const error = new Error(typeof detail === "string" ? detail : "Request failed");
      error.status = response.status;
      throw error;
    }
    return payload;
  };

  return {
    get: (path) => request(path),
    upload: (path, body) => request(path, { method: "POST", body }),
    post: (path, body) => request(path, { method: "POST", body: body ? JSON.stringify(body) : undefined }),
  };
};

const moneyInputValue = (value) => {
  if (value === null || value === undefined || value === "") return "";
  return new Intl.NumberFormat("en-NG", { style: "currency", currency: "NGN", maximumFractionDigits: 0 }).format(Number(value));
};

const parseAmount = (raw) => {
  const cleaned = String(raw || "").replace(/[^\d.]/g, "").trim();
  if (!cleaned) return null;
  const value = Number(cleaned);
  return Number.isFinite(value) ? value : null;
};

const normalizeStatusClass = (status) => status.replaceAll("_", "-");

const buildPickupCollectionNote = ({ pickupName, releasedBy, note }) =>
  [
    `Picked up by ${pickupName.trim()}`,
    `Released by ${releasedBy.trim()}`,
    "Pickup confirmation accepted by recipient",
    note?.trim() || "",
  ]
    .filter(Boolean)
    .join(" · ");

const parsePickupCollectionNote = (note) => {
  const parts = String(note || "")
    .split(/\s+·\s+/)
    .map((part) => part.trim())
    .filter(Boolean);
  const pickedUpBy = parts.find((part) => part.toLowerCase().startsWith("picked up by "))?.replace(/^picked up by\s+/i, "") || "";
  const releasedBy = parts.find((part) => part.toLowerCase().startsWith("released by "))?.replace(/^released by\s+/i, "") || "";
  const accepted = parts.some((part) => part.toLowerCase() === "pickup confirmation accepted by recipient");
  const noteParts = parts.filter(
    (part) =>
      !/^picked up by\s+/i.test(part) &&
      !/^released by\s+/i.test(part) &&
      part.toLowerCase() !== "pickup confirmation accepted by recipient",
  );
  return { pickedUpBy, releasedBy, accepted, note: noteParts.join(" · ") };
};

const formatDateTime = (value) => {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("en-NG", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Africa/Lagos",
  }).format(date);
};

const isPickupCompleted = (lookup) => lookup?.current_status === "pickup_completed";

const createAuthShell = ({ title, subtitle, error = "", surface }) => `
  <div class="surface-shell ${surface}-surface">
    <div class="surface-card surface-auth-card">
      <div class="surface-badge">BB</div>
      <h1>${title}</h1>
      <p class="surface-subtitle">${subtitle}</p>
      <form class="surface-auth-form" data-surface-login>
        <label>Email<input name="email" type="email" autocomplete="username" required /></label>
        <label>Password<input name="password" type="password" autocomplete="current-password" required /></label>
        ${error ? `<p class="surface-error">${error}</p>` : ""}
        <button type="submit" class="surface-primary-btn">Sign in</button>
      </form>
    </div>
  </div>
`;

const createToolbar = ({ title, subtitle, userName, logoutLabel = "Log out" }) => `
  <header class="surface-header">
    <div class="surface-badge">BB</div>
    <div class="surface-header-copy">
      <h1>${title}</h1>
      <p>${subtitle}</p>
    </div>
    <div class="surface-header-actions">
      <span class="surface-user-chip">${userName}</span>
      <button type="button" class="surface-secondary-btn" data-surface-logout>${logoutLabel}</button>
    </div>
  </header>
`;

const providerDetailsForm = (order) => `<details data-provider-details="${escapeHtml(order.id)}"><summary>Delivery details · Optional</summary>
  <p class="surface-row-subtitle">Add before or after delivery. Blank fields never block completion.</p>
  <div data-evidence-history>Open to load saved details.</div>
  <form data-evidence-form="${escapeHtml(order.id)}" data-assignment="${escapeHtml(order.provider_assignment_id)}" data-attempt="${escapeHtml(order.attempt_number || 1)}" data-request-id="${crypto.randomUUID()}">
    <label class="surface-field-label">Rider name (optional)<input class="surface-input" name="rider_name" maxlength="255" /></label>
    <label class="surface-field-label">Rider phone / reference (optional)<input class="surface-input" name="rider_contact" maxlength="255" /></label>
    <label class="surface-field-label">Recipient (optional)<input class="surface-input" name="recipient" maxlength="255" /></label>
    <label class="surface-field-label">Photo or document (optional)<input class="surface-input" name="attachment" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" /></label>
    <p class="surface-row-subtitle">JPG, PNG, WEBP or PDF. Up to 10 MB.</p>
    <label class="surface-field-label">Note (optional)<textarea class="surface-textarea" name="note" maxlength="2000"></textarea></label>
    <p role="status" data-evidence-result></p><button class="surface-primary-btn" type="submit">Save available details</button>
  </form></details>`;

const renderProviderSurface = (state) => {
  if (!state.user) {
    return createAuthShell({
      title: "Provider workspace",
      subtitle: "Sign in to update your assigned deliveries.",
      error: state.error,
      surface: "provider",
    });
  }

  return `
    <div class="surface-shell provider-surface">
      ${createToolbar({
        title: "BuyBetter deliveries",
        subtitle: `${state.orders.length} orders assigned to you`,
        userName: state.user.name,
      })}
      ${state.error ? `<div class="surface-banner surface-banner-error">${state.error}</div>` : ""}
      <section class="provider-table-card">
        <table class="provider-table">
          <thead>
            <tr>
              <th>Order</th>
              <th>What happened</th>
              <th>Fee</th>
              <th>Note</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            ${state.orders
              .map(
                (order) => `
                  <tr>
                    <td>
                      <div class="surface-row-title">${order.external_order_ref} · ${order.customer_name}</div>
                      <div class="surface-row-subtitle">${order.destination_label}</div>
                      ${order.provider_instruction ? `<div class="surface-row-note">${escapeHtml(order.provider_instruction)}</div>` : ""}
                    </td>
                    <td>
                      <div class="surface-status-row">
                        ${(order.current_status === "delivered" ? [] : PROVIDER_STATUSES).map(
                          (status) => `
                            <button type="button" class="surface-status-btn ${order.formStatus === status.key ? `active ${normalizeStatusClass(status.key)}` : ""}" data-provider-status="${status.key}" data-order-id="${order.id}">
                              ${status.label}
                            </button>
                          `
                        ).join("")}
                      </div>
                    </td>
                    <td><input class="surface-input" data-provider-fee="${order.id}" value="${order.formFee}" placeholder="₦ amount" /></td>
                    <td><textarea class="surface-textarea" data-provider-note="${order.id}" placeholder="Optional">${order.formNote}</textarea></td>
                    <td>${order.current_status === "delivered" ? '<strong>Delivered</strong>' : `<button type="button" class="surface-primary-btn" data-provider-save="${order.id}">Save</button>`}</td>
                  </tr><tr><td colspan="5">${providerDetailsForm(order)}</td></tr>
                `
              )
              .join("")}
          </tbody>
        </table>
      </section>
      <section class="provider-card-list">
        ${state.orders
          .map(
            (order) => `
              <article class="provider-mobile-card">
                <div class="surface-row-title">${order.external_order_ref} · ${order.customer_name}</div>
                <div class="surface-row-subtitle">${order.destination_label}</div>
                ${order.provider_instruction ? `<div class="surface-row-note">${escapeHtml(order.provider_instruction)}</div>` : ""}
                <div class="surface-field-label">What happened?</div>
                <div class="surface-status-row">
                  ${(order.current_status === "delivered" ? [] : PROVIDER_STATUSES).map(
                    (status) => `
                      <button type="button" class="surface-status-btn ${order.formStatus === status.key ? `active ${normalizeStatusClass(status.key)}` : ""}" data-provider-status="${status.key}" data-order-id="${order.id}">
                        ${status.label}
                      </button>
                    `
                  ).join("")}
                </div>
                <div class="surface-field-label">Delivery fee</div>
                <input class="surface-input" data-provider-fee="${order.id}" value="${order.formFee}" placeholder="₦ amount" />
                <div class="surface-field-label">Note (optional)</div>
                <textarea class="surface-textarea surface-textarea-lg" data-provider-note="${order.id}" placeholder="Anything the team should know">${order.formNote}</textarea>
                ${order.current_status === "delivered" ? '<strong>Delivered</strong>' : `<button type="button" class="surface-primary-btn provider-mobile-save" data-provider-save="${order.id}">Save update</button>`}
                ${providerDetailsForm(order)}
              </article>
            `
          )
          .join("")}
      </section>
      ${state.toast ? `<div class="surface-toast is-visible">${state.toast}</div>` : ""}
    </div>
  `;
};

const renderPickupSurface = (state) => {
  if (!state.user) {
    return createAuthShell({
      title: "Pickup desk",
      subtitle: "Sign in with your Cart Titan staff account.",
      error: state.error,
      surface: "pickup",
    });
  }
  const pickupCompleted = isPickupCompleted(state.lookup);
  const pickupProof = pickupCompleted ? parsePickupCollectionNote(state.lookup.pickup_completion_note) : null;
  const pickupCompletedAt = pickupCompleted ? formatDateTime(state.lookup.pickup_completed_at) : "";

  return `
    <div class="surface-shell pickup-surface">
      ${createToolbar({
        title: "Pickup desk",
        subtitle: "Look up a pickup order by order ID and confirm collection.",
        userName: state.user.name,
      })}
      ${state.error ? `<div class="surface-banner surface-banner-error">${state.error}</div>` : ""}
      <section class="surface-card pickup-search-card">
        <form class="pickup-search-box" data-pickup-lookup>
          <input class="surface-input" name="order_reference" value="${state.search}" placeholder="Search by order ID" />
          <button type="submit" class="surface-primary-btn">Find order</button>
        </form>
      </section>
      ${
        state.lookup
          ? `
            <div class="pickup-result-list">
              <article class="pickup-result-card selected">
                <div>
                  <div class="surface-row-title">${state.lookup.external_order_ref} · ${state.lookup.customer_name}</div>
                  <div class="surface-row-subtitle">${state.lookup.item_count} items · ${state.lookup.pickup_location_label}</div>
                </div>
                <span class="pickup-ready-pill ${pickupCompleted ? "completed" : ""}">${pickupCompleted ? "Collected" : "Ready"}</span>
              </article>
            </div>
            <section class="surface-card pickup-confirm-card">
              <div class="surface-row-title">${state.lookup.external_order_ref} · ${state.lookup.customer_name}</div>
              <div class="surface-row-subtitle">${state.lookup.pickup_location_label}</div>
              ${
                pickupCompleted
                  ? `
                    <div class="pickup-already-panel">
                      <div>
                        <span>Already picked up</span>
                        <strong>${escapeHtml(pickupProof?.pickedUpBy || "Recipient not captured")}</strong>
                      </div>
                      <div>
                        <span>Picked up at</span>
                        <strong>${escapeHtml(pickupCompletedAt || "Time not captured")}</strong>
                      </div>
                      <div>
                        <span>Released by</span>
                        <strong>${escapeHtml(pickupProof?.releasedBy || state.lookup.pickup_completed_by || "Staff not captured")}</strong>
                      </div>
                      <div>
                        <span>Legal confirmation</span>
                        <strong>${pickupProof?.accepted ? "Accepted by recipient" : "Not captured"}</strong>
                      </div>
                    </div>
                    ${pickupProof?.note ? `<div class="pickup-success-panel">${escapeHtml(pickupProof.note)}</div>` : ""}
                  `
                  : `
                    <label class="surface-field-label">Released by</label>
                    <input class="surface-input" value="${escapeHtml(state.user.name)}" disabled />
                    <label class="surface-field-label">Person picking up *</label>
                    <input class="surface-input" data-pickup-name value="${escapeHtml(state.pickupName)}" placeholder="Full name of person collecting" />
                    <label class="pickup-legal-check">
                      <input type="checkbox" data-pickup-legal ${state.legalAccepted ? "checked" : ""} />
                      <span>I confirm I am the customer or authorised to collect this order, and I accept responsibility for the items collected.</span>
                    </label>
                    <label class="surface-field-label">Note (optional)</label>
                    <textarea class="surface-textarea surface-textarea-lg" data-pickup-note placeholder="Only needed if something is unusual">${escapeHtml(state.note)}</textarea>
                    <button type="button" class="surface-primary-btn pickup-confirm-btn" data-pickup-confirm="${state.lookup.id}" ${state.pickupName.trim() && state.legalAccepted ? "" : "disabled"}>Confirm pickup</button>
                    ${state.toast ? `<div class="pickup-success-panel">${state.toast}</div>` : ""}
                  `
              }
            </section>
          `
          : ""
      }
    </div>
  `;
};

const mountProviderSurface = ({ app, api }) => {
  const state = {
    user: null,
    orders: [],
    error: "",
    toast: "",
  };

  const hydrateOrders = (payload) =>
    (payload.items || []).map((order) => ({
      ...order,
      formStatus: "delivered",
      formFee: moneyInputValue(order.actual_delivery_cost_amount),
      formNote: "",
    }));

  const loadSession = async () => {
    try {
      const user = await api.get("/auth/me");
      if (!(user.role_codes || []).includes("provider_user")) {
        state.error = "This account is not allowed to use the provider workspace.";
        state.user = null;
        render();
        return;
      }
      state.user = user;
      const orders = await api.get("/provider-workspace/orders");
      state.orders = hydrateOrders(orders);
      state.error = "";
      render();
    } catch (error) {
      state.user = null;
      state.orders = [];
      state.error = error.status && error.status !== 401 ? error.message : "";
      render();
    }
  };

  const render = () => {
    app.innerHTML = renderProviderSurface(state);
  };

  const loadEvidence = async (details) => {
    const orderId = details.getAttribute("data-provider-details");
    const history = details.querySelector("[data-evidence-history]");
    try {
      const data = await api.get(`/orders/${orderId}/delivery-details`);
      history.innerHTML = data.items.length ? data.items.map(row => `<div class="surface-row-note"><strong>${escapeHtml(row.captured_by)} · ${escapeHtml(new Date(row.captured_at).toLocaleString())}</strong>
        ${[row.rider_name, row.rider_contact, row.recipient, row.note].filter(Boolean).map(value => `<div>${escapeHtml(value)}</div>`).join("")}
        ${row.has_attachment ? `<a href="/api/orders/${encodeURIComponent(orderId)}/delivery-details/${encodeURIComponent(row.id)}/attachment">Download ${escapeHtml(row.attachment_name || "attachment")}</a>` : ""}</div>`).join("") : "No optional details saved.";
    } catch (error) { history.textContent = "Could not load optional details. Close and reopen to try again."; }
  };
  app.addEventListener("toggle", event => {
    const details = event.target.closest?.("[data-provider-details]");
    if (details?.open) void loadEvidence(details);
  }, true);
  app.addEventListener("change", event => {
    const form = event.target.closest?.("[data-evidence-form]");
    if (form) form.dataset.requestId = crypto.randomUUID();
  });
  app.addEventListener("submit", async event => {
    const form = event.target.closest("[data-evidence-form]");
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    if (button.disabled) return;
    button.disabled = true;
    const result = form.querySelector("[data-evidence-result]");
    const data = new FormData(form);
    data.set("request_id", form.dataset.requestId);
    data.set("expected_assignment_id", form.dataset.assignment);
    data.set("expected_attempt", form.dataset.attempt);
    const file = data.get("attachment");
    if (file instanceof File && !file.size) data.delete("attachment");
    try {
      const response = await api.upload(`/orders/${form.dataset.evidenceForm}/delivery-details`, data);
      form.reset(); form.dataset.requestId = crypto.randomUUID(); result.textContent = response.id ? "Available details saved." : "No details were added.";
      await loadEvidence(form.closest("details"));
    } catch (error) { result.textContent = `${error.message}. This does not block delivery completion.`; }
    finally { button.disabled = false; }
  });

  app.addEventListener("submit", async (event) => {
    const loginForm = event.target.closest("[data-surface-login]");
    if (loginForm) {
      event.preventDefault();
      const formData = new FormData(loginForm);
      try {
        await api.post("/auth/login", {
          email: String(formData.get("email") || ""),
          password: String(formData.get("password") || ""),
        });
        await loadSession();
      } catch (error) {
        state.error = error.message;
        render();
      }
      return;
    }
  });

  app.addEventListener("click", async (event) => {
    const logoutButton = event.target.closest("[data-surface-logout]");
    if (logoutButton) {
      await api.post("/auth/logout");
      state.user = null;
      state.orders = [];
      state.toast = "";
      state.error = "";
      render();
      return;
    }
    const statusButton = event.target.closest("[data-provider-status]");
    if (statusButton) {
      const orderId = statusButton.getAttribute("data-order-id");
      const status = statusButton.getAttribute("data-provider-status");
      state.orders = state.orders.map((order) => (order.id === orderId ? { ...order, formStatus: status } : order));
      app.querySelectorAll(`[data-order-id="${orderId}"][data-provider-status]`).forEach(button => {
        button.className = `surface-status-btn ${button.dataset.providerStatus === status ? `active ${normalizeStatusClass(status)}` : ""}`;
      });
      return;
    }
    const saveButton = event.target.closest("[data-provider-save]");
    if (saveButton) {
      const orderId = saveButton.getAttribute("data-provider-save");
      const order = state.orders.find((item) => item.id === orderId);
      if (!order) return;
      const feeInput = app.querySelector(`[data-provider-fee="${orderId}"]`);
      const noteInput = app.querySelector(`[data-provider-note="${orderId}"]`);
      const payload = {
        provider_status_code: order.formStatus,
        expected_assignment_id: order.provider_assignment_id,
        delivery_fee_amount: parseAmount(feeInput?.value),
        note: noteInput?.value?.trim() || null,
      };
      try {
        await api.post(`/provider-workspace/orders/${orderId}/status-update`, payload);
        state.toast = "Update saved";
        const orders = await api.get("/provider-workspace/orders");
        state.orders = hydrateOrders(orders);
        state.error = "";
        render();
        window.setTimeout(() => {
          state.toast = "";
          render();
        }, 1600);
      } catch (error) {
        state.error = error.message;
        render();
      }
    }
  });

  app.addEventListener("input", (event) => {
    const feeInput = event.target.closest("[data-provider-fee]");
    if (feeInput) {
      const orderId = feeInput.getAttribute("data-provider-fee");
      state.orders = state.orders.map((order) => (order.id === orderId ? { ...order, formFee: feeInput.value } : order));
      return;
    }
    const noteInput = event.target.closest("[data-provider-note]");
    if (noteInput) {
      const orderId = noteInput.getAttribute("data-provider-note");
      state.orders = state.orders.map((order) => (order.id === orderId ? { ...order, formNote: noteInput.value } : order));
    }
  });

  render();
  loadSession();
};

const mountPickupSurface = ({ app, api }) => {
  const state = {
    user: null,
    search: "",
    lookup: null,
    pickupName: "",
    legalAccepted: false,
    note: "",
    error: "",
    toast: "",
  };

  const render = () => {
    app.innerHTML = renderPickupSurface(state);
  };

  const updateConfirmButtonState = () => {
    const button = app.querySelector("[data-pickup-confirm]");
    if (button) {
      button.disabled = !(state.pickupName.trim() && state.legalAccepted);
    }
  };

  const loadSession = async () => {
    try {
      const user = await api.get("/auth/me");
      if (!(user.permissions || []).includes("pickup.collection.record")) {
        state.error = "This account cannot use the pickup desk.";
        state.user = null;
        render();
        return;
      }
      state.user = user;
      state.error = "";
      render();
    } catch (error) {
      state.user = null;
      state.error = error.status && error.status !== 401 ? error.message : "";
      render();
    }
  };

  app.addEventListener("submit", async (event) => {
    const loginForm = event.target.closest("[data-surface-login]");
    if (loginForm) {
      event.preventDefault();
      const formData = new FormData(loginForm);
      try {
        await api.post("/auth/login", {
          email: String(formData.get("email") || ""),
          password: String(formData.get("password") || ""),
        });
        await loadSession();
      } catch (error) {
        state.error = error.message;
        render();
      }
      return;
    }
    const lookupForm = event.target.closest("[data-pickup-lookup]");
    if (lookupForm) {
      event.preventDefault();
      const formData = new FormData(lookupForm);
      state.search = String(formData.get("order_reference") || "").trim();
      if (!state.search) {
        state.error = "Enter an order ID.";
        render();
        return;
      }
      try {
        state.lookup = await api.get(`/pickup-workspace/orders/lookup?order_reference=${encodeURIComponent(state.search)}`);
        state.pickupName = "";
        state.legalAccepted = false;
        state.note = "";
        state.error = "";
        state.toast = "";
        render();
      } catch (error) {
        state.lookup = null;
        state.error = error.message;
        state.toast = "";
        render();
      }
    }
  });

  app.addEventListener("click", async (event) => {
    const logoutButton = event.target.closest("[data-surface-logout]");
    if (logoutButton) {
      await api.post("/auth/logout");
      state.user = null;
      state.lookup = null;
      state.search = "";
      state.pickupName = "";
      state.legalAccepted = false;
      state.note = "";
      state.error = "";
      state.toast = "";
      render();
      return;
    }
    const confirmButton = event.target.closest("[data-pickup-confirm]");
    if (confirmButton && state.lookup) {
      if (isPickupCompleted(state.lookup)) {
        state.error = "";
        render();
        return;
      }
      if (!state.pickupName.trim()) {
        state.error = "Enter the name of the person picking up.";
        render();
        return;
      }
      if (!state.legalAccepted) {
        state.error = "Confirm the pickup authority before completing collection.";
        render();
        return;
      }
      try {
        await api.post(`/pickup-workspace/orders/${state.lookup.id}/collect`, {
          expected_attempt: state.lookup.attempt_number,
          note: buildPickupCollectionNote({
            pickupName: state.pickupName,
            releasedBy: state.user.name,
            note: state.note,
          }),
        });
        state.lookup = await api.get(`/pickup-workspace/orders/lookup?order_reference=${encodeURIComponent(state.search)}`);
        state.pickupName = "";
        state.legalAccepted = false;
        state.note = "";
        state.toast = "Marked as collected";
        state.error = "";
        render();
      } catch (error) {
        state.error = error.message;
        render();
      }
    }
  });

  app.addEventListener("input", (event) => {
    const nameInput = event.target.closest("[data-pickup-name]");
    if (nameInput) {
      state.pickupName = nameInput.value;
      updateConfirmButtonState();
      return;
    }
    const noteInput = event.target.closest("[data-pickup-note]");
    if (noteInput) {
      state.note = noteInput.value;
    }
  });

  app.addEventListener("change", (event) => {
    const legalInput = event.target.closest("[data-pickup-legal]");
    if (legalInput) {
      state.legalAccepted = legalInput.checked;
      updateConfirmButtonState();
    }
  });

  render();
  loadSession();
};

const mountSpecialSurface = ({ app, surface }) => {
  document.body.classList.add("surface-body");
  document.title = surface === "provider" ? "BuyBetter Provider Workspace" : "BuyBetter Pickup Desk";
  const api = createApiClient();
  if (surface === "provider") {
    mountProviderSurface({ app, api });
    return;
  }
  mountPickupSurface({ app, api });
};

export { buildPickupCollectionNote, detectWorkspaceSurface, mountSpecialSurface, parsePickupCollectionNote, renderPickupSurface };

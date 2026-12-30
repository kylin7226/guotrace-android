/*
 * GuoTrace Android Lovelace card
 * Reads merged parcels via the guotrace_android/packages WebSocket API.
 * SPDX-License-Identifier: GPL-3.0-only
 */
const CARD_TAG = "guotrace-android-card";
const WS_TYPE = "guotrace_android/packages";
const WS_REFRESH = "guotrace_android/refresh";
const WS_NOTE = "guotrace_android/note";
const WS_FOLLOW = "guotrace_android/follow";
const WS_HIDE = "guotrace_android/hide";
const WS_ORGANIZER = "guotrace_android/organizer";
const WS_INSTALL = "guotrace_android/install";

const STATUS_META = {
  ready_for_pickup: { label: "待取", icon: "▣", color: "#1689f5" },
  out_for_delivery: { label: "派送中", icon: "➜", color: "#008470" },
  in_transit: { label: "运输中", icon: "↝", color: "#536c84" },
  pending_shipment: { label: "待发货", icon: "◷", color: "#986007" },
  delivered: { label: "已完成", icon: "✓", color: "#4a7c59" },
  picked_up: { label: "已取件", icon: "✓", color: "#4a7c59" },
  returned: { label: "退回", icon: "↩", color: "#a74618" },
  cancelled: { label: "取消", icon: "✕", color: "#765b51" },
  exception: { label: "异常", icon: "!", color: "#c0392b" },
  unknown: { label: "其他", icon: "?", color: "#675d80" },
};

const APP_NAMES = {
  cainiao: "菜鸟", pdd: "拼多多", jd: "京东", sf: "顺丰", fengchao: "丰巢",
  kuaidi100: "快递100",
};

const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[ch]));

// Theme presets (light/dark), ported from the GuoTrace card presets.
const PRESETS = {
  ocean: {
    light: { bg: "#f4f9ff", text: "#112e4d", accent: "#1689f5", chip: "#e3f0fd", border: "#d5e6f7" },
    dark: { bg: "#0d1f33", text: "#e6f1fb", accent: "#5fb2ff", chip: "#16324d", border: "#24425f" },
  },
  meadow: {
    light: { bg: "#f3faf4", text: "#1e3a2b", accent: "#008470", chip: "#e0f2ea", border: "#d2e8dd" },
    dark: { bg: "#10261f", text: "#e2f3ea", accent: "#3fc9a5", chip: "#1b3a30", border: "#28503f" },
  },
  apricot: {
    light: { bg: "#fdf7f0", text: "#4a3320", accent: "#986007", chip: "#f8ead6", border: "#eeddc4" },
    dark: { bg: "#2b1f14", text: "#f6e9d8", accent: "#e8a33d", chip: "#3d2c1b", border: "#54402a" },
  },
  iris: {
    light: { bg: "#f7f4fd", text: "#33284d", accent: "#675d80", chip: "#ece6f8", border: "#e0d8f0" },
    dark: { bg: "#1e1830", text: "#ece6f8", accent: "#a898d8", chip: "#2c2444", border: "#3d3358" },
  },
};

class GuotraceAndroidCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.state = {
      group: "all", app: "all", expanded: null, refreshing: false,
      installing: false, showHidden: false,
    };
    this.data = null;
    this.rendered = false;
    this._sub = null;
    this._subscribed = false;
  }

  setConfig(config) {
    this.config = config || {};
    this._build();
  }

  set hass(hass) {
    const themeChanged = this._hass && hass.themes &&
      hass.themes.dark !== this._hass.themes?.dark;
    this._hass = hass;
    if (themeChanged) this._applyTheme();
    if (!this._subscribed) {
      this._subscribed = true;
      this._subscribe();
      this._load();
    } else if (this.data) {
      this._render();
    }
  }

  connectedCallback() {
    if (this._hass && this._subscribed && !this._sub) {
      this._subscribe();
      if (!this.data) this._load();
    }
  }

  disconnectedCallback() {
    if (this._sub) {
      this._sub.then((unsub) => unsub()).catch(() => {});
      this._sub = null;
    }
  }

  get _preset() {
    return PRESETS[this.config.theme_preset || "ocean"] || PRESETS.ocean;
  }

  _applyTheme() {
    const root = this.shadowRoot.querySelector(".card-root");
    if (!root) return;
    const dark = !!(this._hass && this._hass.themes && this._hass.themes.dark);
    const p = dark ? this._preset.dark : this._preset.light;
    root.style.setProperty("--gt-bg", this.config.background || p.bg);
    root.style.setProperty("--gt-text", this.config.text_color || p.text);
    root.style.setProperty("--gt-accent", this.config.accent_color || p.accent);
    root.style.setProperty("--gt-chip", p.chip);
    root.style.setProperty("--gt-border", p.border);
  }

  _subscribe() {
    if (this._sub || !this._hass) return;
    this._sub = this._hass.connection.subscribeEvents(
      () => { this._load(); },
      "guotrace_android_updated",
    );
  }

  _load() {
    if (!this._hass) return;
    const msg = { type: WS_TYPE };
    if (this.config.summary_only) msg.summary_only = true;
    this._hass.callWS(msg).then(
      (packet) => { this.data = packet; this._render(); },
      () => {},
    );
  }

  _refresh() {
    if (this.state.refreshing) return;
    this.state.refreshing = true;
    this._render();
    this._hass.callWS({ type: WS_REFRESH }).then(
      () => { this.state.refreshing = false; this._render(); },
      () => { this.state.refreshing = false; this._render(); },
    );
  }

  _send(command, parcelId, body) {
    const msg = { type: command, parcel_id: parcelId };
    if (body !== undefined) Object.assign(msg, body);
    this._hass.callWS(msg).then(
      (result) => {
        if (this.data) {
          for (const account of this.data.accounts || []) {
            for (const item of account.items || []) {
              if (item.parcel_id === parcelId) {
                if (command === WS_NOTE) item.note = (body.note || "");
                if (command === WS_FOLLOW) item.followed = !!body.follow;
                if (command === WS_HIDE) item.hidden = !!body.hidden;
                if (command === WS_ORGANIZER && result) {
                  item.alias = result.alias || "";
                  item.title = result.alias || item.title;
                  item.collected = !!result.collected;
                }
              }
            }
          }
          if (command === WS_ORGANIZER) this._load();
          else this._render();
        }
      },
      () => {},
    );
  }

  get _accounts() {
    return (this.data && this.data.accounts) || [];
  }

  get _items() {
    const out = [];
    for (const account of this._accounts) {
      for (const item of account.items || []) {
        out.push({ ...item, _app: item.source || account.app, _entry: account.entry_id });
      }
    }
    // Deduplicate by waybill, keeping the most complete row.
    const merged = new Map();
    for (const item of out) {
      const key = (item.tracking_number || "").toUpperCase() || item.parcel_id;
      const prev = merged.get(key);
      if (!prev || (item.pickup_code && !prev.pickup_code)) merged.set(key, item);
    }
    return [...merged.values()];
  }

  get _apps() {
    const apps = new Set();
    for (const account of this._accounts) {
      for (const app of (account.app || "").split(",")) {
        if (app) apps.add(app.trim());
      }
    }
    return [...apps];
  }

  _build() {
    this.shadowRoot.innerHTML = `
      <style>${this._styles()}</style>
      <div class="card-root">
        <div class="header">
          <span class="title">${esc(this.config.title || "📦 快递")}</span>
          <span class="header-actions">
            <button class="install" title="更新应用">⬆</button>
            <button class="refresh" title="刷新">↻</button>
          </span>
        </div>
        <div class="chips" id="chips"></div>
        <div class="apps" id="apps"></div>
        <div class="login" id="login" hidden></div>
        <div class="list" id="list"></div>
      </div>`;
    this.rendered = true;
    this._applyTheme();
    this.shadowRoot.querySelector(".refresh").addEventListener("click",
      () => this._refresh());
    this.shadowRoot.querySelector(".install").addEventListener("click",
      () => this._install());
    this._render();
  }

  _install() {
    if (this.state.installing) return;
    this.state.installing = true;
    this._render();
    this._hass.callWS({ type: WS_INSTALL }).then(
      () => { this.state.installing = false; this._refresh(); },
      () => { this.state.installing = false; this._render(); },
    );
  }

  _styles() {
    return `
      :host { display: block; }
      .card-root {
        background: var(--gt-bg, var(--card-background-color, #fff));
        color: var(--gt-text, var(--primary-text-color, #112e4d));
        border: 1px solid var(--gt-border, transparent);
        border-radius: 12px;
        padding: 14px 16px;
        box-shadow: var(--card-elevation, 0 1px 4px rgba(0,0,0,.12));
        font-family: var(--font-family, system-ui, sans-serif);
      }
      .header { display: flex; align-items: center; justify-content: space-between; }
      .title { font-size: 1.1em; font-weight: 600; }
      .refresh {
        border: none; background: transparent; cursor: pointer;
        font-size: 1.15em; color: inherit; opacity: .7;
      }
      .refresh:hover { opacity: 1; }
      .refresh.spinning { animation: spin 1s linear infinite; }
      .install:hover { opacity: 1; }
      .install.spinning { animation: spin 1s linear infinite; }
      .header-actions { display: flex; align-items: center; gap: 2px; }
      .install {
        border: none; background: transparent; cursor: pointer;
        font-size: 1.05em; color: inherit; opacity: .7;
      }
      @keyframes spin { to { transform: rotate(360deg); } }
      .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 4px; }
      .chip {
        border: 1px solid var(--gt-border, transparent); border-radius: 14px;
        padding: 3px 10px; font-size: .8em; cursor: pointer;
        background: var(--gt-chip, rgba(128,128,128,.12));
        display: inline-flex; gap: 4px; align-items: center;
      }
      .chip.active { background: var(--gt-accent, #1689f5); color: #fff; }
      .chip .n { font-weight: 700; }
      .apps { display: flex; gap: 6px; margin: 4px 0 8px; font-size: .78em; }
      .app-tab { cursor: pointer; opacity: .65; padding: 2px 8px; border-radius: 10px; }
      .app-tab.active { background: var(--gt-chip, rgba(22,137,245,.15)); opacity: 1; }
      .login {
        margin: 6px 0; padding: 6px 10px; border-radius: 8px; font-size: .8em;
        background: rgba(192,57,43,.12); color: #a13326;
      }
      .list { display: flex; flex-direction: column; gap: 8px; margin-top: 6px; }
      .row {
        border: 1px solid var(--gt-border, rgba(128,128,128,.18)); border-radius: 10px;
        padding: 8px 10px; cursor: pointer;
      }
      .row:hover { background: rgba(128,128,128,.06); }
      .row.followed { border-color: var(--gt-accent, #1689f5); }
      .row.hidden-row { opacity: .5; }
      .row-main { display: flex; align-items: center; gap: 8px; }
      .status-icon { color: var(--accent, var(--gt-accent, #1689f5)); font-size: 1.05em; }
      .row-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .carrier { font-size: .78em; opacity: .7; }
      .time { font-size: .72em; opacity: .55; white-space: nowrap; }
      .code {
        font-weight: 700; color: var(--gt-accent, #1689f5); cursor: pointer;
        padding: 2px 8px; border-radius: 8px; background: var(--gt-chip, rgba(22,137,245,.1));
        font-size: .85em;
      }
      .code.copied { background: rgba(0,132,112,.15); color: #008470; }
      .eta { font-size: .72em; opacity: .7; white-space: nowrap; }
      .courier a { color: var(--gt-accent, #1689f5); text-decoration: none; }
      .courier, .received { font-size: .78em; opacity: .8; }
      .actions { display: flex; gap: 4px; align-items: center; }
      .act {
        border: none; background: transparent; cursor: pointer; padding: 2px 4px;
        font-size: .9em; color: inherit; opacity: .55; border-radius: 6px;
      }
      .act:hover { opacity: 1; background: var(--gt-chip, rgba(128,128,128,.12)); }
      .act.on { opacity: 1; color: var(--gt-accent, #1689f5); }
      .note { margin-top: 4px; font-size: .78em; opacity: .8; font-style: italic; }
      .detail { margin-top: 8px; font-size: .8em; opacity: .85; }
      .detail .track {
        color: var(--gt-accent, #1689f5); text-decoration: none; font-size: .9em;
      }
      .timeline { list-style: none; padding: 0; margin: 6px 0 0; border-left: 2px solid var(--gt-accent, rgba(22,137,245,.3)); }
      .timeline li { padding: 2px 0 2px 10px; }
      .timeline .t { opacity: .55; font-size: .85em; margin-right: 6px; }
      .empty { text-align: center; opacity: .5; padding: 18px 0; font-size: .85em; }
      .app-badge { font-size: .68em; opacity: .6; border: 1px solid var(--gt-border, rgba(128,128,128,.3)); border-radius: 6px; padding: 0 5px; }
    `;
  }

  _render() {
    if (!this.rendered || !this.data) return;
    const chips = this.shadowRoot.getElementById("chips");
    const apps = this.shadowRoot.getElementById("apps");
    const list = this.shadowRoot.getElementById("list");
    const login = this.shadowRoot.getElementById("login");
    const refresh = this.shadowRoot.querySelector(".refresh");
    refresh.classList.toggle("spinning", this.state.refreshing);
    const install = this.shadowRoot.querySelector(".install");
    install.classList.toggle("spinning", this.state.installing);

    const items = this._items;
    const counts = {};
    for (const item of items) {
      counts[item.canonical_status] = (counts[item.canonical_status] || 0) + 1;
    }
    const order = ["all", ...Object.keys(STATUS_META)];
    const hiddenCount = items.filter((p) => p.hidden).length;
    const hiddenChip = hiddenCount
      ? `<span class="chip ${this.state.showHidden ? "active" : ""}" data-toggle="hidden">👁 已隐藏<span class="n">${hiddenCount}</span></span>`
      : "";
    chips.innerHTML = order
      .filter((key) => key === "all" || counts[key])
      .map((key) => {
        const meta = STATUS_META[key] || { label: "全部", icon: "◎" };
        const n = key === "all" ? items.length : counts[key];
        const active = this.state.group === key ? "active" : "";
        return `<span class="chip ${active}" data-group="${key}">
          <span class="s" style="color:${this.state.group === key ? "#fff" : meta.color}">${meta.icon}</span>
          ${meta.label}<span class="n">${n}</span></span>`;
      }).join("") + hiddenChip;
    chips.querySelectorAll(".chip").forEach((chip) =>
      chip.addEventListener("click", () => {
        if (chip.dataset.toggle === "hidden") {
          this.state.showHidden = !this.state.showHidden;
        } else {
          this.state.group = chip.dataset.group;
        }
        this._render();
      }));

    if (this.config.summary_only) {
      apps.hidden = true;
      login.hidden = true;
      list.hidden = true;
      return;
    }
    list.hidden = false;

    const appList = this._apps;
    if (appList.length > 1) {
      apps.hidden = false;
      apps.innerHTML = ["all", ...appList].map((app) =>
        `<span class="app-tab ${this.state.app === app ? "active" : ""}" data-app="${esc(app)}">${app === "all" ? "全部" : esc(APP_NAMES[app] || app)}</span>`
      ).join("");
      apps.querySelectorAll(".app-tab").forEach((tab) =>
        tab.addEventListener("click", () => { this.state.app = tab.dataset.app; this._render(); }));
    } else {
      apps.hidden = true;
    }

    const expiredApps = new Set();
    for (const account of this._accounts) {
      for (const [app, value] of Object.entries(account.login_state || {})) {
        if (value === "expired") expiredApps.add(app);
      }
    }
    if (expiredApps.size) {
      login.hidden = false;
      login.textContent = `${[...expiredApps].map((a) => APP_NAMES[a] || a).join("、")} 登录已失效，请到 Redroid 面板重新扫码`;
    } else {
      login.hidden = true;
    }

    let visible = items.filter((p) => this.state.showHidden || !p.hidden);
    if (this.state.group !== "all") visible = visible.filter((p) => p.canonical_status === this.state.group);
    if (this.state.app !== "all") {
      visible = visible.filter((p) =>
        (p.sources || []).includes(this.state.app) || p.source === this.state.app);
    }
    visible.sort((a, b) => {
      if (!!b.followed - !!a.followed) return !!b.followed - !!a.followed;
      return (b.latest_time || "").localeCompare(a.latest_time || "");
    });

    if (!visible.length) {
      const label = this.state.group === "all" ? "" : (STATUS_META[this.state.group] || {}).label;
      list.innerHTML = `<div class="empty">暂无${esc(label)}包裹</div>`;
      return;
    }

    list.innerHTML = visible.map((item) => {
      const meta = STATUS_META[item.canonical_status] || STATUS_META.unknown;
      const expanded = this.state.expanded === item.parcel_id;
      const code = item.pickup_code
        ? `<span class="code" data-code="${esc(item.pickup_code)}" title="点按复制">📋 ${esc(item.pickup_code)}</span>` : "";
      const tracking = item.tracking_number || "";
      const hide = this.config.hide_fields || [];
      const eta = !hide.includes("eta") && item.eta
        ? `<span class="eta" title="预计送达">⏱ ${esc(item.eta)}</span>` : "";
      const courier = !hide.includes("courier") && (item.courier_name || item.courier_phone)
        ? `<div class="courier">🛵 ${esc(item.courier_name || "")}${item.courier_phone
            ? ` <a href="tel:${esc(item.courier_phone)}">${esc(item.courier_phone)}</a>` : ""}</div>` : "";
      const received = !hide.includes("received") && item.received_at
        ? `<div class="received">📅 签收 ${esc(item.received_at)}</div>` : "";
      const detail = expanded ? `
        <div class="detail">
          ${courier}${received}
          ${tracking ? `<div><span class="copy-track" data-copy="${esc(tracking)}" title="复制单号">${esc(tracking)} ⧉</span>
            <a class="track" href="https://t.17track.net/zh-cn/#nums=${encodeURIComponent(tracking)}" target="_blank" rel="noopener">17TRACK ↗</a></div>` : ""}
          ${(item.timeline || []).length
            ? `<ul class="timeline">${(item.timeline || []).slice(0, 12).map((e) =>
              `<li><span class="t">${esc(e.time || "")}</span>${esc(e.text || "")}${e.location ? ` · ${esc(e.location)}` : ""}</li>`).join("")}</ul>`
            : `<div class="t">${esc(item.latest_event || "")} ${esc(item.latest_time || "")}</div>`}
        </div>` : "";
      const itemApps = (item.sources && item.sources.length)
        ? item.sources : String(item._app || "").split(",").filter(Boolean);
      const appNames = itemApps.map((a) => APP_NAMES[a] || a).join("/");
      return `<div class="row ${item.followed ? "followed" : ""} ${item.hidden ? "hidden-row" : ""}" data-id="${esc(item.parcel_id)}">
        <div class="row-main">
          <span class="status-icon" style="color:${meta.color}">${meta.icon}</span>
          <span class="row-title">${esc(item.title || meta.label)}</span>
          ${appNames && appList.length > 1 ? `<span class="app-badge">${esc(appNames)}</span>` : ""}
          ${item.carrier ? `<span class="carrier">${esc(item.carrier)}</span>` : ""}
          ${code}
          ${eta}
          <span class="time">${esc(item.latest_time || "")}</span>
          <span class="actions">
            <button class="act follow ${item.followed ? "on" : ""}" data-act="follow" title="关注">★</button>
            <button class="act hide ${item.hidden ? "on" : ""}" data-act="hide" title="隐藏/取消隐藏">👁</button>
            <button class="act alias ${item.alias ? "on" : ""}" data-act="alias" title="别名">✎</button>
            <button class="act done ${item.collected ? "on" : ""}" data-act="done" title="已取">✓</button>
          </span>
        </div>
        ${item.note ? `<div class="note">📝 ${esc(item.note)}</div>` : ""}
        ${detail}
      </div>`;
    }).join("");

    list.querySelectorAll(".row").forEach((row) =>
      row.addEventListener("click", (event) => {
        const act = event.target.closest(".act");
        if (act) {
          const id = row.dataset.id;
          if (act.dataset.act === "follow") this._send(WS_FOLLOW, id, { follow: !act.classList.contains("on") });
          if (act.dataset.act === "hide") this._send(WS_HIDE, id, { hidden: !act.classList.contains("on") });
          if (act.dataset.act === "alias") {
            const label = prompt("别名（留空清除）", (this._items.find((p) => p.parcel_id === id) || {}).title || "");
            if (label !== null) this._send(WS_ORGANIZER, id, { action: "alias", label });
          }
          if (act.dataset.act === "done") this._send(WS_ORGANIZER, id, { action: act.classList.contains("on") ? "undo" : "done" });
          event.stopPropagation();
          return;
        }
        const codeEl = event.target.closest(".code");
        if (codeEl) {
          navigator.clipboard && navigator.clipboard.writeText(codeEl.dataset.code);
          codeEl.classList.add("copied");
          setTimeout(() => codeEl.classList.remove("copied"), 1200);
          event.stopPropagation();
          return;
        }
        const copyEl = event.target.closest(".copy-track");
        if (copyEl) {
          navigator.clipboard && navigator.clipboard.writeText(copyEl.dataset.copy);
          event.stopPropagation();
          return;
        }
        if (event.target.closest("a")) { event.stopPropagation(); return; }
        const id = row.dataset.id;
        if (this.state.expanded === id) {
          this.state.expanded = null;
        } else {
          this.state.expanded = id;
          const note = prompt("备注（留空清除）", (this._items.find((p) => p.parcel_id === id) || {}).note || "");
          if (note !== null) this._send(WS_NOTE, id, { note });
        }
        this._render();
      }));
  }

  getCardSize() {
    if (this.config.summary_only) return 2;
    return Math.min(10, 2 + this._items.filter((p) => !p.hidden).length * 0.5);
  }
}

customElements.define(CARD_TAG, GuotraceAndroidCard);
window.customCards = window.customCards || [];
window.customCards.push({
  type: CARD_TAG,
  name: "裹迹 Android",
  description: "redroid App 聚合的快递卡片，支持主题预设、仅数量、备注/关注/隐藏与 17TRACK",
});

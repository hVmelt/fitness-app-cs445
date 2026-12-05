/* Fitness App front end: a small single-page app that talks to the Flask REST API. */
"use strict";

const LB_PER_KG = 2.20462;
const CM_PER_IN = 2.54;
const view = document.getElementById("view");
const state = { user: null, profile: undefined };

/* ---------- helpers ---------- */
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (sel, root = view) => root.querySelector(sel);
const $$ = (sel, root = view) => [...root.querySelectorAll(sel)];
const fmt = (n) => Math.round(n).toLocaleString();
const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const todayISO = () => iso(new Date());
const addDays = (isoDay, n) => { const d = new Date(isoDay + "T12:00:00"); d.setDate(d.getDate() + n); return iso(d); };
const niceDate = (isoDay) => new Date(isoDay + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
const us = () => (state.user?.units || "us") === "us";

function kgToDisplay(kg) { return us() ? Math.round(kg * LB_PER_KG * 10) / 10 : Math.round(kg * 10) / 10; }
function displayToKg(v) { return us() ? Number(v) / LB_PER_KG : Number(v); }
const wUnit = () => (us() ? "lb" : "kg");

function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => t.classList.remove("show"), 2600);
}

function storeGet(k) { try { return localStorage.getItem(k); } catch { return null; } }
function storeSet(k, v) { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } }

async function api(method, path, body) {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
    credentials: "same-origin",
  });
  let data = null;
  if (res.status !== 204) { try { data = await res.json(); } catch { data = null; } }
  if (!res.ok) {
    const err = new Error(data?.error || `Request failed (${res.status})`);
    err.status = res.status;
    err.errors = data?.errors || [];
    if (res.status === 401 && !path.startsWith("/api/sessions") && !path.startsWith("/api/users")) {
      state.user = null;
      go("/login");
    }
    throw err;
  }
  return data;
}

/* Show server field errors next to the matching inputs: <div class="field-error" data-err="weight_kg"> */
function showErrors(form, err, fieldMap = {}) {
  $$(".field-error", form).forEach((e) => (e.textContent = ""));
  $$("[aria-invalid]", form).forEach((e) => e.removeAttribute("aria-invalid"));
  let placed = false;
  for (const e of err.errors || []) {
    const name = fieldMap[e.field] || e.field;
    const slot = form.querySelector(`[data-err="${name}"]`);
    if (slot) {
      slot.textContent = e.message;
      placed = true;
      const input = form.querySelector(`[name="${name}"]`);
      if (input) input.setAttribute("aria-invalid", "true");
    }
  }
  const general = form.querySelector('[data-err="_"]');
  if (general) general.textContent = placed && err.status === 422 ? "" : err.message;
}

function clearErrors(form) { showErrors(form, { errors: [], message: "" }); }

async function submitting(form, fn) {
  const btn = form.querySelector('button[type="submit"]');
  if (btn) btn.disabled = true;
  try { await fn(); } finally { if (btn) btn.disabled = false; }
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const btn = document.getElementById("theme-toggle");
  btn.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
  btn.querySelector("#theme-icon").innerHTML = theme === "dark"
    ? '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'
    : '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>';
  storeSet("theme", theme);
}

async function toggleTheme() {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(next);
  if (state.user) {
    try { state.user = await api("PUT", "/api/settings", { theme: next }); } catch { /* keep local choice */ }
  }
  return next;
}

async function setUnits(units) {
  state.user = await api("PUT", "/api/settings", { units });
}

function unitsToggle() {
  return `<div class="segmented" role="group" aria-label="Units">
    <button type="button" data-units="us" aria-pressed="${us()}">U.S. (lb)</button>
    <button type="button" data-units="metric" aria-pressed="${!us()}">Metric (kg)</button>
  </div>`;
}

function bindUnitsToggle(rerender) {
  $$("[data-units]").forEach((b) => b.addEventListener("click", async () => {
    if ((b.dataset.units === "us") === us()) return;
    await setUnits(b.dataset.units);
    rerender();
  }));
}

async function loadProfile(force = false) {
  if (state.profile !== undefined && !force) return state.profile;
  try { state.profile = await api("GET", "/api/profile"); } catch (e) { if (e.status === 404) state.profile = null; else throw e; }
  return state.profile;
}

/* ---------- router ---------- */
function parseHash() {
  const raw = location.hash.replace(/^#/, "") || "/";
  const [path, qs] = raw.split("?");
  return { path, query: new URLSearchParams(qs || "") };
}
function go(path) { if (location.hash !== "#" + path) location.hash = path; else route(); }

const PUBLIC = new Set(["/login", "/signup", "/forgot", "/reset"]);
const ROUTES = {
  "/login": renderLogin, "/signup": renderSignup, "/forgot": renderForgot, "/reset": renderReset,
  "/": renderToday, "/log": renderLogFood, "/food/new": renderCreateFood, "/quick": renderQuick,
  "/exercise": renderExercise, "/recipes": renderRecipes, "/recipes/new": renderNewRecipe,
  "/history": renderHistory, "/goal": renderGoal, "/profile": renderProfile, "/how": renderHow,
};
const TAB_FOR = { "/": "today", "/log": "log", "/food/new": "log", "/quick": "log", "/exercise": "log",
  "/recipes": "recipes", "/recipes/new": "recipes", "/history": "history", "/goal": "goal", "/profile": "goal", "/how": "goal" };

async function route() {
  const { path, query } = parseHash();
  const render = ROUTES[path] || renderToday;
  if (!PUBLIC.has(path) && !state.user) {
    try { state.user = await api("GET", "/api/me"); applyTheme(state.user.theme); } catch { return go("/login"); }
  }
  const signedIn = !PUBLIC.has(path) && !!state.user;
  document.getElementById("topbar").hidden = !signedIn;
  document.getElementById("tabbar").hidden = !signedIn;
  $$("[data-tab]", document).forEach((a) => a.classList.toggle("active", a.dataset.tab === TAB_FOR[path]));
  view.innerHTML = "";
  try { await render(query); } catch (e) {
    if (e.status !== 401) view.innerHTML = `<div class="notice danger">${esc(e.message)}</div>`;
  }
  view.focus({ preventScroll: true });
  window.scrollTo(0, 0);
}

/* ---------- auth screens ---------- */
function authShell(title, sub, form) {
  view.innerHTML = `<section class="auth">
    <h1>${title}</h1><p class="muted">${sub}</p>
    <div class="card">${form}</div>
  </section>`;
}

function renderLogin() {
  authShell("Welcome back", "Log in to see today's calories.", `
    <form id="f" class="stack" novalidate>
      <div><label for="email">Email</label><input id="email" name="email" type="email" autocomplete="email" required></div>
      <div><label for="password">Password</label><input id="password" name="password" type="password" autocomplete="current-password" required></div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Log in</button>
      <div class="between small"><a href="#/forgot">Forgot password?</a><a href="#/signup">Create an account</a></div>
    </form>`);
  const f = $("#f");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        state.user = await api("POST", "/api/sessions", { email: f.email.value, password: f.password.value });
        applyTheme(state.user.theme);
        state.profile = undefined;
        go((await loadProfile()) ? "/" : "/profile");
      } catch (e) { showErrors(f, e); }
    });
  });
}

function renderSignup() {
  authShell("Create your account", "Set a safe calorie goal and track food and exercise.", `
    <form id="f" class="stack" novalidate>
      <div><label for="email">Email</label><input id="email" name="email" type="email" autocomplete="email" required>
        <div class="field-error" data-err="email"></div></div>
      <div><label for="password">Password</label><input id="password" name="password" type="password" autocomplete="new-password" minlength="8" required>
        <div class="small muted">At least 8 characters.</div><div class="field-error" data-err="password"></div></div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Create account</button>
      <p class="small">Already have an account? <a href="#/login">Log in</a></p>
    </form>`);
  const f = $("#f");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        state.user = await api("POST", "/api/users", { email: f.email.value, password: f.password.value });
        state.profile = null;
        toast("Account created");
        go("/profile");
      } catch (e) { showErrors(f, e); }
    });
  });
}

function renderForgot() {
  authShell("Reset your password", "We'll email you a link to set a new password.", `
    <form id="f" class="stack" novalidate>
      <div><label for="email">Email</label><input id="email" name="email" type="email" autocomplete="email" required></div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Send reset link</button>
      <p class="small"><a href="#/login">Back to log in</a></p>
    </form>`);
  const f = $("#f");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        const r = await api("POST", "/api/password-reset", { email: f.email.value });
        f.innerHTML = `<div class="notice info">${esc(r.message)}.</div><p class="small" style="margin-top:12px"><a href="#/login">Back to log in</a></p>`;
      } catch (e) { showErrors(f, e); }
    });
  });
}

function renderReset(query) {
  const token = query.get("token") || "";
  authShell("Choose a new password", "Your reset link works once and expires after 1 hour.", `
    <form id="f" class="stack" novalidate>
      <div><label for="password">New password</label><input id="password" name="password" type="password" autocomplete="new-password" minlength="8" required>
        <div class="small muted">At least 8 characters.</div><div class="field-error" data-err="password"></div></div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Update password</button>
      <p class="small"><a href="#/forgot">Request a new link</a></p>
    </form>`);
  const f = $("#f");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        await api("POST", "/api/password-reset/confirm", { token, password: f.password.value });
        toast("Password updated. Please log in");
        go("/login");
      } catch (e) { showErrors(f, e); }
    });
  });
}

/* ---------- entries list (Today + History) ---------- */
function entryLine(e) {
  const amount = e.kind === "quick" ? `${e.protein} g P · ${e.carbs} g C · ${e.fat} g F`
    : `${e.amount} ${e.unit}${e.amount === 1 || e.unit === "min" ? "" : "s"}`;
  const kcal = e.kind === "exercise" ? `<span class="entry-kcal burn">−${fmt(e.kcal)} kcal</span>` : `<span class="entry-kcal">${fmt(e.kcal)} kcal</span>`;
  return `<li data-id="${e.id}">
    <div class="entry-main"><div><div class="entry-name">${esc(e.label)}</div><div class="small muted">${esc(amount)}</div></div>${kcal}</div>
    ${e.editable ? `<div class="entry-actions"><button class="btn-secondary" data-act="edit" type="button">Edit</button>
      <button class="btn-danger" data-act="delete" type="button">Delete</button></div>` : ""}
  </li>`;
}

function renderEntries(container, entries, onChange) {
  if (!entries.length) {
    container.innerHTML = `<div class="empty">Nothing logged for this day yet.</div>`;
    return;
  }
  container.innerHTML = `<ul class="list">${entries.map(entryLine).join("")}</ul>`;
  const byId = Object.fromEntries(entries.map((e) => [e.id, e]));
  $$("li[data-id]", container).forEach((li) => {
    const e = byId[li.dataset.id];
    li.addEventListener("click", async (ev) => {
      const act = ev.target.dataset.act;
      if (act === "delete") {
        if (!confirm(`Delete "${e.label}"?`)) return;
        await api("DELETE", `/api/entries/${e.id}`);
        toast("Entry deleted");
        onChange();
      } else if (act === "edit") {
        const box = li.querySelector(".entry-actions");
        const fields = e.kind === "quick"
          ? ["protein", "carbs", "fat"].map((m) => `<input name="${m}" type="number" min="0" max="500" step="0.1" value="${e[m]}" aria-label="${m} grams">`).join("")
          : `<input name="amount" type="number" min="${e.kind === "exercise" ? 1 : 0.25}" max="${e.kind === "exercise" ? 600 : 20}" step="${e.kind === "exercise" ? 1 : 0.25}" value="${e.amount}" aria-label="New amount in ${e.unit}s">
             <span class="small muted">${e.unit}s</span>`;
        box.innerHTML = `<form class="entry-actions" style="margin:0">${fields}
          <button class="btn-secondary" type="submit">Save</button><button class="text-btn" type="button" data-act="cancel">Cancel</button>
          <div class="field-error" data-err="_" style="flex-basis:100%"></div></form>`;
        const f = box.querySelector("form");
        f.querySelector("input").focus();
        f.addEventListener("submit", async (sev) => {
          sev.preventDefault();
          const body = e.kind === "quick"
            ? { protein: f.protein.value, carbs: f.carbs.value, fat: f.fat.value }
            : { amount: f.amount.value };
          try { await api("PUT", `/api/entries/${e.id}`, body); toast("Entry updated"); onChange(); }
          catch (err) { showErrors(f, { ...err, errors: [] }); }
        });
      } else if (act === "cancel") {
        onChange();
      }
    });
  });
}

function summaryCard(s) {
  if (s.goal_kcal == null) {
    return `<div class="card"><h2>Set your goal</h2>
      <p class="muted">Add a target weight and date to get a daily calorie goal.</p>
      <a class="btn btn-primary" href="#/goal">Set a goal</a>
      <div class="stats"><div class="stat"><b>${fmt(s.eaten_kcal)}</b><span>Eaten</span></div>
      <div class="stat"><b>${fmt(s.burned_kcal)}</b><span>Burned</span></div><div class="stat"><b>—</b><span>Goal</span></div></div></div>`;
  }
  const over = s.over_by_kcal > 0;
  const pct = Math.min(100, (s.eaten_kcal / s.goal_kcal) * 100);
  return `<div class="card hero">
    <div class="small muted">${over ? "Over your goal by" : "Calories remaining"}</div>
    <div class="big ${over ? "over" : ""}">${fmt(over ? s.over_by_kcal : s.remaining_kcal)}</div>
    <div class="small muted">kcal</div>
    <div class="bar ${over ? "over" : ""}" role="progressbar" aria-label="Calories eaten" aria-valuemin="0" aria-valuemax="${s.goal_kcal}" aria-valuenow="${s.eaten_kcal}"><div style="width:${pct}%"></div></div>
    <div class="stats">
      <div class="stat"><b>${fmt(s.goal_kcal)}</b><span>Goal</span></div>
      <div class="stat"><b>${fmt(s.eaten_kcal)}</b><span>Eaten</span></div>
      <div class="stat"><b>${fmt(s.burned_kcal)}</b><span>Burned</span></div>
    </div>
    <div class="macro-row"><span class="chip">Protein ${s.macros.protein} g</span><span class="chip">Carbs ${s.macros.carbs} g</span><span class="chip">Fat ${s.macros.fat} g</span></div>
    <p class="small muted" style="margin:12px 0 0">Exercise is shown but not added back: your goal already counts your workouts.</p>
  </div>`;
}

/* ---------- Today ---------- */
async function renderToday() {
  const profile = await loadProfile();
  if (!profile) return go("/profile");
  const s = await api("GET", `/api/summary?date=${todayISO()}`);
  view.innerHTML = `
    <div class="between" style="margin-bottom:12px"><div><h1>Today</h1><div class="muted small">${niceDate(s.date)}</div></div></div>
    ${summaryCard(s)}
    <div class="quick-actions">
      <a class="btn btn-secondary" href="#/log">+ Food</a>
      <a class="btn btn-secondary" href="#/quick">+ Macros</a>
      <a class="btn btn-secondary" href="#/exercise">+ Exercise</a>
    </div>
    <div class="card"><h2>Today's log</h2><div id="entries"></div></div>
    <p class="small muted" style="text-align:center"><a href="#/profile">Profile</a> · <a href="#/how">How it works</a></p>`;
  renderEntries($("#entries"), s.entries, renderToday);
}

/* ---------- log food ---------- */
function dayPicker() {
  const opts = [];
  for (let i = 0; i <= 7; i++) {
    const d = addDays(todayISO(), -i);
    opts.push(`<option value="${d}">${i === 0 ? "Today" : i === 1 ? "Yesterday" : niceDate(d)}</option>`);
  }
  return `<label for="day">Day</label><select id="day" name="date">${opts.join("")}</select>`;
}

async function renderLogFood(query) {
  view.innerHTML = `
    <h1>Log food</h1><p class="muted">Search the food table, pick a food, and set servings.</p>
    <div class="card">
      <label for="q">Search foods</label>
      <input id="q" type="search" placeholder="Type at least 2 letters, e.g. chicken" autocomplete="off" value="${esc(query.get("q") || "")}">
      <div id="results" aria-live="polite"></div>
      <p class="small muted" style="margin:12px 0 0">Can't find it? <a href="#/food/new">Create a food</a> or <a href="#/quick">quick-log macros</a>.</p>
    </div>
    <form id="f" class="card stack" hidden novalidate>
      <h2 id="picked"></h2>
      <div class="row">
        <div><label for="servings">Servings</label><input id="servings" name="servings" type="number" min="0.25" max="20" step="0.25" value="1" inputmode="decimal">
          <div class="field-error" data-err="servings"></div></div>
        <div>${dayPicker()}</div>
      </div>
      <div class="notice info" id="preview"></div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Add to log</button>
    </form>`;
  const q = $("#q"), results = $("#results"), f = $("#f");
  let picked = null, timer;
  const preview = () => {
    if (!picked) return;
    const n = Number(f.servings.value) || 0;
    $("#preview").textContent = `${fmt(picked.kcal * n)} kcal · ${(picked.protein * n).toFixed(1)} g protein · ${(picked.carbs * n).toFixed(1)} g carbs · ${(picked.fat * n).toFixed(1)} g fat`;
  };
  async function search() {
    const text = q.value.trim();
    if (text.length < 2) { results.innerHTML = ""; return; }
    const foods = await api("GET", `/api/foods?q=${encodeURIComponent(text)}`);
    results.innerHTML = foods.length
      ? foods.map((x) => `<button type="button" class="result" data-id="${x.id}" aria-pressed="false">
          <span><b>${esc(x.name)}</b>${x.custom ? ' <span class="chip">yours</span>' : ""}<small>${esc(x.serving)}</small></span><span>${fmt(x.kcal)} kcal</span></button>`).join("")
      : `<div class="empty">No foods found. <a href="#/food/new">Create it</a> or <a href="#/quick">quick-log macros</a>.</div>`;
    $$(".result", results).forEach((b) => b.addEventListener("click", () => {
      picked = foods.find((x) => String(x.id) === b.dataset.id);
      $$(".result", results).forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
      f.hidden = false;
      $("#picked").textContent = `${picked.name} · ${picked.serving}`;
      preview();
      f.servings.focus();
    }));
  }
  q.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 200); });
  f.servings.addEventListener("input", preview);
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        await api("POST", "/api/entries", { kind: "food", food_id: picked.id, servings: f.servings.value, date: f.date.value });
        toast(`${picked.name} added`);
        go("/");
      } catch (e) { showErrors(f, e); }
    });
  });
  if (q.value) search();
  q.focus();
}

function renderCreateFood() {
  view.innerHTML = `
    <h1>Create a food</h1><p class="muted">Add a food that isn't in the table. Only you can see it.</p>
    <form id="f" class="card stack" novalidate>
      <div><label for="name">Name</label><input id="name" name="name" maxlength="80" placeholder="e.g. Café pumpkin muffin"><div class="field-error" data-err="name"></div></div>
      <div><label for="serving">One serving is</label><input id="serving" name="serving" maxlength="60" placeholder="e.g. 1 muffin"><div class="field-error" data-err="serving"></div></div>
      <div><label for="kcal">Calories per serving</label><input id="kcal" name="kcal" type="number" min="0" max="10000" inputmode="decimal">
        <div class="small muted">Up to 10,000 kcal.</div><div class="field-error" data-err="kcal"></div></div>
      <div class="row">
        <div><label for="protein">Protein (g)</label><input id="protein" name="protein" type="number" min="0" step="0.1" inputmode="decimal"><div class="field-error" data-err="protein"></div></div>
        <div><label for="carbs">Carbs (g)</label><input id="carbs" name="carbs" type="number" min="0" step="0.1" inputmode="decimal"><div class="field-error" data-err="carbs"></div></div>
        <div><label for="fat">Fat (g)</label><input id="fat" name="fat" type="number" min="0" step="0.1" inputmode="decimal"><div class="field-error" data-err="fat"></div></div>
      </div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Save food</button>
    </form>`;
  const f = $("#f");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        const food = await api("POST", "/api/foods", { name: f.name.value, serving: f.serving.value, kcal: f.kcal.value,
          protein: f.protein.value, carbs: f.carbs.value, fat: f.fat.value });
        toast("Food saved. Now log it");
        go(`/log?q=${encodeURIComponent(food.name)}`);
      } catch (e) { showErrors(f, e); }
    });
  });
  f.name.focus();
}

function renderQuick() {
  view.innerHTML = `
    <h1>Quick-log macros</h1><p class="muted">For food that isn't in the table: enter the grams from the label or your best guess.</p>
    <form id="f" class="card stack" novalidate>
      <div><label for="label">What was it? (optional)</label><input id="label" name="label" maxlength="80" placeholder="e.g. Seasonal latte sample"></div>
      <div class="row">
        <div><label for="protein">Protein (g)</label><input id="protein" name="protein" type="number" min="0" max="500" step="0.1" value="0" inputmode="decimal"><div class="field-error" data-err="protein"></div></div>
        <div><label for="carbs">Carbs (g)</label><input id="carbs" name="carbs" type="number" min="0" max="500" step="0.1" value="0" inputmode="decimal"><div class="field-error" data-err="carbs"></div></div>
        <div><label for="fat">Fat (g)</label><input id="fat" name="fat" type="number" min="0" max="500" step="0.1" value="0" inputmode="decimal"><div class="field-error" data-err="fat"></div></div>
      </div>
      <div>${dayPicker()}</div>
      <div class="notice info" id="preview">0 kcal</div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Add to log</button>
    </form>`;
  const f = $("#f");
  const preview = () => {
    const k = 4 * (+f.protein.value || 0) + 4 * (+f.carbs.value || 0) + 9 * (+f.fat.value || 0);
    $("#preview").textContent = `${fmt(k)} kcal (4 per g protein, 4 per g carbs, 9 per g fat)`;
  };
  ["protein", "carbs", "fat"].forEach((n) => f[n].addEventListener("input", preview));
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        await api("POST", "/api/entries", { kind: "quick", label: f.label.value, protein: f.protein.value,
          carbs: f.carbs.value, fat: f.fat.value, date: f.date.value });
        toast("Macros added");
        go("/");
      } catch (e) { showErrors(f, e); }
    });
  });
}

/* ---------- exercise ---------- */
async function renderExercise() {
  const profile = await loadProfile();
  if (!profile) return go("/profile");
  view.innerHTML = `
    <h1>Log exercise</h1><p class="muted">Calories burned use your current weight (${kgToDisplay(profile.weight_kg)} ${wUnit()}).</p>
    <div class="card">
      <label for="q">Search exercises</label>
      <input id="q" type="search" placeholder="e.g. running" autocomplete="off">
      <div id="results"></div>
    </div>
    <form id="f" class="card stack" hidden novalidate>
      <h2 id="picked"></h2>
      <div class="row">
        <div><label for="minutes">Minutes</label><input id="minutes" name="minutes" type="number" min="1" max="600" step="1" value="30" inputmode="numeric">
          <div class="field-error" data-err="minutes"></div></div>
        <div>${dayPicker()}</div>
      </div>
      <div class="notice info" id="preview"></div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Add to log</button>
    </form>`;
  const q = $("#q"), results = $("#results"), f = $("#f");
  let picked = null, timer;
  const preview = () => {
    if (!picked) return;
    const burn = picked.met * profile.weight_kg * (Number(f.minutes.value) || 0) / 60;
    $("#preview").textContent = `About ${fmt(burn)} kcal burned (MET ${picked.met}). This is shown on your day but not added back to your goal.`;
  };
  async function load() {
    const text = q.value.trim();
    const list = await api("GET", `/api/exercises${text.length >= 2 ? `?q=${encodeURIComponent(text)}` : ""}`);
    results.innerHTML = list.length
      ? list.map((x) => `<button type="button" class="result" data-id="${x.id}" aria-pressed="false"><span><b>${esc(x.name)}</b></span><span class="small muted">MET ${x.met}</span></button>`).join("")
      : `<div class="empty">No exercises found. Try a similar activity, like "running" instead of "treadmill".</div>`;
    $$(".result", results).forEach((b) => b.addEventListener("click", () => {
      picked = list.find((x) => String(x.id) === b.dataset.id);
      $$(".result", results).forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
      f.hidden = false;
      $("#picked").textContent = picked.name;
      preview();
      f.minutes.focus();
    }));
  }
  q.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 200); });
  f.minutes.addEventListener("input", preview);
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        await api("POST", "/api/entries", { kind: "exercise", exercise_id: picked.id, minutes: f.minutes.value, date: f.date.value });
        toast(`${picked.name} added`);
        go("/");
      } catch (e) { showErrors(f, e); }
    });
  });
  load();
}

/* ---------- recipes ---------- */
async function renderRecipes() {
  const recipes = await api("GET", "/api/recipes");
  view.innerHTML = `
    <div class="between" style="margin-bottom:12px"><h1>Recipes</h1><a class="btn btn-secondary" href="#/recipes/new">+ New recipe</a></div>
    <div id="list">${recipes.length ? "" : `<div class="card empty">No recipes yet. Save a meal you make often, then log a portion in one step.</div>`}</div>`;
  $("#list").insertAdjacentHTML("beforeend", recipes.map((r) => `
    <form class="card stack" data-id="${r.id}" novalidate>
      <div class="between"><h2 style="margin:0">${esc(r.name)}</h2><span class="entry-kcal">${fmt(r.per_portion.kcal)} kcal / portion</span></div>
      <div class="small muted">Makes ${r.portions} portion${r.portions === 1 ? "" : "s"} · ${r.items.map((i) => esc(i.name)).join(", ")}</div>
      <div class="row" style="align-items:flex-end">
        <div><label for="p${r.id}">Portions to log</label><input id="p${r.id}" name="portions" type="number" min="0.25" max="20" step="0.25" value="1"></div>
        <button class="btn-primary" type="submit">Log</button>
      </div>
      <div class="field-error" data-err="portions"></div><div class="field-error" data-err="_"></div>
      <button class="btn-danger" type="button" data-act="delete">Delete recipe</button>
    </form>`).join(""));
  $$("form[data-id]").forEach((f) => {
    const r = recipes.find((x) => String(x.id) === f.dataset.id);
    f.addEventListener("submit", (ev) => {
      ev.preventDefault();
      submitting(f, async () => {
        try {
          await api("POST", `/api/recipes/${r.id}/log`, { portions: f.portions.value });
          toast(`${r.name} added to today`);
          go("/");
        } catch (e) { showErrors(f, e); }
      });
    });
    f.querySelector('[data-act="delete"]').addEventListener("click", async () => {
      if (!confirm(`Delete the recipe "${r.name}"? Portions you already logged stay in your history.`)) return;
      await api("DELETE", `/api/recipes/${r.id}`);
      toast("Recipe deleted");
      renderRecipes();
    });
  });
}

function renderNewRecipe() {
  view.innerHTML = `
    <h1>New recipe</h1><p class="muted">Add at least 2 ingredients from the food table.</p>
    <form id="f" class="card stack" novalidate>
      <div><label for="name">Recipe name</label><input id="name" name="name" maxlength="80" placeholder="e.g. Turkey chili"><div class="field-error" data-err="name"></div></div>
      <div><label for="portions">Makes how many portions?</label><input id="portions" name="portions" type="number" min="1" max="50" step="1" value="4"><div class="field-error" data-err="portions"></div></div>
      <div><label for="q">Add an ingredient</label><input id="q" type="search" placeholder="Search foods" autocomplete="off"><div id="results"></div></div>
      <div><h2 style="margin:8px 0 0">Ingredients</h2><div id="items"><p class="small muted">None yet.</p></div><div class="field-error" data-err="items"></div><div class="field-error" data-err="servings"></div></div>
      <div class="notice info" id="preview">Add ingredients to see calories per portion.</div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Save recipe</button>
    </form>`;
  const f = $("#f"), q = $("#q"), results = $("#results"), itemsBox = $("#items");
  const items = [];
  let timer;
  const preview = () => {
    const portions = Math.max(1, Number(f.portions.value) || 1);
    const kcal = items.reduce((s, i) => s + i.food.kcal * (Number(i.servings) || 0), 0);
    $("#preview").textContent = items.length ? `${fmt(kcal / portions)} kcal per portion (${fmt(kcal)} kcal total)` : "Add ingredients to see calories per portion.";
  };
  const drawItems = () => {
    itemsBox.innerHTML = items.length ? items.map((i, n) => `<div class="ingredient">
        <div><b>${esc(i.food.name)}</b><div class="small muted">${esc(i.food.serving)}</div></div>
        <input type="number" min="0.25" max="20" step="0.25" value="${i.servings}" data-n="${n}" aria-label="Servings of ${esc(i.food.name)}">
        <button type="button" class="icon-btn" data-remove="${n}" aria-label="Remove ${esc(i.food.name)}">×</button></div>`).join("")
      : `<p class="small muted">None yet.</p>`;
    $$("[data-n]", itemsBox).forEach((inp) => inp.addEventListener("input", () => { items[inp.dataset.n].servings = inp.value; preview(); }));
    $$("[data-remove]", itemsBox).forEach((b) => b.addEventListener("click", () => { items.splice(+b.dataset.remove, 1); drawItems(); }));
    preview();
  };
  q.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const text = q.value.trim();
      if (text.length < 2) { results.innerHTML = ""; return; }
      const foods = await api("GET", `/api/foods?q=${encodeURIComponent(text)}`);
      results.innerHTML = foods.slice(0, 6).map((x) => `<button type="button" class="result" data-id="${x.id}"><span><b>${esc(x.name)}</b><small>${esc(x.serving)}</small></span><span>${fmt(x.kcal)} kcal</span></button>`).join("")
        || `<div class="empty">No foods found.</div>`;
      $$(".result", results).forEach((b) => b.addEventListener("click", () => {
        items.push({ food: foods.find((x) => String(x.id) === b.dataset.id), servings: 1 });
        q.value = ""; results.innerHTML = "";
        drawItems();
        q.focus();
      }));
    }, 200);
  });
  f.portions.addEventListener("input", preview);
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      try {
        await api("POST", "/api/recipes", { name: f.name.value, portions: f.portions.value,
          items: items.map((i) => ({ food_id: i.food.id, servings: i.servings })) });
        toast("Recipe saved");
        go("/recipes");
      } catch (e) { showErrors(f, e); }
    });
  });
}

/* ---------- history ---------- */
async function renderHistory(query) {
  const day = query.get("date") || addDays(todayISO(), -1);
  const min = addDays(todayISO(), -30), max = todayISO();
  view.innerHTML = `
    <h1>History</h1><p class="muted">Look back at any day in the past 30 days.</p>
    <div class="card row" style="align-items:flex-end">
      <button class="btn-secondary" id="prev" type="button" aria-label="Previous day" style="flex:0 0 52px">‹</button>
      <div><label for="d">Day</label><input id="d" type="date" min="${min}" max="${max}" value="${day}"></div>
      <button class="btn-secondary" id="next" type="button" aria-label="Next day" style="flex:0 0 52px">›</button>
    </div>
    <div id="out"></div>`;
  const d = $("#d");
  const show = (v) => go(`/history?date=${v}`);
  d.addEventListener("change", () => d.value && show(d.value));
  $("#prev").disabled = day <= min;
  $("#next").disabled = day >= max;
  $("#prev").addEventListener("click", () => show(addDays(day, -1)));
  $("#next").addEventListener("click", () => show(addDays(day, 1)));
  try {
    const s = await api("GET", `/api/summary?date=${day}`);
    $("#out").innerHTML = `<h2>${niceDate(day)}</h2>${summaryCard(s)}<div class="card"><h2>Entries</h2><div id="entries"></div></div>`;
    renderEntries($("#entries"), s.entries, () => renderHistory(query));
  } catch (e) {
    $("#out").innerHTML = `<div class="notice warn">${esc(e.message)}</div>`;
  }
}

/* ---------- goal + profile ---------- */
function goalCard(gl) {
  if (!gl) return "";
  const rate = gl.weekly_change_lb;
  const pace = rate < 0 ? `Losing about ${Math.abs(us() ? rate : rate / LB_PER_KG).toFixed(1)} ${wUnit()} a week`
    : rate > 0 ? `Gaining about ${(us() ? rate : rate / LB_PER_KG).toFixed(1)} ${wUnit()} a week` : "Maintaining your weight";
  return `<div class="card">
    <h2>Your current goal</h2>
    <dl class="kv">
      <dt>Daily calorie goal</dt><dd>${fmt(gl.daily_goal_kcal)} kcal</dd>
      <dt>Maintenance calories</dt><dd>${fmt(gl.maintenance_kcal)} kcal</dd>
      <dt>Target</dt><dd>${kgToDisplay(gl.target_weight_kg)} ${wUnit()} by ${niceDate(gl.target_date)}</dd>
      <dt>Pace</dt><dd>${pace}</dd>
    </dl>
    ${gl.notices.map((n) => `<div class="notice warn">${esc(n)}</div>`).join("")}
  </div>`;
}

async function renderGoal() {
  const profile = await loadProfile();
  if (!profile) return go("/profile");
  let current = null;
  try { current = await api("GET", "/api/goals/current"); } catch (e) { if (e.status !== 404) throw e; }
  const dark = document.documentElement.dataset.theme === "dark";
  view.innerHTML = `
    <h1>Goal</h1>
    <div class="settings-row">${unitsToggle()}
      <button class="btn-secondary" id="dark" type="button" aria-pressed="${dark}">${dark ? "Light mode" : "Dark mode"}</button></div>
    ${goalCard(current)}
    <form id="f" class="card stack" novalidate>
      <h2>${current ? "Set a new goal" : "Set your goal"}</h2>
      <p class="small muted">You weigh ${kgToDisplay(profile.weight_kg)} ${wUnit()} now. <a href="#/profile">Edit profile</a></p>
      <div><label for="target">Target weight (${wUnit()})</label>
        <input id="target" name="target_weight_kg" type="number" step="0.1" inputmode="decimal" value="${current ? kgToDisplay(current.target_weight_kg) : ""}">
        <div class="small muted">${us() ? "50–700 lb" : "23–318 kg"}</div><div class="field-error" data-err="target_weight_kg"></div></div>
      <div><label for="date">Target date</label>
        <input id="date" name="target_date" type="date" min="${addDays(todayISO(), 7)}" max="${addDays(todayISO(), 728)}" value="${current ? current.target_date : ""}">
        <div class="small muted">1 to 104 weeks from today.</div><div class="field-error" data-err="target_date"></div></div>
      <div><label for="workouts">Workouts per week</label>
        <select id="workouts" name="workouts_per_week">${[0, 1, 2, 3, 4, 5, 6, 7].map((n) => `<option ${current?.workouts_per_week === n ? "selected" : ""}>${n}</option>`).join("")}</select>
        <div class="field-error" data-err="workouts_per_week"></div></div>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Calculate my goal</button>
    </form>
    <div class="notice info">This app gives estimates, not medical advice. Talk to a doctor before starting a diet. <a href="#/how">How it works</a></div>`;
  bindUnitsToggle(renderGoal);
  $("#dark").addEventListener("click", async () => { await toggleTheme(); renderGoal(); });
  const f = $("#f");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    clearErrors(f);
    submitting(f, async () => {
      try {
        const body = { target_weight_kg: f.target_weight_kg.value === "" ? "" : displayToKg(f.target_weight_kg.value),
          target_date: f.target_date.value, workouts_per_week: f.workouts_per_week.value };
        await api("POST", "/api/goals", body);
        toast("Goal saved");
        renderGoal();
      } catch (e) {
        e.errors = (e.errors || []).map((x) => x.field === "target_weight_kg" && us()
          ? { ...x, message: x.message.replace(/\(23–318 kg\)|23–318 kg/, "").trim() } : x);
        showErrors(f, e);
      }
    });
  });
}

async function renderProfile() {
  const p = await loadProfile(true);
  const ft = p ? Math.floor(p.height_cm / CM_PER_IN / 12) : "";
  const inch = p ? Math.round((p.height_cm / CM_PER_IN) % 12) : "";
  view.innerHTML = `
    <h1>Profile</h1>
    <div class="settings-row">${unitsToggle()}</div>
    <p class="muted">${p ? "Update your details. Your next goal uses them." : "Tell us about you so we can work out your calories."}</p>
    <form id="f" class="card stack" novalidate>
      ${us() ? `<div><label>Height</label><div class="row">
          <div><input name="ft" type="number" min="4" max="8" step="1" value="${ft}" aria-label="Feet" placeholder="ft" inputmode="numeric"></div>
          <div><input name="in" type="number" min="0" max="11" step="1" value="${inch}" aria-label="Inches" placeholder="in" inputmode="numeric"></div></div>
          <div class="small muted">48–96 in (4 ft – 8 ft)</div><div class="field-error" data-err="height_cm"></div></div>`
        : `<div><label for="cm">Height (cm)</label><input id="cm" name="cm" type="number" step="0.1" value="${p ? Math.round(p.height_cm * 10) / 10 : ""}" inputmode="decimal">
          <div class="small muted">122–244 cm</div><div class="field-error" data-err="height_cm"></div></div>`}
      <div><label for="w">Weight (${wUnit()})</label><input id="w" name="weight" type="number" step="0.1" value="${p ? kgToDisplay(p.weight_kg) : ""}" inputmode="decimal">
        <div class="small muted">${us() ? "50–700 lb" : "23–318 kg"}</div><div class="field-error" data-err="weight_kg"></div></div>
      <div class="row">
        <div><label for="age">Age</label><input id="age" name="age" type="number" min="18" max="100" step="1" value="${p ? p.age : ""}" inputmode="numeric">
          <div class="field-error" data-err="age"></div></div>
        <div><label for="sex">Sex</label><select id="sex" name="sex">
          <option value="">Choose</option><option value="female" ${p?.sex === "female" ? "selected" : ""}>Female</option>
          <option value="male" ${p?.sex === "male" ? "selected" : ""}>Male</option></select>
          <div class="field-error" data-err="sex"></div></div>
      </div>
      <p class="small muted" style="margin:0">Sex is used by the calorie formula (Mifflin–St Jeor). The app is for adults 18 and over.</p>
      <div class="field-error" data-err="_"></div>
      <button class="btn-primary" type="submit">Save profile</button>
    </form>`;
  bindUnitsToggle(renderProfile);
  const f = $("#f");
  f.addEventListener("submit", (ev) => {
    ev.preventDefault();
    submitting(f, async () => {
      const height = us()
        ? (f.ft.value === "" && f.in.value === "" ? "" : ((+f.ft.value || 0) * 12 + (+f.in.value || 0)) * CM_PER_IN)
        : f.cm.value;
      try {
        state.profile = await api("PUT", "/api/profile", { height_cm: height, weight_kg: f.weight.value === "" ? "" : displayToKg(f.weight.value),
          age: f.age.value, sex: f.sex.value });
        toast("Profile saved");
        let hasGoal = true;
        try { await api("GET", "/api/goals/current"); } catch { hasGoal = false; }
        go(hasGoal ? "/" : "/goal");
      } catch (e) {
        if (us()) e.errors = (e.errors || []).map((x) => ({ ...x, message: x.message.replace(/ \((\d+–\d+ (cm|kg))\)/, "") }));
        showErrors(f, e, { weight_kg: "weight_kg" });
      }
    });
  });
}

function renderHow() {
  view.innerHTML = `
    <h1>How it works</h1>
    <div class="card stack">
      <h2>Your daily calorie goal</h2>
      <p><b>1. Resting calories (BMR).</b> We use the Mifflin–St Jeor equation with your height, weight, age and sex.</p>
      <p><b>2. Maintenance calories.</b> BMR × an activity factor from your workouts per week: 0 → 1.2, 1–2 → 1.375, 3–5 → 1.55, 6–7 → 1.725.</p>
      <p><b>3. Daily goal.</b> About 3,500 kcal equals 1 lb of body weight, so we spread the change you want over the days until your target date.</p>
      <p><b>4. Safety limits.</b> We never plan for more than 2 lb (about 0.9 kg) of loss a week; if your date is too soon, we use 2 lb a week and show the earliest safe date. Your goal is never set below 1,200 kcal a day.</p>
      <h2>Exercise</h2>
      <p>Calories burned = MET value × your weight in kg × hours. They're shown on your day but not added back, because your goal already counts your workouts.</p>
    </div>
    <div class="notice warn">This app gives estimates, not medical advice. Talk to a doctor before starting a diet.</div>`;
}

/* ---------- boot ---------- */
document.getElementById("theme-toggle").addEventListener("click", toggleTheme);
document.getElementById("logout").addEventListener("click", async () => {
  await api("DELETE", "/api/sessions");
  state.user = null; state.profile = undefined;
  go("/login");
});
applyTheme(storeGet("theme") === "dark" ? "dark" : "light");
window.addEventListener("hashchange", route);
route();

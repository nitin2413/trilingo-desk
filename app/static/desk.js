const $ = (s) => document.querySelector(s),
  app = $("#app");
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const icon = (n) =>
  `<svg aria-hidden="true"><use href="/static/icons.svg#${n}"/></svg>`;
const brand = `<a class="brand" href="#home"><b>${icon("messages-square")}</b>TriLingo <span>Desk</span></a>`;
let buffers = {},
  state,
  ticket,
  queue = "",
  page = 0,
  filters = {},
  timer;
function notify(text) {
  clearTimeout(timer);
  $("#notice").textContent = text;
  $("#notice").hidden = false;
  timer = setTimeout(() => ($("#notice").hidden = true), 6000);
}
async function api(path, data) {
  const r = await fetch(
    "/api/" + path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Desk": "1" },
          body: JSON.stringify(data),
        },
  );
  const result = await r.json().catch(() => null);
  if (!r.ok) {
    if (r.status === 401 && path !== "login") location.hash = "login";
    const d = result?.detail;
    throw Error(
      Array.isArray(d)
        ? d.map((e) => e.loc.slice(1).join(" ") + " " + e.msg).join(", ")
        : d || "Could not complete this request. Please try again.",
    );
  }
  return result;
}
const btn = (label, i, action = "", cls = "") =>
  `<button class="${cls}" ${action ? `type="button" data-action="${action}"` : ""}>${i ? icon(i) : ""}${label}</button>`;
const link = (label, i, href, cls = "") =>
  `<a class="button ${cls}" href="#${href}">${icon(i)}${label}</a>`;
const input = (label, name, type = "text", attrs = "") =>
  `<label>${label}<input name="${name}" type="${type}" required ${attrs}></label>`;
const area = (label, name = "body", placeholder = "") =>
  `<label>${label}<textarea name="${name}" required maxlength="4000" placeholder="${placeholder}"></textarea></label>`;
const select = (name, values, current, all = "") =>
  `<select aria-label="${name}" name="${name}">${all ? `<option value="">${all}</option>` : ""}${values.map((v) => `<option ${v === current ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>`;
const date = (t) =>
  new Date(t * 1000).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
function portal(content, wide = false) {
  app.innerHTML = `<header>${brand}${location.hash === "#login" ? link("Customer portal", "arrow-left", "home", "white") : link("Agent sign in", "user-round", "login", "white")}</header><main class="portal ${wide ? "wide" : ""}">${content}</main>`;
}
function home() {
  portal(
    `<section class="intro"><small>CUSTOMER SUPPORT</small><h1>How can we help?</h1><p>Write to us in English, Hindi or Bangla. You can use Hinglish or Banglish, too.</p>
 <div class="art" aria-hidden="true"><b>Hello!</b><b>नमस्ते</b><b>নমস্কার</b></div>
 <div class="hint">${icon("lock-keyhole")}<div><strong>Already submitted a ticket?</strong><br>Open the private link you saved after submitting it.</div></div></section>
 <form id="submit" class="panel"><h2>Submit a ticket</h2>${input("Your name", "name", "text", 'autocomplete="name" maxlength="100"')}${input("Email address", "from", "email", 'autocomplete="email" maxlength="254"')}${input("Subject", "subject", "text", 'maxlength="160" placeholder="A short summary of the issue"')}${area("Message", "body", "What happened? Include any error messages.")}<div class="muted">Leave out passwords, OTPs and card details.</div>${btn("Submit ticket", "send")}</form>`,
    true,
  );
}
function login() {
  portal(
    `<form id="login" class="panel"><small>TEAM WORKSPACE</small><h1>Agent sign in</h1>${input("Username", "name", "text", 'autocomplete="username"')}${input("Password", "password", "password", 'autocomplete="current-password"')}${btn("Sign in", "arrow-right")}</form>`,
  );
}
const number = (id) => "#" + String(id).padStart(4, "0");
function thread(t, publicView = false) {
  return t.messages
    .map((m) =>
      m.kind === "history"
        ? `<div class="history">${icon("history")}${esc(m.actor)} · ${esc(m.body)} · ${date(m.at)}</div>`
        : `<article class="${m.kind}"><div class="row"><strong>${publicView ? (m.kind === "customer" ? "You" : "Support team") : esc(m.actor)}${m.kind === "note" ? " · Internal note" : ""}</strong><time>${date(m.at)}</time></div><p>${esc(m.body)}</p></article>`,
    )
    .join("");
}
async function track(token) {
  const t = await api("track", { token });
  portal(
    `<div class="panel"><small>TICKET ${number(t.id)} · ${t.status}</small><h2>${esc(t.subject)}</h2><p>Save this private link to read replies. Anyone with it can view and reply to this ticket. No email will be sent.</p><input aria-label="Private link" readonly value="${esc(location.href)}">${btn("Copy private link", "copy", "copy", "white")}${thread(t, true)}<form id="follow">${area("Add a message")}${btn("Send message", "send")}</form></div>`,
  );
}
const qicon = {
  Security: "shield-check",
  Account: "contact",
  Billing: "credit-card",
  Technical: "monitor",
  General: "circle-help",
  Triage: "inbox",
};
const active = (t) => !["Resolved", "Closed"].includes(t.status);
function shell(title, content, actions = "") {
  const { user, tickets, config } = state;
  const nav = (label, i, hash, on, count = "") =>
    `<a href="#${hash}" class="nav ${on ? "active" : ""}">${icon(i)}${esc(label)}<span>${count}</span></a>`;
  app.innerHTML = `<div class="layout"><aside>${brand}<small>WORKSPACE</small>${nav("All tickets", "files", "inbox", title === "All tickets", tickets.filter(active).length)}${nav("My tickets", "user-round", "mine", title === "My tickets", tickets.filter((t) => active(t) && t.owner === user.name).length)}
 <small>QUEUES</small>${config.queues.map((q) => nav(q, qicon[q] || "inbox", "queue/" + encodeURIComponent(q), queue === q && title === q, tickets.filter((t) => active(t) && t.queue === q).length)).join("")}
 <small>TOOLS</small>${nav("Import JSON", "upload", "import", title === "Import JSON")}${user.role === "admin" ? nav("Reports", "chart-column", "reports", title === "Reports") + nav("Settings", "settings", "settings", title === "Settings") : ""}
 <footer><div class="avatar">${esc(user.name[0].toUpperCase())}</div><div>${esc(user.name)}<div class="muted">${user.role === "admin" ? "Administrator" : "Agent"}</div></div><button data-action="logout" aria-label="Sign out">${icon("log-out")}</button></footer></aside>
 <main class="work"><div class="row top"><button aria-label="Menu" class="mobile white" data-action="menu">${icon("menu")}</button><h1>${esc(title)}</h1><div class="actions">${actions}</div></div>${content}</main></div>`;
}
const badge = (t) => `<span class="badge ${t.urgency}">${t.urgency}</span>`;
const sla = (t) =>
  t.first
    ? `<span class="muted">Replied</span>`
    : `<span data-due="${t.due}"></span>`;
function tick() {
  document.querySelectorAll("[data-due]").forEach((el) => {
    const s = +el.dataset.due - Math.floor(Date.now() / 1000),
      n = Math.abs(s);
    el.className = s < 0 ? "late" : s < 900 ? "soon" : "";
    el.textContent =
      (n >= 3600 ? Math.floor(n / 3600) + "h " : "") +
      Math.floor((n % 3600) / 60) +
      "m " +
      (n < 3600 ? (n % 60) + "s " : "") +
      (s < 0 ? "late" : "left");
  });
}
setInterval(tick, 1000);
function inbox(view, q) {
  queue = q || "";
  const title = q || (view === "mine" ? "My tickets" : "All tickets");
  shell(
    title,
    `<div class="toolbar"><label class="search">${icon("search")}<input type="search" aria-label="Search tickets" placeholder="Search tickets or customers" value="${esc(filters.search)}"></label>${select("status", ["Active", "All statuses", ...state.statuses], filters.status || "Active")}${select("urgency", state.levels, filters.urgency, "All priorities")}${select("language", state.languages, filters.language, "All languages")}${select("sort", ["Newest", "SLA first", "Priority"], filters.sort)}</div><div id="list"></div>`,
    btn("Refresh", "refresh-cw", "refresh", "white") +
      link("New ticket", "plus", "home"),
  );
  renderList();
}
function renderList() {
  let rows = state.tickets.filter(
    (t) =>
      (!queue || t.queue === queue) &&
      (location.hash !== "#mine" || t.owner === state.user.name) &&
      (!filters.status || filters.status === "Active"
        ? active(t)
        : filters.status === "All statuses" || t.status === filters.status) &&
      ["language", "urgency"].every(
        (k) => !filters[k] || t[k] === filters[k],
      ) &&
      [t.name, t.email, t.subject, number(t.id)]
        .join(" ")
        .toLowerCase()
        .includes((filters.search || "").toLowerCase()),
  );
  if (filters.sort === "SLA first")
    rows.sort(
      (a, b) => (a.first ? Infinity : a.due) - (b.first ? Infinity : b.due),
    );
  if (filters.sort === "Priority")
    rows.sort(
      (a, b) =>
        state.levels.indexOf(a.urgency) - state.levels.indexOf(b.urgency),
    );
  const start = page * 15;
  if (start >= rows.length && page) {
    page = 0;
    return renderList();
  }
  $("#list").innerHTML = rows.length
    ? `<div class="table"><table><thead><tr><th>Ticket</th><th>Queue</th><th>Language</th><th>Priority</th><th>Status</th><th>First response</th></tr></thead><tbody>${rows
        .slice(start, start + 15)
        .map(
          (t) =>
            `<tr data-id="${t.id}"><td><a href="#ticket/${t.id}">${esc(t.subject)}</a><div class="muted">${number(t.id)} · ${esc(t.name)} · ${date(t.created)}</div></td><td>${esc(t.queue)}</td><td>${t.language}${t.script === "Latin" && t.language !== "English" ? " · Latin" : ""}</td><td>${badge(t)}</td><td><span class="dot ${t.status.split(" ")[0]}"></span>${t.status}</td><td>${sla(t)}</td></tr>`,
        )
        .join("")}</tbody></table></div>
 <div class="row pagination">${start + 1}–${Math.min(rows.length, start + 15)} of ${rows.length} tickets<div>${page ? btn("Previous", "arrow-left", "prev", "white") : ""}${rows.length > start + 15 ? btn("Next", "arrow-right", "next", "white") : ""}</div></div>`
    : '<div class="panel">No tickets match this view. Try another status or clear your filters.</div>';
  tick();
}
function detail(t) {
  if (ticket?.id !== t.id) buffers = {};
  ticket = t;
  const choices = {
    status: state.statuses,
    owner: [
      "Unassigned",
      ...state.users.filter((u) => u.enabled).map((u) => u.name),
    ],
    queue: state.config.queues,
    urgency: state.levels,
    category: state.categories,
    language: state.languages,
    script: ["Latin", "Mixed", "Devanagari", "Bengali"],
  };
  shell(
    "Ticket " + number(t.id),
    `<div class="split"><section><div class="panel"><div class="row">${badge(t)}<span class="muted">${t.source} · ${date(t.created)}</span></div><h2>${esc(t.subject)}</h2><div class="muted">${esc(t.name)} · ${esc(t.email)}</div>${thread(t)}</div>
 <form id="compose" class="panel"><div class="row">${select("kind", ["Public reply", "Internal note"])}${btn("Suggest reply", "sparkles", "draft", "light")}</div><div class="muted" id="source">Visible to the customer after sending.</div>${area("Message")}${btn("Send reply", "send")}</form></section>
 <form id="update" class="panel"><div class="row"><strong>First response</strong>${sla(t)}</div><div class="muted">${t.first ? "Sent " + date(t.first) : "Due " + date(t.due)}</div>
 ${Object.entries(choices)
   .map(
     ([k, opts]) =>
       `<label>${k[0].toUpperCase() + k.slice(1)}${select(k, opts, t[k])}</label>`,
   )
   .join("")}${btn("Save changes", "check")}
 <hr><strong>Original routing</strong><p>${esc(t.original)} · ${esc(t.reason)}</p>${["language", "category", "urgency"].map((k) => `<div class="row muted">${t.prediction[k]}<strong>${t.prediction[k + "_score"]}%</strong></div>`).join("")}</form></div>`,
    link("All tickets", "arrow-left", "inbox", "white"),
  );
  tick();
}
async function reports() {
  const events = await api("reports"),
    ts = state.tickets,
    replied = ts.filter((t) => t.first);
  const corrected = new Set(events.map((e) => e.ticket)).size;
  const stats = [
    ["Tickets", ts.length],
    [
      "Never rerouted",
      ts.length ? ((1 - corrected / ts.length) * 100).toFixed(1) + "%" : "—",
    ],
    [
      "Avg. first reply",
      replied.length
        ? Math.round(
            replied.reduce((n, t) => n + t.first - t.created, 0) /
              replied.length /
              60,
          ) + " min"
        : "—",
    ],
    [
      "Within SLA",
      replied.filter((t) => t.first <= t.due).length + " / " + replied.length,
    ],
  ];
  const chart = (key, items) =>
    `<section class="panel"><h2>By ${key}</h2>${items
      .map((v) => {
        let n = ts.filter((t) => t[key] === v).length;
        return `<div class="row">${v}<b>${n}</b></div><progress max="${ts.length || 1}" value="${n}"></progress>`;
      })
      .join("")}</section>`;
  shell(
    "Reports",
    `<p>All time · Includes sample tickets. Response metrics count tickets with a public reply.</p><div class="stats">${stats.map(([k, v]) => `<div class="panel">${k}<h2>${v}</h2></div>`).join("")}</div><div class="charts">${chart("language", state.languages)}${chart("category", state.categories)}</div>
 <section class="panel"><h2>Routing accuracy</h2><p>${corrected} distinct tickets rerouted out of ${ts.length}. The share never rerouted estimates accuracy. Unreviewed tickets may still be wrong.</p>${events.map((e) => `<p><a href="#ticket/${e.ticket}">${number(e.ticket)}</a> · ${esc(e.before)} → ${esc(e.after)} · ${esc(e.actor)} · ${date(e.at)}</p>`).join("") || "No reroutes recorded."}</section>`,
  );
}
function settings() {
  const c = state.config;
  shell(
    "Settings",
    `<form id="config" class="panel"><h2>Routing rules</h2><p>Critical security incidents go directly to Security. Low confidence goes to Triage. The first enabled match wins. Each row shows language, category, urgency and destination, in that order. * matches any value.</p>
 <div id="rules"></div>${btn("Add rule", "plus", "add", "white")}
 <hr><div class="toolbar">${input("Minimum confidence (%)", "threshold", "number", `min="0" max="100" value="${c.threshold}"`)}<label>New queue (optional)<input name="queue" maxlength="30" pattern="[A-Za-z][A-Za-z0-9 \\-]{0,29}"></label></div>
 <h3>First response targets in minutes</h3><div class="toolbar">${state.levels.map((k) => input(k, k, "number", `min="1" max="43200" value="${c.sla[k]}"`)).join("")}</div><p>Changes apply to new tickets. Save a new queue before using it in rules.</p>${btn("Save settings", "check")}</form>
 <form id="users" class="panel"><h2>Team accounts</h2><p>Choose an account to edit it. Saving signs that user out.</p><div class="actions">${state.users.map((u, i) => btn(esc(u.name) + (u.enabled ? "" : " (disabled)"), "user-round", "user-" + i, "white")).join("")}</div>
 <div class="toolbar">${input("Username", "name", "text", 'maxlength="32" autocomplete="off"')}<label>Role${select("role", ["agent", "admin"])}</label><label>New password<input type="password" name="password" minlength="12" maxlength="128" autocomplete="new-password"></label><label><input type="checkbox" name="enabled" checked> Enabled</label></div><p>Use 12 or more characters. Leave blank to keep an existing password.</p>${btn("Save account", "check")}</form>`,
  );
  renderRules();
}
function renderRules() {
  $("#rules").innerHTML = state.config.rules
    .map(
      (r, i) =>
        `<div class="rule" data-index="${i}"><label><input type="checkbox" name="enabled" ${r.enabled ? "checked" : ""}> ${i + 1}</label>${select("language", ["*", ...state.languages], r.language)}${select("category", ["*", ...state.categories], r.category)}${select("urgency", ["*", ...state.levels], r.urgency)} → ${select("queue", state.config.queues, r.queue)}<button aria-label="Move up" data-action="up" type="button" ${i ? "" : "disabled"}>${icon("arrow-up")}</button><button aria-label="Remove rule" data-action="remove" type="button">${icon("trash-2")}</button></div>`,
    )
    .join("");
}
async function navigate() {
  const [view, arg] = location.hash.slice(1).split("/");
  document.title = "TriLingo Desk";
  if (!view || view === "home") return home();
  if (view === "login") return login();
  if (view === "track") return track(arg);
  state = await api("inbox");
  if (["reports", "settings"].includes(view) && state.user.role !== "admin")
    throw Error("Administrator access required.");
  if (view === "ticket") detail(await api("ticket/" + Number(arg)));
  else if (view === "reports") await reports();
  else if (view === "settings") settings();
  else if (view === "import")
    shell(
      "Import JSON",
      `<form class="panel" id="import"><h2>Email-style ticket</h2><p>Paste one JSON object or load a file. Name is optional.</p><input type="file" accept=".json" aria-label="Load JSON">${area("JSON", "json")}<p>Example</p><pre>{"from":"rita@example.com","name":"Rita","subject":"Payment failed","body":"Amar taka kete geche."}</pre>${btn("Import ticket", "upload")}</form>`,
    );
  else inbox(view, view === "queue" ? decodeURIComponent(arg) : "");
}
async function load() {
  try {
    await navigate();
    window.scrollTo(0, 0);
  } catch (e) {
    portal(
      `<div class="panel"><h2>Unable to open this page</h2><p>${esc(e.message)}</p>${link("Return home", "arrow-left", "home")}</div>`,
    );
  }
}
window.onhashchange = () => {
  page = 0;
  filters = {};
  load();
};
app.onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target,
    d = Object.fromEntries(new FormData(f)),
    submit = e.submitter;
  if (submit) submit.disabled = true;
  try {
    switch (f.id) {
      case "login":
        await api("login", d);
        location.hash = "inbox";
        break;
      case "submit":
        location.hash = "track/" + (await api("submit", d)).token;
        break;
      case "follow":
        await api("follow", { ...d, token: location.hash.split("/")[1] });
        await load();
        break;
      case "import": {
        const r = await api("import", JSON.parse(d.json));
        f.innerHTML = `<h2>Imported ${number(r.id)}</h2><p>Save this private customer link now.</p><input readonly aria-label="Private link" value="${esc(location.origin)}/#track/${r.token}">${link("Open ticket", "arrow-right", "ticket/" + r.id)}`;
        break;
      }
      case "compose":
      case "update": {
        const payload =
          f.id === "update"
            ? { kind: "update", changes: d }
            : {
                kind: d.kind === "Internal note" ? "note" : "reply",
                body: d.body,
              };
        const mode = $("#compose select").value;
        buffers[mode] = $("#compose textarea").value;
        const previous = new FormData($("#update"));
        const result = await api("ticket/" + ticket.id, {
          ...payload,
          version: ticket.version,
        });
        if (f.id === "compose") buffers[mode] = "";
        detail(result);
        if (f.id === "compose")
          for (const [k, v] of previous) $("#update").elements[k].value = v;
        $("#compose select").value = mode;
        $("#compose select").dataset.ready = "no";
        $("#compose select").dispatchEvent(
          new Event("change", { bubbles: true }),
        );
        notify(
          f.id === "update"
            ? "Changes saved"
            : payload.kind === "note"
              ? "Internal note added"
              : "Reply sent to the customer portal",
        );
        break;
      }
      case "config": {
        const c = state.config;
        await api("config", {
          ...c,
          threshold: +d.threshold,
          queues: d.queue ? [...c.queues, d.queue.trim()] : c.queues,
          sla: Object.fromEntries(state.levels.map((k) => [k, +d[k]])),
        });
        await load();
        notify("Settings saved");
        break;
      }
      case "users":
        await api("users", { ...d, enabled: !!d.enabled });
        await load();
        notify("Account saved");
        break;
    }
  } catch (err) {
    notify(
      err instanceof SyntaxError
        ? "Invalid JSON. Check quotes, commas and braces."
        : err.message,
    );
  } finally {
    if (submit) submit.disabled = false;
  }
};
app.oninput = (e) => {
  const el = e.target;
  if (el.closest(".search")) {
    filters.search = el.value;
    page = 0;
    renderList();
  }
};
app.onchange = async (e) => {
  const el = e.target;
  if (el.type === "file" && el.files[0]) {
    if (el.files[0].size > 100000) return notify("File exceeds 100 KB.");
    $("#import textarea").value = await el.files[0].text();
  }
  if (el.closest(".rule")) {
    state.config.rules[el.closest(".rule").dataset.index][el.name] =
      el.type === "checkbox" ? el.checked : el.value;
  }
  if ($("#list") && el.matches("select")) {
    filters[el.name] = el.value;
    page = 0;
    renderList();
  }
  if (el.name === "kind") {
    const note = el.value === "Internal note";
    const box = $("#compose textarea");
    if (el.dataset.ready !== "no")
      buffers[note ? "Public reply" : "Internal note"] = box.value;
    box.value = buffers[el.value] || "";
    el.dataset.ready = "yes";
    $("#source").textContent = note
      ? "Only your team can see this note."
      : "Visible to the customer after sending.";
    $('[data-action="draft"]').hidden = note;
    $("#compose button:not([type])").textContent = note
      ? "Add note"
      : "Send reply";
  }
};
app.onclick = async (e) => {
  const row = e.target.closest("tr[data-id]");
  if (row) location.hash = "ticket/" + row.dataset.id;
  const b = e.target.closest("[data-action]");
  if (
    $("aside.shown") &&
    !e.target.closest("aside") &&
    b?.dataset.action !== "menu"
  )
    $("aside").classList.remove("shown");
  if (e.target.closest(".nav")) $("aside").classList.remove("shown");
  if (!b) return;
  const a = b.dataset.action;
  try {
    if (a === "copy") {
      await navigator.clipboard.writeText(location.href);
      notify("Link copied");
    }
    if (a === "menu") $("aside").classList.toggle("shown");
    if (a === "logout") {
      await api("logout", {});
      state = ticket = null;
      buffers = {};
      location.hash = "login";
    }
    if (a === "refresh") await load();
    if (a === "next" || a === "prev") {
      page += a === "next" ? 1 : -1;
      renderList();
      window.scrollTo(0, 0);
    }
    if (a === "draft") {
      const area = $("#compose textarea");
      if (area.value && !confirm("Replace your current message with a draft?"))
        return;
      b.disabled = true;
      const before = area.value;
      const result = await api("ticket/" + ticket.id + "/draft", {});
      if (area.value !== before)
        return notify(
          "Your message changed. Request another draft to replace it.",
        );
      if (area.isConnected && $("#compose select").value === "Public reply") {
        area.value = result.text;
        $("#source").textContent =
          result.source + " · Review and edit before sending.";
        area.focus();
      }
    }
    if (["add", "up", "remove"].includes(a)) {
      const rules = state.config.rules,
        i = Number(b.closest(".rule")?.dataset.index);
      if (a === "add")
        rules.push({
          category: "*",
          language: "*",
          urgency: "*",
          queue: "Triage",
          enabled: true,
        });
      if (a === "remove") rules.splice(i, 1);
      if (a === "up" && i > 0)
        [rules[i - 1], rules[i]] = [rules[i], rules[i - 1]];
      renderRules();
    }
    if (a.startsWith("user-")) {
      const u = state.users[a.slice(5)],
        f = $("#users").elements;
      f.name.value = u.name;
      f.role.value = u.role;
      f.enabled.checked = u.enabled;
      f.password.value = "";
    }
  } catch (err) {
    notify(err.message);
  } finally {
    b.disabled = false;
  }
};
load();

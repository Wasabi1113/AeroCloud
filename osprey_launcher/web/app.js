"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const TOKEN = $('meta[name="osprey-token"]').content;
const S = { state: null, shown: "", later: "", wsEdited: false };

async function api(path, body) {
  const opt = { headers: { "X-Token": TOKEN } };
  if (body !== undefined) { opt.method = "POST"; opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok && r.status !== 409) throw new Error(j.error || r.statusText);
  return j;
}
let toastTimer;
function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("on"); clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove("on"), 3200); }

// A simple glyph for each program, drawn with the card's colour.
const GLYPH = {
  aero: '<path d="M4 38c10-14 26-20 52-14-8 10-24 20-52 14z"/><path d="M14 40l-6 10M32 44l-2 10M24 22v-6"/>',
  scenario: '<path d="M6 54c0-24 10-40 30-40h22"/><circle cx="6" cy="54" r="3"/><circle cx="22" cy="34" r="3"/><circle cx="36" cy="14" r="3"/><circle cx="58" cy="14" r="3"/>',
  wing: '<path d="M4 20c14-8 30-8 56 0-14 6-32 6-56 0z"/><path d="M4 34c14-8 30-8 56 0-14 6-32 6-56 0z"/><path d="M4 48c14-8 30-8 56 0-14 6-32 6-56 0z"/>',
  optimizer: '<path d="M8 54V30M24 54V16M40 54V38M56 54V8"/><path d="M4 58h56"/>',
  drive: '<circle cx="32" cy="32" r="24"/><circle cx="32" cy="32" r="5"/><path d="M32 37v19M27 30L9 24M37 30l18-6"/>',
};
const glyph = (k) => '<svg viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">' + (GLYPH[k] || GLYPH.aero) + "</svg>";
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const mb = (n) => (n / 1048576).toFixed(n > 10485760 ? 0 : 1) + " MB";

function pills(a) {
  const out = [];
  if (a.installed) out.push('<span class="pill">Installed <b>' + esc(a.installed_version || "?") + "</b></span>");
  if (a.latest && (!a.installed || a.update)) out.push('<span class="pill' + (a.update ? " hot" : "") + '">Newest <b>' + esc(a.latest) + "</b></span>");
  if (a.size && (!a.installed || a.update)) out.push('<span class="pill">' + mb(a.size) + "</span>");
  if (a.damaged) out.push('<span class="pill warn">Files missing</span>');
  if (!a.reachable && !a.installed) out.push('<span class="pill warn">Can not reach GitHub</span>');
  return out.join("");
}

// A question box in the page's own style, in place of the browser's grey one.
const TRASH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/></svg>';
function ask(title, bodyHtml, yes) {
  return new Promise((done) => {
    $("#askTitle").textContent = title; $("#askBody").innerHTML = bodyHtml; $("#askIcon").innerHTML = TRASH;
    const y = $("#askYes"); y.textContent = yes || "Uninstall"; y.className = "danger";
    const end = (v) => { $("#ask").hidden = true; document.removeEventListener("keydown", key); done(v); };
    const key = (e) => { if (e.key === "Escape") end(false); };
    y.onclick = () => end(true); $("#askNo").onclick = () => end(false);
    $("#ask").onclick = (e) => { if (e.target.id === "ask") end(false); };
    document.addEventListener("keydown", key);
    $("#ask").hidden = false; $("#askNo").focus();
  });
}
function tell(title, text) { toast(text); }

const LAUNCH = {};   // app id -> time until which its button shows Launching
function launchBtn(a, main) {
  if ((LAUNCH[a.id] || 0) > Date.now()) return '<button class="primary big pressed" disabled>Launching</button>';
  return '<button class="' + (main ? "primary big" : "big") + '" data-act="launch">Launch</button>';
}
// Pictures for the cards. The car's wheels turn and the airfoil flow runs
// only while the mouse is over the card.
function wheel(cx, cy, rx, ry) {
  return '<g transform="translate(' + cx + " " + cy + ") scale(" + (rx / ry).toFixed(3) + ' 1)"><g class="spin">' +
    '<circle r="' + ry + '" fill="#9fb2d0"/><circle r="' + (ry * 0.72).toFixed(1) + '" fill="#6d82a8"/>' +
    '<path stroke="#1b2b52" stroke-width="' + (ry * 0.2).toFixed(1) + '" stroke-linecap="round" d="M0 0V-' + ry * 0.85 + "M0 0L" + (ry * 0.81).toFixed(1) + " -" + (ry * 0.26).toFixed(1) +
    "M0 0L" + (ry * 0.5).toFixed(1) + " " + (ry * 0.69).toFixed(1) + "M0 0L-" + (ry * 0.5).toFixed(1) + " " + (ry * 0.69).toFixed(1) + "M0 0L-" + (ry * 0.81).toFixed(1) + " -" + (ry * 0.26).toFixed(1) + '"/>' +
    '<circle r="' + (ry * 0.2).toFixed(1) + '" fill="#1b2b52"/></g></g>';
}
const ART = {
  pose_car: '<svg class="carart" viewBox="0 0 768 768"><g fill="#0e1a38"><ellipse cx="432" cy="478" rx="52" ry="70"/><ellipse cx="636" cy="372" rx="50" ry="66"/>' +
    '<ellipse cx="188" cy="398" rx="48" ry="50"/><ellipse cx="338" cy="290" rx="44" ry="42"/></g>' +
    '<g class="speed" stroke="#7fb8ff" stroke-width="5" stroke-linecap="round" fill="none"><path d="M560 520l120 -62"/><path d="M610 560l90 -47"/><path d="M500 600l70 -36"/><path d="M690 470l50 -26"/></g>' +
    '<image href="app_pose_assistant.png" width="768" height="768"/><g class="wheels">' + wheel(447, 482, 20, 35) + wheel(653, 376, 18, 32) + wheel(203, 414, 12, 25) + "</g></svg>",
  flow: '<svg class="flowart" viewBox="0 0 100 100"><defs><clipPath id="fclip"><rect width="100" height="100" rx="23"/></clipPath></defs><g clip-path="url(#fclip)">' +
    '<image href="app_multi_element.png" width="100" height="100"/><g class="flow" fill="none" stroke-linecap="round">' +
    '<path stroke="#bfe0ff" d="M-5,2 C30,8 55,28 105,30"/><path stroke="#bfe0ff" d="M-5,10 C25,14 50,38 105,40"/><path stroke="#d8ecff" d="M-5,17 C20,20 45,48 105,50"/>' +
    '<path stroke="#fff7b0" d="M-5,38 C8,62 40,80 105,80"/><path stroke="#fff7b0" d="M-5,50 C10,70 45,86 105,86"/><path stroke="#eaffc0" d="M-5,62 C15,78 50,91 105,91"/>' +
    '<path stroke="#bfe0ff" d="M-5,76 C25,86 60,95 105,95"/></g><image href="app_multi_element_foils.png" width="100" height="100"/></g></svg>',
};
function art(a) { return ART[a.art] || glyph(a.icon); }
// the Driver View picture is a file of its own; once it is in, draw again
fetch("app_driver_view.svg").then((r) => (r.ok ? r.text() : "")).then((t) => { if (t.includes("<svg")) { ART.driver_view = t; S.shown = ""; if (S.state) render(); } }).catch(() => {});

async function pickVersion(id) {
  const a = S.state.apps.find((x) => x.id === id);
  $("#versTitle").textContent = a.name + " versions";
  $("#versNote").textContent = "Looking on GitHub";
  $("#versList").innerHTML = ""; $("#vers").hidden = false;
  $("#versClose").onclick = () => { $("#vers").hidden = true; };
  $("#vers").onclick = (e) => { if (e.target.id === "vers") $("#vers").hidden = true; };
  let r;
  try { r = await api("/api/app/versions", { id }); } catch (e) { r = { ok: false, error: String(e.message || e), versions: [] }; }
  if (!r.ok) { $("#versNote").textContent = r.error || "Could not get the list."; return; }
  if (!r.versions.length) { $("#versNote").textContent = "No release has an installer yet."; return; }
  $("#versNote").textContent = "Pick any release. Your settings and saved files stay. Going back to an older one is fine, and you can come forward again the same way.";
  $("#versList").innerHTML = r.versions.map((v, i) => {
    const here = r.installed === v.version;
    return '<div class="vrow' + (here ? " here" : "") + '"><b>' + esc(v.version) + "</b><span>" + esc(v.date) + "</span>" +
      (i === 0 ? '<i class="pill">Newest</i>' : "") + (here ? '<i class="pill ok">Installed</i>' : "") +
      '<span class="spacer"></span><button' + (here ? "" : ' class="primary"') + ' data-ver="' + esc(v.version) + '">' + (here ? "Install again" : "Install this") + "</button></div>";
  }).join("");
  $("#versList").onclick = async (e) => {
    const b = e.target.closest("button[data-ver]"); if (!b) return;
    $("#vers").hidden = true;
    const s2 = await api("/api/app/install", { id, version: b.dataset.ver });
    toast(s2.started ? "Installing " + a.name + " " + b.dataset.ver : "Something is already running for it.");
    S.state = await api("/api/state"); S.shown = ""; render();
  };
}


function card(a) {
  const t = a.task, busy = ["queued", "downloading", "installing", "removing"].includes(t.state);
  const style = ' style="--c:' + esc(a.accent) + '"';
  if (a.soon) {
    return '<div class="card soon" data-id="' + a.id + '"' + style + '><div class="sart' + (ART[a.art] ? " pic" : "") + '">' + art(a) + "</div>" +
      '<div class="sbody"><div class="cname">' + esc(a.name) + '</div><div class="ctag">' + esc(a.tagline) + '</div>' +
      '<div class="cdesc">' + esc(a.description) + '</div></div><span class="ribbon">COMING SOON</span></div>';
  }
  let acts = "", bar = "", msg = "";
  if (a.damaged) acts = '<button class="primary big" data-act="install">Repair</button>';
  else if (a.update) acts = '<button class="primary big" data-act="install">Update to ' + esc(a.latest) + '</button>' + launchBtn(a, false);
  else if (a.installed) acts = launchBtn(a, true);
  else acts = '<button class="primary big" data-act="install"' + (a.reachable ? "" : " disabled") + ">Install</button>";
  acts += '<button class="link plain" data-act="versions">Versions</button>';
  if (a.installed) acts += '<button class="link" data-act="remove">Uninstall</button>';
  if (busy) {
    const pct = t.total ? Math.round(100 * t.done / t.total) : 0;
    const label = { queued: "Waiting", downloading: "Downloading " + pct + "%", installing: "Installing", removing: "Removing" }[t.state];
    bar = '<div class="bar' + (t.state === "downloading" ? "" : " busy") + '"><i style="width:' + pct + '%"></i></div><div class="cstat">' + label + "</div>";
    acts = '<button class="primary big" disabled>' + label + "</button>";
  }
  if (t.state === "error") msg = '<div class="errbox">' + esc(t.error) + "</div>";
  const state = a.damaged ? '<span class="ribbon warn">NEEDS REPAIR</span>' : a.update ? '<span class="ribbon upd">UPDATE</span>'
    : a.installed ? '<span class="ribbon ok">INSTALLED</span>' : "";
  return '<div class="card big" data-id="' + a.id + '"' + style + '><div class="art">' + art(a) + state + "</div>" +
    '<div class="cbody"><div class="cname">' + esc(a.name) + '</div><div class="ctag">' + esc(a.tagline) + "</div>" +
    '<div class="cdesc">' + esc(a.description) + '</div><div class="pills">' + pills(a) + "</div>" + bar + msg +
    '<div class="cact">' + acts + "</div></div></div>";
}

function render() {
  const st = S.state; if (!st) return;
  const sig = JSON.stringify([st.apps, st.workspace.files.map((f) => f.name + f.bytes), st.workspace.path]);
  if (sig !== S.shown) {
    S.shown = sig;
    $("#grid").innerHTML = st.apps.filter((a) => !a.soon).map(card).join("");
    const soon = st.apps.filter((a) => a.soon);
    $("#soonGrid").innerHTML = soon.map(card).join("");
    $("#soonHead").hidden = !soon.length;
    for (const a of st.apps) {
      if (a.task.state === "error" && S.toasted !== a.id + a.task.error) { S.toasted = a.id + a.task.error; toast(a.name + ": " + a.task.error); }
    }
    const inst = st.apps.filter((a) => a.installed);
    $("#installedList").innerHTML = inst.length ? inst.map((a) =>
      '<a class="navitem' + (a.update ? " upd" : "") + '" data-play="' + a.id + '"><span class="dot"></span>' + esc(a.name) + '<span class="play">LAUNCH</span></a>').join("")
      : '<div class="navempty">Nothing yet</div>';
    const miss = st.apps.filter((a) => !a.soon && (!a.installed || a.update || a.damaged) && !(a.task.state !== "idle" && a.task.state !== "error"));
    const ia = $("#installAll");
    ia.disabled = !miss.length || st.busy;
    ia.textContent = miss.length && st.apps.some((a) => a.installed && a.update) && !st.apps.some((a) => !a.soon && !a.installed) ? "Update all" : "Install all";
    $("#chipWs").textContent = "workspace: " + st.workspace.path;
    if (!S.wsEdited) $("#wsPath").value = st.workspace.path;
    $("#wsFiles").innerHTML = st.workspace.files.length ? st.workspace.files.map((f) =>
      "<div><span>" + esc(f.name) + "</span><span>" + f.bytes + " bytes</span><span>" + (f.age < 90 ? f.age + " s ago" : f.age < 5400 ? Math.round(f.age / 60) + " min ago" : Math.round(f.age / 3600) + " h ago") + "</span></div>").join("")
      : "<div><span>No files yet. They appear when a program saves something for the others.</span></div>";
    $("#verText").textContent = "launcher " + st.version;
  }
}

async function poll() {
  try { S.state = await api("/api/state"); render(); } catch (e) { /* the launcher may be closing */ }
  setTimeout(poll, S.state && S.state.busy ? 600 : 3500);
}

document.addEventListener("click", async (e) => {
  const nav = e.target.closest("[data-page]");
  if (nav) {
    $$(".navitem[data-page]").forEach((n) => n.classList.toggle("on", n === nav));
    $$(".page").forEach((p) => p.classList.toggle("on", p.id === "page_" + nav.dataset.page));
    return;
  }
  const play = e.target.closest("[data-play]");
  if (play) return launch(play.dataset.play);
  const b = e.target.closest("button[data-act]");
  if (!b) return;
  const id = b.closest(".card").dataset.id, act = b.dataset.act;
  if (act === "launch") return launch(id);
  if (act === "versions") return pickVersion(id);
  if (act === "remove") {
    const name = S.state.apps.find((a) => a.id === id).name;
    if (!await ask("Uninstall " + name + "?", "<ul><li>Removes " + esc(name) + " and what it saved on this PC.</li>" +
      '<li class="keep">Your shared workspace folder stays.</li><li class="keep">You can install it again any time.</li></ul>')) return;
    await api("/api/app/uninstall", { id });
  } else await api("/api/app/install", { id });
  S.state = await api("/api/state"); render(); S.shown = ""; render();
});

async function launch(id) {
  if ((LAUNCH[id] || 0) > Date.now()) return;
  LAUNCH[id] = Date.now() + 7000; S.shown = ""; render();
  setTimeout(() => { S.shown = ""; render(); }, 7100);
  let r;
  try { r = await api("/api/app/launch", { id }); } catch (e) { r = { ok: false, error: String(e.message || e) }; }
  if (!r.ok) { LAUNCH[id] = 0; S.shown = ""; render(); toast(r.error); }
}
$("#installAll").onclick = async () => {
  const r = await api("/api/app/installall", {});
  toast(r.started ? "Installing " + r.started + (r.started === 1 ? " program." : " programs.") : "Everything is already installed.");
  S.state = await api("/api/state"); S.shown = ""; render();
};

// workspace page
$("#wsPath").addEventListener("input", () => { S.wsEdited = true; });
$("#wsSave").onclick = async () => {
  const r = await api("/api/workspace", { path: $("#wsPath").value });
  const m = $("#wsMsg"); m.className = "msg " + (r.ok ? "ok" : "err"); m.textContent = r.ok ? "Saved. Programs started from now on use this folder." : r.error;
  if (r.ok) { S.wsEdited = false; S.shown = ""; S.state = await api("/api/state"); render(); }
};
$("#wsOpen").onclick = () => api("/api/workspace/open", {});
$("#wsBrowse").onclick = async () => {
  const r = await api("/api/browse", { start: $("#wsPath").value });
  if (r.path) { $("#wsPath").value = r.path; S.wsEdited = true; }
  else if (r.error) { const m = $("#wsMsg"); m.className = "msg err"; m.textContent = r.error; }
};

// the launcher updates itself, always asking first
function updateBar() {
  let bar = $("#updateBar");
  if (!bar) { bar = document.createElement("div"); bar.id = "updateBar"; bar.className = "updatebar"; document.body.appendChild(bar); }
  return bar;
}
async function checkUpdates(manual) {
  let info;
  try { info = await api("/api/update/check", { force: !!manual }); } catch (e) { if (manual) toast("Could not check for updates."); return; }
  if (info.available) { if (manual || S.later !== info.latest) showUpdate(info); }
  else if (manual) toast(info.ok ? "The launcher is up to date (" + info.current + ")." : (info.error || "Could not check for updates."));
}
function showUpdate(info) {
  const bar = updateBar(); bar.hidden = false;
  bar.innerHTML = '<div class="ut">Launcher ' + esc(info.latest) + ' is ready</div><div class="us">You have ' + esc(info.current) +
    '. Your installed programs and workspace are not touched.</div><div class="ub"><button class="primary" id="updNow">Update now</button><button id="updLater">Later</button></div>';
  $("#updLater").onclick = () => { S.later = info.latest; bar.hidden = true; };
  $("#updNow").onclick = async () => {
    bar.innerHTML = '<div class="ut">Downloading update</div><div class="us" id="updProg">Starting...</div>';
    await api("/api/update/install", {});
    const timer = setInterval(async () => {
      let st; try { st = await api("/api/update/status"); } catch (_) { return; }
      const p = $("#updProg"); if (!p) return;
      if (st.state === "downloading") p.textContent = st.total ? Math.round(100 * st.done / st.total) + "%" : mb(st.done);
      else if (st.state === "installing") p.textContent = "Installing. The launcher will close and open again by itself.";
      else if (st.state === "error") { clearInterval(timer); bar.innerHTML = '<div class="ut">Update failed</div><div class="us">' + esc(st.error) + '</div><div class="ub"><button id="updClose">Close</button></div>'; $("#updClose").onclick = () => { bar.hidden = true; }; }
    }, 600);
  };
}
$("#checkUpd").onclick = () => checkUpdates(true);

setInterval(() => api("/api/ping").catch(() => {}), 3000);
api("/api/ping").catch(() => {});
poll();
setTimeout(() => checkUpdates(false), 2500);

$("#rmSelf").onclick = async () => {
  if (!await ask("Uninstall Aero Cloud?", "<ul><li>Removes Aero Cloud and everything it saved or downloaded.</li>" +
      '<li class="keep">Programs you installed with it stay. Remove those first with their own Uninstall if you want them gone too.</li>' +
      '<li class="keep">Your shared workspace folder is not touched.</li></ul><div class="fine">This cannot be undone.</div>')) return;
  let r;
  try { r = await api("/api/uninstall", {}); } catch (e) { r = { ok: false, error: String(e.message || e) }; }
  if (!r.ok) { toast(r.error || "Could not uninstall."); return; }
  document.body.innerHTML = '<div style="display:grid;place-items:center;height:100vh;color:#e8edf3;font:16px system-ui;text-align:center">' +
    '<div><div style="font-size:22px;font-weight:700;margin-bottom:8px">Removing Aero Cloud</div>' +
    '<div style="color:#7f8fa3">This window closes by itself in a moment.</div></div></div>';
  setTimeout(() => { try { window.close(); } catch (_) { /* the cleanup closes it */ } }, 1200);
};

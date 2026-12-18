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

function card(a) {
  const t = a.task, busy = ["queued", "downloading", "installing", "removing"].includes(t.state);
  const style = ' style="--c:' + esc(a.accent) + '"';
  if (a.soon) {
    return '<div class="card soon" data-id="' + a.id + '"' + style + '><div class="sart">' + glyph(a.icon) + "</div>" +
      '<div class="sbody"><div class="cname">' + esc(a.name) + '</div><div class="ctag">' + esc(a.tagline) + '</div>' +
      '<div class="cdesc">' + esc(a.description) + '</div></div><span class="ribbon">COMING SOON</span></div>';
  }
  let acts = "", bar = "", msg = "";
  if (a.damaged) acts = '<button class="primary big" data-act="install">Repair</button>';
  else if (a.update) acts = '<button class="primary big" data-act="install">Update to ' + esc(a.latest) + '</button><button class="big" data-act="launch">Play</button>';
  else if (a.installed) acts = '<button class="primary big" data-act="launch">Play</button>';
  else acts = '<button class="primary big" data-act="install"' + (a.reachable ? "" : " disabled") + ">Install</button>";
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
  return '<div class="card big" data-id="' + a.id + '"' + style + '><div class="art">' + glyph(a.icon) + state + "</div>" +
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
      '<a class="navitem' + (a.update ? " upd" : "") + '" data-play="' + a.id + '"><span class="dot"></span>' + esc(a.name) + '<span class="play">PLAY</span></a>').join("")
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
  if (act === "remove") {
    const name = S.state.apps.find((a) => a.id === id).name;
    if (!confirm("Remove " + name + " from this PC? Your workspace files stay.")) return;
    await api("/api/app/uninstall", { id });
  } else await api("/api/app/install", { id });
  S.state = await api("/api/state"); render(); S.shown = ""; render();
});

async function launch(id) {
  const r = await api("/api/app/launch", { id });
  toast(r.ok ? "Starting..." : r.error);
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
  if (!confirm("Uninstall the Osprey Launcher?\n\nThis removes the launcher and everything it saved or downloaded.\n\n" +
      "Programs you installed with it stay on this PC. Remove those first with their Uninstall button if you want them gone too. " +
      "Your shared workspace folder is not touched.\n\nThis cannot be undone.")) return;
  let r;
  try { r = await api("/api/uninstall", {}); } catch (e) { r = { ok: false, error: String(e.message || e) }; }
  if (!r.ok) { alert(r.error || "Could not uninstall."); return; }
  document.body.innerHTML = '<div style="display:grid;place-items:center;height:100vh;color:#e8edf3;font:16px system-ui;text-align:center">' +
    '<div><div style="font-size:22px;font-weight:700;margin-bottom:8px">Removing the launcher</div>' +
    '<div style="color:#7f8fa3">This window can be closed. It takes a few seconds.</div></div></div>';
};

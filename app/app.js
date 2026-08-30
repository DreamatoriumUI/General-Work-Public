// app.js — the profile library + send flow. Vanilla JS, no build step.
// Storage is localStorage plus Export/Import so your library is never trapped
// in one browser and never lost.
import { Protocol } from "./protocol.js";

const STORE_KEY = "omega_profiles_v1";

// ---------- storage ----------
function loadAll() {
  try {
    return JSON.parse(localStorage.getItem(STORE_KEY) || "[]");
  } catch {
    return [];
  }
}
function saveAll(list) {
  localStorage.setItem(STORE_KEY, JSON.stringify(list));
}
function uid() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
}

let profiles = loadAll();
let editingId = null;

// ---------- helpers ----------
const $ = (sel) => document.querySelector(sel);
const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  for (const k of kids) n.append(k);
  return n;
};
function targetLabel(id) {
  const t = Protocol.TARGETS.find((x) => x.id === id);
  return t ? t.label : "—";
}
function summarize(p) {
  const parts = Protocol.SOURCES
    .filter((s) => p.map[s.id] && p.map[s.id] !== "NONE")
    .map((s) => `${s.id}→${targetLabel(p.map[s.id]).replace(/\s.*$/, "")}`);
  return parts.length ? parts.join("  ") : "no buttons mapped yet";
}

// ---------- list rendering ----------
function render() {
  const q = $("#search").value.trim().toLowerCase();
  const list = $("#list");
  list.innerHTML = "";
  const filtered = profiles
    .filter((p) =>
      !q ||
      p.name.toLowerCase().includes(q) ||
      (p.game || "").toLowerCase().includes(q))
    .sort((a, b) =>
      (a.game || "").localeCompare(b.game || "") ||
      a.name.localeCompare(b.name));

  $("#empty").hidden = profiles.length !== 0;

  for (const p of filtered) {
    const card = el("div", { className: "card" },
      el("div", { className: "meta" },
        el("div", { className: "game", textContent: p.game || "Unsorted" }),
        el("div", { className: "name", textContent: p.name }),
        el("div", { className: "summary", textContent: summarize(p) })));
    const actions = el("div", { className: "actions" });
    const sendBtn = el("button", { className: "primary", textContent: "Send" });
    sendBtn.onclick = () => openSender(p);
    const editBtn = el("button", { className: "ghost", textContent: "Edit" });
    editBtn.onclick = () => openEditor(p);
    actions.append(sendBtn, editBtn);
    card.append(actions);
    list.append(card);
  }

  // refresh the game autocomplete
  const games = [...new Set(profiles.map((p) => p.game).filter(Boolean))].sort();
  $("#games").innerHTML = games.map((g) => `<option value="${g.replace(/"/g, "&quot;")}">`).join("");
}

// ---------- editor ----------
function buildMapGrid(map) {
  const grid = $("#map-grid");
  grid.innerHTML = "";
  for (const src of Protocol.SOURCES) {
    const sel = el("select", { id: `map-${src.id}` });
    for (const t of Protocol.TARGETS) {
      const opt = el("option", { value: t.id, textContent: t.label });
      if ((map[src.id] || "NONE") === t.id) opt.selected = true;
      sel.append(opt);
    }
    const row = el("div", { className: "map-row" },
      el("label", { textContent: src.label, htmlFor: `map-${src.id}` }), sel);
    grid.append(row);
  }
}
function openEditor(p) {
  editingId = p ? p.id : null;
  $("#editor-title").textContent = p ? "Edit profile" : "New profile";
  $("#f-game").value = p ? (p.game || "") : "";
  $("#f-name").value = p ? p.name : "";
  $("#f-notes").value = p ? (p.notes || "") : "";
  buildMapGrid(p ? p.map : {});
  $("#btn-delete").hidden = !p;
  $("#editor").showModal();
}
function readEditor() {
  const map = {};
  for (const src of Protocol.SOURCES) {
    map[src.id] = $(`#map-${src.id}`).value;
  }
  return {
    game: $("#f-game").value.trim(),
    name: $("#f-name").value.trim(),
    notes: $("#f-notes").value.trim(),
    map,
  };
}
function saveEditor() {
  const data = readEditor();
  if (!data.name || !data.game) {
    alert("Give the profile a game and a name so you can find it later.");
    return;
  }
  if (editingId) {
    const p = profiles.find((x) => x.id === editingId);
    Object.assign(p, data, { updatedAt: Date.now() });
  } else {
    profiles.push({ id: uid(), ...data, updatedAt: Date.now() });
  }
  saveAll(profiles);
  render();
  $("#editor").close();
}
function deleteEditor() {
  if (!editingId) return;
  if (!confirm("Delete this profile? This can't be undone.")) return;
  profiles = profiles.filter((x) => x.id !== editingId);
  saveAll(profiles);
  render();
  $("#editor").close();
}

// ---------- send ----------
let sendingProfile = null;
function openSender(p) {
  sendingProfile = p;
  $("#send-name").textContent = p.name;
  $("#send-log").textContent = "";
  const row = $("#slot-row");
  row.innerHTML = "";
  for (const slot of Protocol.SLOTS) {
    const b = el("button", {
      className: "slot-btn",
      textContent: slot.label,
    });
    b.style.borderColor = slot.color;
    b.style.background = slot.color + "22";
    b.onclick = () => doSend(slot.id);
    row.append(b);
  }
  $("#sender").showModal();
}
function log(msg) {
  $("#send-log").textContent += msg + "\n";
}
async function doSend(slotId) {
  $("#send-log").textContent = "";
  const payload = Protocol.encodeProfile(sendingProfile, slotId);
  const hex = [...payload].map((b) => b.toString(16).padStart(2, "0")).join(" ");

  if (!Protocol.CONFIGURED) {
    log(`SIMULATION (real format not decoded yet).`);
    log(`Would write ${payload.length} bytes to the ${slotId.toUpperCase()} slot:`);
    log(hex);
    log(``);
    log(`When tools/capture gives us the real format, this same button`);
    log(`sends it for real. Nothing else in the app changes.`);
    return;
  }
  try {
    const result = await Protocol.sendProfileOverBluetooth(sendingProfile, slotId, log);
    log("");
    log("✅ " + result);
  } catch (e) {
    log("");
    log("⚠️ " + (e && e.message ? e.message : String(e)));
  }
}

// ---------- export / import ----------
function exportLibrary() {
  const blob = new Blob([JSON.stringify(profiles, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = el("a", { href: url, download: "omega-profiles-backup.json" });
  document.body.append(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
function importLibrary(file) {
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const incoming = JSON.parse(reader.result);
      if (!Array.isArray(incoming)) throw new Error("not a profile list");
      // merge by id; incoming wins on conflict
      const byId = new Map(profiles.map((p) => [p.id, p]));
      for (const p of incoming) {
        if (!p.id) p.id = uid();
        byId.set(p.id, p);
      }
      profiles = [...byId.values()];
      saveAll(profiles);
      render();
      alert(`Imported. Library now has ${profiles.length} profiles.`);
    } catch (e) {
      alert("Couldn't read that file: " + e.message);
    }
  };
  reader.readAsText(file);
}

// ---------- wire up ----------
function init() {
  $("#mock-banner").hidden = Protocol.CONFIGURED;
  $("#btn-new").onclick = () => openEditor(null);
  $("#btn-save").onclick = saveEditor;
  $("#btn-cancel").onclick = () => $("#editor").close();
  $("#editor-close").onclick = () => $("#editor").close();
  $("#btn-delete").onclick = deleteEditor;
  $("#send-close").onclick = () => $("#sender").close();
  $("#search").oninput = render;
  $("#btn-export").onclick = exportLibrary;
  $("#btn-import").onclick = () => $("#file-import").click();
  $("#file-import").onchange = (e) => {
    if (e.target.files[0]) importLibrary(e.target.files[0]);
    e.target.value = "";
  };
  render();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }
}
init();

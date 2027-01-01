import { NoticeBoardRoom } from "./scene3d.js";

const STORAGE_KEY_THEME = "agent-society-board-color-scheme";
const STORAGE_KEY_CACHE = "agent-society-board-cache-v1";
const colorMeta = document.querySelector('meta[name="color-scheme"]');
const systemDarkMq = window.matchMedia("(prefers-color-scheme: dark)");

if (!Object.hasOwn(HTMLElement.prototype, "popover")) {
  import("https://unpkg.com/@oddbird/popover-polyfill@latest/dist/popover.min.js").catch(() => {});
}

const state = {
  board: null,
  focusedNote: null,
  editingId: null,
  pendingDeleteId: null,
  room: null,
};

const els = {
  roomCanvas: document.getElementById("roomCanvas"),
  webglFallback: document.getElementById("webglFallback"),
  boardMeta: document.getElementById("boardMeta"),
  focusStrip: document.getElementById("focusStrip"),
  focusTag: document.getElementById("focusTag"),
  focusTitle: document.getElementById("focusTitle"),
  prevNoteBtn: document.getElementById("prevNoteBtn"),
  nextNoteBtn: document.getElementById("nextNoteBtn"),
  focusFrontBtn: document.getElementById("focusFrontBtn"),
  focusEditBtn: document.getElementById("focusEditBtn"),
  focusPinBtn: document.getElementById("focusPinBtn"),
  focusDeleteBtn: document.getElementById("focusDeleteBtn"),
  zoomOutStripBtn: document.getElementById("zoomOutStripBtn"),
  newNoteBtn: document.getElementById("newNoteBtn"),
  moveModeBtn: document.getElementById("moveModeBtn"),
  zoomOutBtn: document.getElementById("zoomOutBtn"),
  syncBtn: document.getElementById("syncBtn"),
  windToggleBtn: document.getElementById("windToggleBtn"),
  focusLightBtn: document.getElementById("focusLightBtn"),
  roomFinishBtn: document.getElementById("roomFinishBtn"),
  helpBtn: document.getElementById("helpBtn"),
  squadDots: document.getElementById("squadDots"),
  squadDrawer: document.getElementById("squadDrawer"),
  squadList: document.getElementById("squadList"),
  squadMetaHint: document.getElementById("squadMetaHint"),
  copyHubCmdBtn: document.getElementById("copyHubCmdBtn"),
  refreshSquadBtn: document.getElementById("refreshSquadBtn"),
  windSlider: document.getElementById("windSlider"),
  windOut: document.getElementById("windOut"),
  roomLightSlider: document.getElementById("roomLightSlider"),
  roomLightOut: document.getElementById("roomLightOut"),
  warmLampSlider: document.getElementById("warmLampSlider"),
  warmLampOut: document.getElementById("warmLampOut"),
  focusSpotChk: document.getElementById("focusSpotChk"),
  dustChk: document.getElementById("dustChk"),
  themeBtn: document.getElementById("themeBtn"),
  notesDrawer: document.getElementById("notesDrawer"),
  searchInput: document.getElementById("searchInput"),
  drawerList: document.getElementById("drawerList"),
  noteDialog: document.getElementById("noteDialog"),
  noteDialogTitle: document.getElementById("noteDialogTitle"),
  noteForm: document.getElementById("noteForm"),
  closeNoteDialogBtn: document.getElementById("closeNoteDialogBtn"),
  noteTitleInput: document.getElementById("noteTitleInput"),
  notePanelSelect: document.getElementById("notePanelSelect"),
  noteTagInput: document.getElementById("noteTagInput"),
  noteBulletsInput: document.getElementById("noteBulletsInput"),
  notePinnedInput: document.getElementById("notePinnedInput"),
  confirmDialog: document.getElementById("confirmDialog"),
  confirmMessage: document.getElementById("confirmMessage"),
  helpDialog: document.getElementById("helpDialog"),
  closeHelpBtn: document.getElementById("closeHelpBtn"),
  ctrlContextHint: document.getElementById("ctrlContextHint"),
  toastSlot: document.getElementById("toastSlot"),
  srAnnouncer: document.getElementById("srAnnouncer"),
};

function announce(msg) {
  els.srAnnouncer.textContent = msg;
  const pill = document.createElement("div");
  pill.className = "toast-pill";
  pill.textContent = msg;
  els.toastSlot.replaceChildren(pill);
  window.setTimeout(() => {
    if (pill.isConnected) pill.remove();
  }, 2600);
}

/* Light-dismiss fallback for browsers without <dialog closedby="any"> */
if (!("closedBy" in HTMLDialogElement.prototype)) {
  const isOutside = (ev, dlg) => {
    const r = dlg.getBoundingClientRect();
    return ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom;
  };
  for (const dlg of document.querySelectorAll('dialog[closedby="any"]')) {
    let downOutside = false;
    dlg.addEventListener("pointerdown", (ev) => { downOutside = isOutside(ev, dlg); });
    dlg.addEventListener("pointerup", (ev) => { if (downOutside && isOutside(ev, dlg)) dlg.close(""); });
  }
}

/* HUD Color Scheme (Auto / Light / Dark) */
function getStoredTheme() {
  try {
    const v = localStorage.getItem(STORAGE_KEY_THEME);
    return v === "light" || v === "dark" ? v : null;
  } catch (_) {
    return null;
  }
}

function applyHudTheme(pref) {
  colorMeta.content = pref ?? "light dark";
  const resolved = pref ?? (systemDarkMq.matches ? "dark" : "light");
  els.themeBtn.textContent = pref ? (pref === "light" ? "Light" : "Dark") : `Auto (${resolved})`;
}

function cycleHudTheme() {
  const current = getStoredTheme();
  const next = current === null ? "light" : current === "light" ? "dark" : null;
  try {
    if (next) localStorage.setItem(STORAGE_KEY_THEME, next);
    else localStorage.removeItem(STORAGE_KEY_THEME);
  } catch (_) {}
  applyHudTheme(next);
}

systemDarkMq.addEventListener("change", () => {
  if (!getStoredTheme()) applyHudTheme(null);
});
window.addEventListener("storage", (ev) => {
  if (ev.key === STORAGE_KEY_THEME) applyHudTheme(getStoredTheme());
});

/* Roving tabindex fallback for toolbar when native focusgroup is unsupported */
const toolbar = document.querySelector('[role="toolbar"]');
if (toolbar && !("focusGroup" in HTMLElement.prototype)) {
  const getItems = () => [...toolbar.querySelectorAll("button")];
  getItems().forEach((b, i) => { b.tabIndex = i === 0 ? 0 : -1; });
  toolbar.addEventListener("focusin", ({ target }) => {
    const items = getItems();
    if (items.includes(target)) items.forEach((b) => { b.tabIndex = b === target ? 0 : -1; });
  });
  toolbar.addEventListener("keydown", (ev) => {
    const items = getItems();
    const cur = items.indexOf(document.activeElement);
    if (cur < 0) return;
    let nextIdx = null;
    if (ev.key === "ArrowRight") nextIdx = (cur + 1) % items.length;
    else if (ev.key === "ArrowLeft") nextIdx = (cur - 1 + items.length) % items.length;
    else if (ev.key === "Home") nextIdx = 0;
    else if (ev.key === "End") nextIdx = items.length - 1;
    if (nextIdx !== null) {
      ev.preventDefault();
      items[nextIdx].focus();
    }
  });
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (!res.ok) {
    let errText = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body.error) errText = body.error;
    } catch (_) {}
    throw new Error(errText);
  }
  return res.json();
}

function updateContextHint() {
  if (!els.ctrlContextHint) return;
  if (state.focusedNote) {
    els.ctrlContextHint.textContent = "Focused: E Edit · P Pin · F Front · Del Delete · ←/→ Step";
  } else if (state.room?.moveMode) {
    els.ctrlContextHint.textContent = "Move Mode: Drag any sticky anywhere · M Orbit";
  } else {
    els.ctrlContextHint.textContent = "Click sticky to zoom · Shift+Drag to move note";
  }
}

function setHudVisible(visible) {
  document.body.classList.toggle("hud-visible", Boolean(visible));
  if (visible) updateContextHint();
}

function updateFocusStrip(note) {
  state.focusedNote = note;
  if (!note) {
    els.focusStrip.hidden = true;
    updateContextHint();
    return;
  }
  els.focusTag.textContent = (note.tag || "Keynote").toUpperCase();
  els.focusTitle.textContent = note.title;
  els.focusPinBtn.textContent = note.pinned ? "Unpin" : "Pin";
  els.focusStrip.hidden = false;
  updateContextHint();
}

function syncEffectsControls() {
  if (!state.room) return;
  const fx = state.room.effects;
  els.windSlider.value = String(fx.wind);
  els.windOut.textContent = `${fx.wind}%`;
  els.roomLightSlider.value = String(fx.roomLight);
  els.roomLightOut.textContent = `${fx.roomLight}%`;
  els.warmLampSlider.value = String(fx.warmLamp);
  els.warmLampOut.textContent = `${fx.warmLamp}%`;
  els.focusSpotChk.checked = fx.focusLight;
  els.dustChk.checked = fx.dustMotes;

  els.windToggleBtn.setAttribute("aria-pressed", String(fx.wind > 0));
  els.focusLightBtn.setAttribute("aria-pressed", String(fx.focusLight));
  els.roomFinishBtn.textContent = fx.roomFinish === "white" ? "White Box" : "Dark Studio";
  els.roomFinishBtn.setAttribute("aria-pressed", String(fx.roomFinish === "dark"));

  document.querySelectorAll(".seg-btn[data-finish]").forEach((btn) => {
    const match = btn.dataset.finish === fx.roomFinish;
    btn.classList.toggle("active", match);
    btn.setAttribute("aria-pressed", String(match));
  });
}

function renderDrawer() {
  if (!state.board) return;
  const q = els.searchInput.value.trim().toLowerCase();
  const filtered = state.board.notes.filter((n) => {
    if (!q) return true;
    return `${n.title} ${n.tag} ${n.bullets.join(" ")}`.toLowerCase().includes(q);
  });

  const nodes = filtered.map((note) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "drawer-item";

    const top = document.createElement("div");
    top.className = "drawer-item-top";
    const leftMeta = document.createElement("span");
    leftMeta.textContent = `${note.pinned ? "📌 " : ""}${note.tag} · ${note.panel.toUpperCase()} PANEL`;
    const colorTag = document.createElement("span");
    colorTag.textContent = note.color;
    top.append(leftMeta, colorTag);

    const title = document.createElement("div");
    title.className = "drawer-item-title";
    title.textContent = note.title;

    const prev = document.createElement("p");
    prev.className = "drawer-item-preview";
    prev.textContent = note.bullets[0] || "Empty note";

    btn.append(top, title, prev);
    btn.addEventListener("click", () => {
      els.notesDrawer.hidePopover?.();
      state.room?.zoomToNote(note.id);
    });
    li.appendChild(btn);
    return li;
  });

  if (!nodes.length) {
    const empty = document.createElement("li");
    empty.className = "drawer-hint";
    empty.textContent = "No matching sticky notes.";
    els.drawerList.replaceChildren(empty);
    return;
  }
  els.drawerList.replaceChildren(...nodes);
}

function applyBoard(board) {
  state.board = board;
  const stamp = board.updatedAt ? board.updatedAt.replace("T", " ").slice(0, 16) : "now";
  const scopeTag = board.scope ? ` · scope: ${board.scope}` : "";
  els.boardMeta.textContent = `${board.notes.length} stickies${scopeTag} (${stamp})`;
  renderDrawer();
  state.room?.setBoard(board);
  if (state.focusedNote) {
    const updatedFocus = board.notes.find((n) => n.id === state.focusedNote.id) || null;
    updateFocusStrip(updatedFocus);
  }
}

async function loadBoard() {
  try {
    const data = await api("/api/board");
    try { localStorage.setItem(STORAGE_KEY_CACHE, JSON.stringify(data)); } catch (_) {}
    applyBoard(data);
  } catch (err) {
    try {
      const cached = localStorage.getItem(STORAGE_KEY_CACHE);
      if (cached) applyBoard(JSON.parse(cached));
    } catch (_) {}
    announce(`Loaded offline cache: ${err.message}`);
  }
}

function renderSquad(data) {
  if (!data?.agents || !els.squadDots || !els.squadList) return;
  const chips = data.agents.map((ag) => {
    const chip = document.createElement("span");
    chip.className = "squad-chip";
    chip.title = `${ag.name}: ${ag.state} (${ag.threadTitle})`;
    const dot = document.createElement("span");
    dot.className = `status-dot${ag.state === "RUNNING" ? " is-running" : ""}`;
    const label = document.createElement("span");
    label.textContent = ag.short;
    chip.append(dot, label);
    return chip;
  });
  els.squadDots.replaceChildren(...chips);

  if (els.squadMetaHint) {
    els.squadMetaHint.textContent = `${data.conversationCount} active threads · source: ${data.source} · CLI Agent View`;
  }

  const cards = data.agents.map((ag) => {
    const li = document.createElement("li");
    li.className = "squad-card";

    const head = document.createElement("div");
    head.className = "squad-card-head";
    const nameWrap = document.createElement("div");
    nameWrap.className = "squad-card-name";
    const dot = document.createElement("span");
    dot.className = `status-dot${ag.state === "RUNNING" ? " is-running" : ""}`;
    const nameTxt = document.createElement("span");
    nameTxt.textContent = `${ag.name}`;
    nameWrap.append(dot, nameTxt);

    const statePill = document.createElement("span");
    statePill.className = `squad-state-pill${ag.state === "RUNNING" ? " is-running" : ""}`;
    statePill.textContent = ag.state;
    head.append(nameWrap, statePill);

    const roleP = document.createElement("p");
    roleP.className = "squad-card-meta";
    roleP.textContent = `${ag.role} · Thread: ${ag.threadTitle}`;

    const summaryP = document.createElement("p");
    summaryP.className = "squad-card-meta";
    summaryP.textContent = ag.summary || `Ready in ${ag.workspace}`;

    const foot = document.createElement("div");
    foot.className = "squad-card-foot";
    const wsSpan = document.createElement("span");
    wsSpan.textContent = ag.workspace;
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "pill-btn";
    copyBtn.textContent = "Copy CLI";
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(ag.launchCmd);
        announce(`Copied ${ag.name} launch command`);
      } catch (_) {
        announce(ag.launchCmd);
      }
    });
    foot.append(wsSpan, copyBtn);

    li.append(head, roleP, summaryP, foot);
    return li;
  });
  els.squadList.replaceChildren(...cards);
}

let lastHubCommand = "agy agentview";

async function loadSquad() {
  try {
    const data = await api("/api/squad");
    if (data?.hubCommand) lastHubCommand = data.hubCommand;
    renderSquad(data);
  } catch (_) {}
}

function stepFocusedNote(delta) {
  if (!state.board?.notes.length) return;
  const list = state.board.notes;
  const curIdx = state.focusedNote ? list.findIndex((n) => n.id === state.focusedNote.id) : -1;
  const nextIdx = curIdx < 0 ? 0 : (curIdx + delta + list.length) % list.length;
  state.room?.zoomToNote(list[nextIdx].id);
}

function openNewDialog(panel = "right") {
  state.editingId = null;
  els.noteDialogTitle.textContent = "New Sticky Note";
  els.noteTitleInput.value = "";
  els.notePanelSelect.value = panel;
  els.noteTagInput.value = "Custom";
  els.noteBulletsInput.value = "";
  els.notePinnedInput.checked = false;
  const yellow = els.noteForm.querySelector('input[name="color"][value="yellow"]');
  if (yellow) yellow.checked = true;
  els.noteDialog.showModal();
}

function openEditDialog(note) {
  state.editingId = note.id;
  els.noteDialogTitle.textContent = `Edit: ${note.title}`;
  els.noteTitleInput.value = note.title;
  els.notePanelSelect.value = note.panel;
  els.noteTagInput.value = note.tag;
  els.noteBulletsInput.value = note.bullets.join("\n");
  els.notePinnedInput.checked = Boolean(note.pinned);
  const radio = els.noteForm.querySelector(`input[name="color"][value="${note.color}"]`);
  if (radio) radio.checked = true;
  els.noteDialog.showModal();
}

function openDeleteDialog(note) {
  state.pendingDeleteId = note.id;
  els.confirmMessage.textContent = `Remove "${note.title}" from the 3D wall and Notice Board.canvas?`;
  els.confirmDialog.showModal();
}

async function saveFromDialog() {
  const title = els.noteTitleInput.value.trim();
  if (!title) return;
  const color = els.noteForm.querySelector('input[name="color"]:checked')?.value || "yellow";
  const bullets = els.noteBulletsInput.value
    .split("\n")
    .map((line) => line.replace(/^[-*•\s]+/, "").trim())
    .filter(Boolean);

  const payload = {
    title,
    panel: els.notePanelSelect.value,
    tag: els.noteTagInput.value.trim() || "Custom",
    color,
    bullets,
    pinned: els.notePinnedInput.checked,
  };

  if (state.editingId) {
    const resp = await api(`/api/notes/${encodeURIComponent(state.editingId)}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    applyBoard(resp.board);
    state.room?.zoomToNote(resp.note.id);
    announce(`Updated "${title}"`);
  } else {
    const resp = await api("/api/notes", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    applyBoard(resp.board);
    state.room?.zoomToNote(resp.note.id);
    announce(`Pinned "${title}"`);
  }
}

/* Initialize 3D Empty White Box Room */
try {
  state.room = new NoticeBoardRoom(els.roomCanvas, {
    onFocusChange: (note) => updateFocusStrip(note),
    onEditRequest: (note) => openEditDialog(note),
    onNoteMoved: async (note, x, y) => {
      try {
        const resp = await api(`/api/notes/${encodeURIComponent(note.id)}`, {
          method: "PUT",
          body: JSON.stringify({ x, y, bringFront: true, markCustom: false }),
        });
        applyBoard(resp.board);
        announce(`Placed "${note.title}"`);
      } catch (err) {
        announce(`Move failed: ${err.message}`);
      }
    },
  });
  window.__societyRoom = state.room;
  syncEffectsControls();
} catch (err) {
  els.webglFallback.hidden = false;
  announce(`3D renderer unavailable: ${err.message}`);
}

/* Wire Toolbar, Focus Strip, FX Sliders, Modals & Shortcuts */
els.newNoteBtn.addEventListener("click", () => openNewDialog("right"));
els.moveModeBtn.addEventListener("click", () => {
  if (!state.room) return;
  const next = !state.room.moveMode;
  state.room.setMoveMode(next);
  els.moveModeBtn.setAttribute("aria-pressed", String(next));
  announce(next ? "Move mode on — drag any note anywhere" : "Orbit camera mode");
});
els.zoomOutBtn.addEventListener("click", () => state.room?.zoomOut());
els.zoomOutStripBtn.addEventListener("click", () => state.room?.zoomOut());
els.prevNoteBtn.addEventListener("click", () => stepFocusedNote(-1));
els.nextNoteBtn.addEventListener("click", () => stepFocusedNote(1));
els.helpBtn.addEventListener("click", () => els.helpDialog.showModal());
els.closeHelpBtn.addEventListener("click", () => els.helpDialog.close("close"));
els.closeNoteDialogBtn.addEventListener("click", () => els.noteDialog.close("cancel"));
els.searchInput.addEventListener("input", renderDrawer);
els.themeBtn.addEventListener("click", cycleHudTheme);

els.syncBtn.addEventListener("click", async () => {
  els.syncBtn.disabled = true;
  try {
    const resp = await api("/api/sync", { method: "POST" });
    applyBoard(resp);
    announce("Collected workspace notes & rules onto 3D wall");
  } catch (err) {
    announce(`Sync failed: ${err.message}`);
  } finally {
    els.syncBtn.disabled = false;
  }
});

els.focusEditBtn.addEventListener("click", () => {
  if (state.focusedNote) openEditDialog(state.focusedNote);
});

els.focusPinBtn.addEventListener("click", async () => {
  if (!state.focusedNote) return;
  const resp = await api(`/api/notes/${encodeURIComponent(state.focusedNote.id)}`, {
    method: "PUT",
    body: JSON.stringify({ pinned: !state.focusedNote.pinned, markCustom: false }),
  });
  applyBoard(resp.board);
  state.room?.zoomToNote(resp.note.id);
  announce(`${resp.note.title} ${resp.note.pinned ? "pinned" : "unpinned"}`);
});

els.focusFrontBtn.addEventListener("click", async () => {
  if (!state.focusedNote) return;
  const resp = await api(`/api/notes/${encodeURIComponent(state.focusedNote.id)}`, {
    method: "PUT",
    body: JSON.stringify({ bringFront: true, markCustom: false }),
  });
  applyBoard(resp.board);
  state.room?.zoomToNote(resp.note.id);
  announce(`Brought "${resp.note.title}" to front`);
});

els.focusDeleteBtn.addEventListener("click", () => {
  if (state.focusedNote) openDeleteDialog(state.focusedNote);
});

els.windToggleBtn.addEventListener("click", () => {
  if (!state.room) return;
  const nextWind = state.room.effects.wind > 0 ? 0 : 48;
  state.room.setEffects({ wind: nextWind });
  syncEffectsControls();
  announce(nextWind > 0 ? "Wind breeze on" : "Wind breeze off");
});

els.focusLightBtn.addEventListener("click", () => {
  if (!state.room) return;
  const next = !state.room.effects.focusLight;
  state.room.setEffects({ focusLight: next });
  syncEffectsControls();
  announce(next ? "Focus spotlight on" : "Focus spotlight off");
});

els.roomFinishBtn.addEventListener("click", () => {
  if (!state.room) return;
  const next = state.room.effects.roomFinish === "white" ? "dark" : "white";
  state.room.setEffects({ roomFinish: next });
  syncEffectsControls();
  announce(next === "white" ? "Empty White Box Room" : "Dark Focus Studio");
});

els.windSlider.addEventListener("input", () => {
  state.room?.setEffects({ wind: Number(els.windSlider.value) });
  syncEffectsControls();
});
els.roomLightSlider.addEventListener("input", () => {
  state.room?.setEffects({ roomLight: Number(els.roomLightSlider.value) });
  syncEffectsControls();
});
els.warmLampSlider.addEventListener("input", () => {
  state.room?.setEffects({ warmLamp: Number(els.warmLampSlider.value) });
  syncEffectsControls();
});
els.focusSpotChk.addEventListener("change", () => {
  state.room?.setEffects({ focusLight: els.focusSpotChk.checked });
  syncEffectsControls();
});
els.dustChk.addEventListener("change", () => {
  state.room?.setEffects({ dustMotes: els.dustChk.checked });
  syncEffectsControls();
});
document.querySelectorAll(".seg-btn[data-finish]").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.room?.setEffects({ roomFinish: btn.dataset.finish });
    syncEffectsControls();
  });
});

els.noteDialog.addEventListener("close", async () => {
  const action = els.noteDialog.returnValue;
  els.noteDialog.returnValue = "";
  if (action === "save") {
    try {
      await saveFromDialog();
    } catch (err) {
      announce(`Save failed: ${err.message}`);
    }
  }
});

els.confirmDialog.addEventListener("close", async () => {
  const action = els.confirmDialog.returnValue;
  els.confirmDialog.returnValue = "";
  const id = state.pendingDeleteId;
  state.pendingDeleteId = null;
  if (action === "delete" && id) {
    try {
      const resp = await api(`/api/notes/${encodeURIComponent(id)}`, { method: "DELETE" });
      updateFocusStrip(null);
      applyBoard(resp.board);
      state.room?.zoomOut();
      announce("Removed sticky note");
    } catch (err) {
      announce(`Delete failed: ${err.message}`);
    }
  }
});

document.addEventListener("keydown", (ev) => {
  if (ev.key === "Control") {
    setHudVisible(true);
    return;
  }

  if (document.querySelector("dialog[open]")) return;
  const inInput = ev.target.closest("input, textarea, select");
  if (inInput) return;

  // Cmd/Ctrl+K opens searchable Notes Index cleanly
  if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "k") {
    ev.preventDefault();
    els.notesDrawer.showPopover?.();
    els.searchInput.focus();
    return;
  }

  // Keep Ctrl/Meta/Alt browser shortcuts untouched while Ctrl is held for HUD peek
  if (ev.ctrlKey || ev.metaKey || ev.altKey) return;

  if (ev.key === "Escape" || ev.key === "0") {
    if (state.focusedNote) {
      ev.preventDefault();
      state.room?.zoomOut();
    }
  } else if (ev.key === "ArrowLeft" && state.focusedNote) {
    ev.preventDefault();
    stepFocusedNote(-1);
  } else if (ev.key === "ArrowRight" && state.focusedNote) {
    ev.preventDefault();
    stepFocusedNote(1);
  } else if (ev.key.toLowerCase() === "e" && state.focusedNote) {
    ev.preventDefault();
    openEditDialog(state.focusedNote);
  } else if (ev.key.toLowerCase() === "p" && state.focusedNote) {
    ev.preventDefault();
    els.focusPinBtn.click();
  } else if (ev.key.toLowerCase() === "f" && state.focusedNote) {
    ev.preventDefault();
    els.focusFrontBtn.click();
  } else if ((ev.key === "Delete" || ev.key === "Backspace") && state.focusedNote) {
    ev.preventDefault();
    els.focusDeleteBtn.click();
  } else if (ev.key === "/") {
    ev.preventDefault();
    els.notesDrawer.showPopover?.();
    els.searchInput.focus();
  } else if (ev.key.toLowerCase() === "n") {
    ev.preventDefault();
    openNewDialog("right");
  } else if (ev.key.toLowerCase() === "m") {
    ev.preventDefault();
    els.moveModeBtn.click();
    updateContextHint();
  } else if (ev.key.toLowerCase() === "w") {
    ev.preventDefault();
    els.windToggleBtn.click();
  } else if (ev.key.toLowerCase() === "l") {
    ev.preventDefault();
    els.focusLightBtn.click();
  } else if (ev.key.toLowerCase() === "b") {
    ev.preventDefault();
    els.roomFinishBtn.click();
  } else if (ev.key.toLowerCase() === "a") {
    ev.preventDefault();
    if (els.squadDrawer?.matches(":popover-open")) {
      els.squadDrawer.hidePopover?.();
    } else {
      loadSquad();
      els.squadDrawer?.showPopover?.();
    }
  } else if (ev.key === "?") {
    ev.preventDefault();
    els.helpDialog.showModal();
  }
});

document.addEventListener("keyup", (ev) => {
  if (ev.key === "Control" || !ev.ctrlKey) {
    setHudVisible(false);
  }
});

window.addEventListener("blur", () => setHudVisible(false));
document.addEventListener("visibilitychange", () => {
  if (document.hidden) setHudVisible(false);
});

els.copyHubCmdBtn?.addEventListener("click", async () => {
  const cmd = lastHubCommand || "agy agentview";
  try {
    await navigator.clipboard.writeText(cmd);
    announce(`Copied ${cmd}`);
  } catch (_) {
    announce(cmd);
  }
});
els.refreshSquadBtn?.addEventListener("click", () => {
  loadSquad();
  announce("Refreshed agent squad status");
});

applyHudTheme(getStoredTheme());
loadBoard();
loadSquad();
window.setInterval(() => {
  if (!document.hidden) loadSquad();
}, 12000);
if (!window.matchMedia("(hover: none) and (pointer: coarse)").matches) {
  announce("Hold Ctrl for HUD & shortcuts");
}

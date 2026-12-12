"use strict";

const byId = (id) => document.getElementById(id);
const screen = byId("screen");
const video = byId("video");
const consoleView = byId("console");
const pasteDialog = byId("paste-dialog");
const copyDialog = byId("copy-dialog");
const keys = new Map();
const modifiers = new Map([
  ["ControlLeft", 1], ["ShiftLeft", 2], ["AltLeft", 4], ["MetaLeft", 8],
  ["ControlRight", 16], ["ShiftRight", 32], ["AltRight", 64], ["MetaRight", 128],
]);
const usages = new Map();
for (let i = 0; i < 26; i++) usages.set(`Key${String.fromCharCode(65 + i)}`, 4 + i);
for (let i = 1; i <= 9; i++) usages.set(`Digit${i}`, 29 + i);
usages.set("Digit0", 39);
[
  "Enter", "Escape", "Backspace", "Tab", "Space", "Minus", "Equal", "BracketLeft",
  "BracketRight", "Backslash", "IntlHash", "Semicolon", "Quote", "Backquote", "Comma",
  "Period", "Slash", "CapsLock",
].forEach((key, i) => usages.set(key, 40 + i));
for (let i = 1; i <= 12; i++) usages.set(`F${i}`, 57 + i);
[
  "PrintScreen", "ScrollLock", "Pause", "Insert", "Home", "PageUp", "Delete", "End",
  "PageDown", "ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp", "NumLock", "NumpadDivide",
  "NumpadMultiply", "NumpadSubtract", "NumpadAdd", "NumpadEnter", "Numpad1", "Numpad2",
  "Numpad3", "Numpad4", "Numpad5", "Numpad6", "Numpad7", "Numpad8", "Numpad9", "Numpad0",
  "NumpadDecimal", "IntlBackslash", "ContextMenu",
].forEach((key, i) => usages.set(key, 70 + i));

let ws;
let active = false;
let mouse = { x: 2048, y: 2048, buttons: 0 };
let pendingMove = null;
let moveInFlight = false;
let stopping = false;
let pasting = false;
let keyboardLocked = false;
let lockGeneration = 0;
let lockingKeyboard = false;

function message(text) { byId("message").textContent = text; }

function send(data) {
  if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(data));
}

function resetLocal() {
  keys.clear();
  mouse.buttons = 0;
  pendingMove = null;
}

function updateButtons() {
  document.querySelectorAll("[data-key], #cad, #special, #shortcut, #paste, #type-text").forEach((button) => {
    button.disabled = !active || pasting;
  });
  byId("release").disabled = !active;
  byId("release").textContent = pasting ? "Stop paste" : "Release keys";
  byId("copy").disabled = pasting;
}

function keyboardStatus() {
  const status = byId("keyboard-status");
  status.textContent = !active ? "Keyboard capture off" : keyboardLocked
    ? "Keyboard locked to target · Ctrl + Alt + Shift releases control"
    : "Browser shortcuts may still apply · use Fullscreen or Send Ctrl+W";
  status.classList.toggle("warning", active && !keyboardLocked);
}

function unlockKeyboard() {
  lockGeneration += 1;
  navigator.keyboard?.unlock?.();
  keyboardLocked = false;
  keyboardStatus();
}

async function lockKeyboard() {
  if (lockingKeyboard || keyboardLocked || !active || !document.hasFocus() || document.activeElement !== screen
      || document.fullscreenElement !== consoleView || pasteDialog.open || copyDialog.open) return;
  if (!navigator.keyboard?.lock) { keyboardStatus(); return; }
  lockingKeyboard = true;
  const generation = ++lockGeneration;
  try {
    await navigator.keyboard.lock();
    if (generation !== lockGeneration || !active || document.fullscreenElement !== consoleView) {
      navigator.keyboard.unlock();
      return;
    }
    keyboardLocked = true;
    keyboardStatus();
  } catch {
    keyboardLocked = false;
    keyboardStatus();
  } finally {
    lockingKeyboard = false;
  }
}

function setControl(enabled) {
  active = enabled;
  resetLocal();
  moveInFlight = false;
  byId("control").textContent = enabled ? "Disable control" : "Enable control";
  byId("control").classList.toggle("active", enabled);
  screen.classList.toggle("controlling", enabled);
  if (!enabled) { pasting = false; unlockKeyboard(); }
  updateButtons();
  keyboardStatus();
  if (enabled) {
    screen.focus();
    lockKeyboard();
    message("Control enabled. Click the video to focus the target. Ctrl + Alt + Shift releases control.");
  } else {
    message("Enable control, then click the video to use the target keyboard and mouse.");
  }
}

function release() {
  resetLocal();
  if (active) send({ type: "release" });
}

function relinquish() {
  if (active) send({ type: "yield" });
  setControl(false);
}

function keyboard(event) {
  let mask = 0;
  const pressed = [];
  for (const [code, usage] of keys) {
    if (modifiers.has(code)) mask |= modifiers.get(code);
    else pressed.push(usage);
  }
  if (event.ctrlKey && !(mask & 17)) mask |= 1;
  if (event.shiftKey && !(mask & 34)) mask |= 2;
  if (event.altKey && !(mask & 68)) mask |= 4;
  if (event.metaKey && !(mask & 136)) mask |= 8;
  send({ type: "keyboard", modifiers: mask, keys: pressed.slice(0, 6) });
}

function connect() {
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.onopen = () => { byId("connection").textContent = "Connected"; };
  ws.onmessage = (event) => {
    const data = JSON.parse(event.data);
    if (data.type === "control") setControl(data.active);
    if (data.type === "error") {
      if (active) relinquish();
      message(data.message);
    }
    if (data.type === "ack" && data.command === "mouse") moveInFlight = false;
    if (data.type === "paste") {
      pasting = data.state === "started" || data.state === "progress";
      updateButtons();
      if (pasting) message(`Typing text: ${data.completed}/${data.total}. Stop paste or Ctrl + Alt + Shift cancels.`);
      else if (data.state === "error") message(`Paste stopped: ${data.message}`);
      else message(`Paste ${data.state}: ${data.completed}/${data.total} characters typed.`);
    }
  };
  ws.onclose = () => {
    setControl(false);
    moveInFlight = false;
    byId("connection").textContent = "Reconnecting…";
    if (!stopping) setTimeout(connect, 2000);
  };
}

byId("control").onclick = () => { if (active) relinquish(); else send({ type: "claim" }); };
byId("release").onclick = () => { release(); screen.focus(); };

function remoteKeyboard(event) {
  if (!active || pasteDialog.open || copyDialog.open) return false;
  if (event.target.closest?.("input, textarea, select, [contenteditable]")) return false;
  return screen.contains(event.target) || event.ctrlKey || event.altKey || event.metaKey;
}

document.addEventListener("keydown", (event) => {
  if (active && event.ctrlKey && event.altKey && event.shiftKey) {
    event.preventDefault();
    relinquish();
    return;
  }
  if (!remoteKeyboard(event)) return;
  // Let the native paste event supply clipboard text, including on plain HTTP.
  if (!pasting && event.code === "KeyV" && (event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey) {
    screen.focus();
    release();
    return;
  }
  event.preventDefault();
  event.stopPropagation();
  if (pasting) return;
  if (event.repeat || (!usages.has(event.code) && !modifiers.has(event.code))) return;
  keys.set(event.code, usages.get(event.code));
  keyboard(event);
}, true);
document.addEventListener("keyup", (event) => {
  if (!remoteKeyboard(event)) return;
  event.preventDefault();
  event.stopPropagation();
  if (pasting) return;
  keys.delete(event.code);
  keyboard(event);
}, true);
document.addEventListener("paste", (event) => {
  if (!remoteKeyboard(event) || pasting) return;
  event.preventDefault();
  openPaste(event.clipboardData.getData("text/plain"));
});
screen.addEventListener("blur", release);
screen.addEventListener("focus", lockKeyboard);
window.addEventListener("blur", () => { release(); unlockKeyboard(); });
window.addEventListener("focus", lockKeyboard);
document.addEventListener("visibilitychange", () => { if (document.hidden) relinquish(); });
window.addEventListener("pagehide", () => { stopping = true; relinquish(); ws?.close(); });
window.addEventListener("beforeunload", (event) => {
  if (active) { event.preventDefault(); event.returnValue = ""; }
});

// The image rectangle excludes any fullscreen letterboxing.
function updateMouse(event) {
  const rect = video.getBoundingClientRect();
  mouse.x = Math.round(Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)) * 4095);
  mouse.y = Math.round(Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height)) * 4095);
  mouse.buttons = event.buttons & 7;
}

screen.addEventListener("pointermove", (event) => {
  if (!active || pasting) return;
  updateMouse(event);
  pendingMove = { type: "mouse", ...mouse };
});
screen.addEventListener("pointerdown", (event) => {
  if (!active || pasting) return;
  event.preventDefault();
  screen.focus();
  screen.setPointerCapture(event.pointerId);
  updateMouse(event);
  pendingMove = null;
  send({ type: "mouse", ...mouse });
});
screen.addEventListener("pointerup", (event) => {
  if (!active || pasting) return;
  updateMouse(event);
  pendingMove = null;
  send({ type: "mouse", ...mouse });
  if (screen.hasPointerCapture(event.pointerId)) screen.releasePointerCapture(event.pointerId);
});
screen.addEventListener("pointercancel", release);
screen.addEventListener("contextmenu", (event) => { if (active) event.preventDefault(); });
screen.addEventListener("dragstart", (event) => event.preventDefault());
screen.addEventListener("wheel", (event) => {
  if (!active || pasting) return;
  event.preventDefault();
  updateMouse(event);
  send({ type: "mouse", ...mouse, wheel: event.deltaY > 0 ? -1 : 1 });
}, { passive: false });

// Coalesce motion and wait for acknowledgements; 9600 baud needs about 25 ms/report.
setInterval(() => {
  if (active && !pasting && pendingMove && !moveInFlight) {
    send(pendingMove);
    pendingMove = null;
    moveInFlight = true;
  }
}, 40);
setInterval(() => { if (active) send({ type: "ping" }); }, 1000);

function tap(code, mask = 0) {
  if (!active || pasting) return;
  resetLocal();
  send({ type: "keyboard", modifiers: mask, keys: [usages.get(code)] });
  send({ type: "keyboard", modifiers: 0, keys: [] });
  screen.focus();
}
document.querySelectorAll("[data-key]").forEach((button) => {
  button.onclick = () => tap(button.dataset.key, Number(button.dataset.modifiers || 0));
});
byId("special").onchange = (event) => {
  if (event.target.value) tap(event.target.value);
  event.target.value = "";
};
byId("shortcut").onchange = (event) => {
  if (event.target.value) {
    const [mask, code] = event.target.value.split(":");
    tap(code, Number(mask));
  }
  event.target.value = "";
};
byId("cad").onclick = () => {
  if (confirm("Send Ctrl + Alt + Del to the target? On a Linux text console this may reboot it.")) tap("Delete", 5);
};
byId("fullscreen").onclick = async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await consoleView.requestFullscreen();
    screen.focus();
    await lockKeyboard();
  } catch (error) { message(`Fullscreen is unavailable: ${error.message}`); }
};
document.addEventListener("fullscreenchange", () => {
  byId("fullscreen").textContent = document.fullscreenElement ? "Exit fullscreen" : "Fullscreen";
  if (!document.fullscreenElement) unlockKeyboard();
});

async function refreshStatus() {
  try {
    const response = await fetch("/api/status");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const status = await response.json();
    const source = status.video.source || {};
    const dimensions = source.resolution ? `${source.resolution.width}×${source.resolution.height}` : "";
    byId("hardware").textContent = `${source.online ? "HDMI capture online" : "HDMI capture offline"} ${dimensions} · CH9329 ${status.hid.connected ? (status.hid.usb_connected ? "USB connected" : "target USB disconnected") : "UART disconnected"}`;
    const badPower = status.power.undervoltage || status.power.throttled;
    byId("power").textContent = badPower ? "Pi power: undervoltage or throttling detected" : "Pi power: normal";
    byId("power").classList.toggle("warning", Boolean(badPower));
  } catch (error) {
    byId("hardware").textContent = `Status unavailable: ${error.message}`;
  }
}
video.addEventListener("error", () => { setTimeout(() => { video.src = `/stream?retry=${Date.now()}`; }, 3000); });
setControl(false);
connect();
refreshStatus();
setInterval(refreshStatus, 3000);

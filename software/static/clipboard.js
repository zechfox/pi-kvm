"use strict";

function openPaste(text = "") {
  release();
  unlockKeyboard();
  byId("paste-text").value = text;
  byId("paste-status").textContent = "Clipboard text is typed as keystrokes; review it before sending.";
  pasteDialog.showModal();
  byId("paste-text").focus();
}

byId("paste").onclick = () => openPaste();
byId("read-clipboard").onclick = async () => {
  try {
    if (!navigator.clipboard?.readText) throw new Error("Paste into the text box with Ctrl+V or Command+V.");
    byId("paste-text").value = await navigator.clipboard.readText();
    byId("paste-status").textContent = "Review the text, then choose Type text.";
  } catch {
    byId("paste-status").textContent = "Paste into the text box with Ctrl+V or Command+V. Automatic clipboard access needs HTTPS or localhost and browser permission.";
  }
  byId("paste-text").focus();
};

byId("type-text").onclick = () => {
  const text = byId("paste-text").value;
  const unsupported = text.match(/[^\t\n\r\x20-\x7e]/u);
  if (!text || text.length > 4096 || unsupported) {
    byId("paste-status").textContent = unsupported
      ? "Use English letters, numbers, US keyboard symbols, tabs and newlines. Other characters cannot be typed by this keyboard."
      : "Enter between 1 and 4,096 characters.";
    return;
  }
  if (!active || pasting) return;
  resetLocal();
  pasting = true;
  updateButtons();
  pasteDialog.close();
  screen.focus();
  message("Starting paste… Stop paste or Ctrl + Alt + Shift cancels.");
  send({ type: "paste", text });
};

document.querySelectorAll("[data-close]").forEach((button) => {
  button.onclick = () => byId(button.dataset.close).close();
});
for (const dialog of [pasteDialog, copyDialog]) {
  dialog.addEventListener("close", () => { if (active) screen.focus(); });
}

const copyCanvas = byId("copy-image");
const copyContext = copyCanvas.getContext("2d");
let copySnapshot = null;
let copySelection = null;
let selectionStart = null;
let snapshotGeneration = 0;
let recognition = null;

function drawSelection() {
  if (!copySnapshot) return;
  copyContext.drawImage(copySnapshot, 0, 0);
  if (!copySelection) return;
  const { x, y, width, height } = copySelection;
  copyContext.fillStyle = "rgba(70, 150, 255, 0.15)";
  copyContext.fillRect(x, y, width, height);
  copyContext.strokeStyle = "#6ab8ff";
  copyContext.lineWidth = Math.max(2, copyCanvas.width / copyCanvas.getBoundingClientRect().width * 2);
  copyContext.strokeRect(x, y, width, height);
}

async function refreshCopy() {
  const generation = ++snapshotGeneration;
  byId("copy-status").textContent = "Loading snapshot…";
  byId("recognize").disabled = true;
  copySnapshot?.close();
  copySnapshot = null;
  copySelection = null;
  try {
    const response = await fetch("/snapshot");
    if (!response.ok) throw new Error("The video snapshot is unavailable.");
    const snapshot = await createImageBitmap(await response.blob());
    if (generation !== snapshotGeneration || !copyDialog.open) { snapshot.close(); return; }
    copySnapshot = snapshot;
    copyCanvas.width = snapshot.width;
    copyCanvas.height = snapshot.height;
    drawSelection();
    byId("recognize").disabled = false;
    byId("copy-status").textContent = "Drag to select text, or read the entire snapshot.";
  } catch (error) {
    if (generation === snapshotGeneration) byId("copy-status").textContent = error.message;
  }
}

byId("copy").onclick = () => {
  release();
  unlockKeyboard();
  byId("copy-text").value = "";
  copyDialog.showModal();
  refreshCopy();
};
byId("refresh-copy").onclick = refreshCopy;
copyDialog.addEventListener("close", () => {
  snapshotGeneration += 1;
  recognition?.abort();
  copySnapshot?.close();
  copySnapshot = null;
  selectionStart = null;
});

function imagePoint(event) {
  const rect = copyCanvas.getBoundingClientRect();
  return {
    x: Math.round(Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)) * copyCanvas.width),
    y: Math.round(Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height)) * copyCanvas.height),
  };
}
copyCanvas.addEventListener("pointerdown", (event) => {
  if (!copySnapshot || recognition) return;
  event.preventDefault();
  copyCanvas.setPointerCapture(event.pointerId);
  selectionStart = imagePoint(event);
  copySelection = null;
  drawSelection();
});
copyCanvas.addEventListener("pointermove", (event) => {
  if (!selectionStart) return;
  const point = imagePoint(event);
  copySelection = {
    x: Math.min(point.x, selectionStart.x), y: Math.min(point.y, selectionStart.y),
    width: Math.abs(point.x - selectionStart.x), height: Math.abs(point.y - selectionStart.y),
  };
  drawSelection();
});
function finishSelection(event) {
  selectionStart = null;
  if (copyCanvas.hasPointerCapture(event.pointerId)) copyCanvas.releasePointerCapture(event.pointerId);
  if (copySelection && (copySelection.width < 2 || copySelection.height < 2)) copySelection = null;
  drawSelection();
}
copyCanvas.addEventListener("pointerup", finishSelection);
copyCanvas.addEventListener("pointercancel", finishSelection);

byId("recognize").onclick = async () => {
  if (!copySnapshot || recognition) return;
  recognition = new AbortController();
  byId("recognize").disabled = true;
  byId("refresh-copy").disabled = true;
  byId("copy-status").textContent = "Reading text…";
  try {
    const { x, y, width, height } = copySelection || { x: 0, y: 0, width: copySnapshot.width, height: copySnapshot.height };
    const crop = document.createElement("canvas");
    crop.width = width;
    crop.height = height;
    crop.getContext("2d").drawImage(copySnapshot, x, y, width, height, 0, 0, width, height);
    const image = await new Promise((resolve) => crop.toBlob(resolve, "image/png"));
    if (!image) throw new Error("Could not capture the selected area.");
    const response = await fetch("/api/ocr", {
      method: "POST", headers: { "Content-Type": "image/png" }, body: image, signal: recognition.signal,
    });
    if (!response.ok) throw new Error(await response.text());
    const result = await response.json();
    byId("copy-text").value = result.text;
    byId("copy-status").textContent = result.text ? "Review the text, then copy it to your clipboard." : "No text found. Try selecting a clearer area.";
  } catch (error) {
    if (error.name !== "AbortError") byId("copy-status").textContent = error.message;
  } finally {
    recognition = null;
    byId("recognize").disabled = !copySnapshot;
    byId("refresh-copy").disabled = false;
  }
};

byId("copy-clipboard").onclick = async () => {
  const text = byId("copy-text");
  if (!text.value) { byId("copy-status").textContent = "Read some text first."; return; }
  try {
    if (!navigator.clipboard?.writeText) throw new Error("Clipboard API unavailable");
    await navigator.clipboard.writeText(text.value);
    byId("copy-status").textContent = "Copied to your clipboard.";
  } catch {
    text.focus();
    text.select();
    byId("copy-status").textContent = document.execCommand("copy")
      ? "Copied to your clipboard."
      : "Text selected. Press Ctrl+C or Command+C to copy.";
  }
};

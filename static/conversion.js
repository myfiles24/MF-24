"use strict";

const form = document.querySelector(".conversion-form");
const input = form.querySelector('input[type="file"]');
const dropArea = form.querySelector("#drop-area");
const chosen = form.querySelector("#file-chosen");
const button = form.querySelector('button[type="submit"]');
const bar = form.querySelector("#progressBar");
const statusMessage = form.querySelector(".conversion-status");

function showStatus(message, percent, failed = false) {
  statusMessage.textContent = message;
  statusMessage.classList.toggle("text-danger", failed);
  bar.parentElement.hidden = failed || !message;
  bar.style.width = (percent ?? 100) + "%";
  bar.classList.toggle("progress-bar-striped", percent == null);
  bar.classList.toggle("progress-bar-animated", percent == null);
  if (percent == null) bar.removeAttribute("aria-valuenow");
  else bar.setAttribute("aria-valuenow", percent);
  bar.textContent = percent == null ? "" : percent + "%";
}

function renderFiles() {
  const files = Array.from(input.files);
  if (!button.disabled) showStatus("", 0);
  if (!input.multiple || !files.length || typeof DataTransfer !== "function") {
    chosen.textContent = files.map(file => file.name).join(", ") || "No files chosen";
    return;
  }
  const list = document.createElement("ol");
  files.forEach((file, index) => {
    const row = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = (index + 1) + ". " + file.name;
    row.append(name);
    for (const [label, symbol, offset] of [["Move up", "↑", -1], ["Move down", "↓", 1], ["Remove", "×", 0]]) {
      const target = index + offset;
      const control = document.createElement("button");
      control.type = "button";
      control.textContent = symbol;
      control.title = label;
      control.setAttribute("aria-label", label + " " + file.name);
      control.disabled = target < 0 || target >= files.length;
      control.addEventListener("click", () => {
        if (input.disabled) return;
        const transfer = new DataTransfer();
        if (offset) [files[index], files[target]] = [files[target], files[index]];
        else files.splice(index, 1);
        for (const item of files) transfer.items.add(item);
        input.files = transfer.files;
        renderFiles();
        const next = chosen.querySelectorAll("li")[Math.min(target, files.length - 1)];
        const same = next?.querySelector('button[title="' + label + '"]:enabled');
        (same || next?.querySelector("button:enabled") || input).focus();
      });
      row.append(control);
    }
    list.append(row);
  });
  chosen.replaceChildren(list);
}

input.addEventListener("change", renderFiles);

dropArea.addEventListener("dragover", event => {
  event.preventDefault();
  dropArea.classList.add("hover");
});
dropArea.addEventListener("dragleave", () => dropArea.classList.remove("hover"));
dropArea.addEventListener("drop", event => {
  event.preventDefault();
  dropArea.classList.remove("hover");
  const files = event.dataTransfer.files;
  if (!files.length || button.disabled) return;
  if (!input.multiple && files.length > 1) {
    showStatus("Drop one file at a time.", 0, true);
    return;
  }
  input.files = files;
  input.dispatchEvent(new Event("change"));
});

const layout = form.querySelector("#layout");
if (layout) {
  const orient = form.querySelector("#orientation");
  const updateLayout = () => { orient.disabled = layout.value !== "a4"; };
  layout.addEventListener("change", updateLayout);
  updateLayout();
}

const compression = form.querySelector("#compression");
const localImage = form.querySelector("#local-image");
const targetField = form.elements.target_kb;

function targetKB() {
  if (!compression || form.elements.mode.value !== "target") return 0;
  return Number(form.elements.preset.value) || targetField.valueAsNumber;
}

function updateCompression() {
  const targetMode = form.elements.mode.value === "target";
  const custom = targetMode && form.elements.preset.value === "0";
  const slider = form.elements.quality_slider;
  slider.disabled = slider.closest("label").hidden = targetMode;
  form.querySelector("#qualityValue").textContent = slider.value + "%";
  form.querySelector("#tool-detail").hidden = targetMode;
  form.querySelector("#target-options").hidden = !targetMode;
  targetField.disabled = form.querySelector("#custom-size").hidden = !custom;
  if (localImage) {
    localImage.hidden = !targetMode;
    form.querySelector(".remote").hidden = targetMode;
    document.querySelector(".notice").hidden = targetMode;
  }
  const size = input.files[0]?.size;
  const limit = targetKB() * 1000;
  let estimate = "";
  if (size && targetMode) {
    estimate = size >= 1e6 ? (size / 1e6).toFixed(2) + " MB" : (size / 1000).toFixed(2) + " KB";
    if (limit && targetField.validity.valid) {
      const reduction = (100 * (1 - limit / size)).toFixed(1);
      estimate += size <= limit ? " · Already within the limit" :
        " → " + limit / 1000 + " KB · " + Number(reduction) + "% reduction needed";
    }
  }
  form.querySelector("#estimate").textContent = estimate;
  if (!button.disabled) showStatus("", 0);
}

function download(blob, name, limit) {
  if (!blob.size || (limit && blob.size > limit)) {
    showStatus("Could not meet this size limit. Try a larger target.", 0, true);
    return;
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  const result = limit ? ` (${(blob.size / 1000).toFixed(2)} KB)` : "";
  showStatus(`Download started${result}.`, 100);
}

function setBusy(busy) {
  button.disabled = input.disabled = chosen.inert = busy;
  if (compression) compression.inert = busy;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (button.disabled) return;
  if (input.files.length < Number(form.dataset.minimum)) {
    showStatus("Select at least two PDFs to merge.", 0, true);
    return;
  }
  const size = Array.from(input.files).reduce((sum, file) => sum + file.size, 0);
  if (size > Number(form.dataset.limit) * 1024 * 1024) {
    showStatus("The selected files exceed the total upload limit.", 0, true);
    return;
  }
  const limit = targetKB() * 1000;
  if (compression && form.elements.mode.value === "target" && !(limit > 0)) {
    showStatus("Choose a target size or enter a whole number of KB.", 0, true);
    return;
  }
  if (limit && localImage) {
    const file = input.files[0];
    setBusy(true);
    showStatus("Compressing on this device…", null);
    try {
      if (typeof compressImageToTarget !== "function") {
        throw new Error("Image compression did not load. Refresh this page and try again.");
      }
      const blob = await compressImageToTarget(file, limit);
      const ext = file.name.split(".").pop().toLowerCase();
      download(blob, "MyFiles24_compressed." + ext, limit);
    } catch (error) {
      showStatus(error.message, 0, true);
    } finally {
      setBusy(false);
    }
    return;
  }
  const data = new FormData(form);
  if (limit) data.set("target_kb", String(limit / 1000));
  const xhr = new XMLHttpRequest();
  xhr.open("POST", form.action);
  xhr.responseType = "blob";
  xhr.timeout = 180000;
  setBusy(true);
  showStatus("Uploading…", 0);
  xhr.upload.onprogress = event => {
    if (event.lengthComputable) showStatus("Uploading…", Math.floor(event.loaded * 100 / event.total));
  };
  xhr.upload.onload = () => showStatus("Converting…", null);
  xhr.onerror = () => showStatus("Connection failed. Please try again.", 0, true);
  xhr.ontimeout = () => showStatus("Request timed out. Try a smaller file.", 0, true);
  xhr.onload = async () => {
    const disposition = xhr.getResponseHeader("Content-Disposition") || "";
    const filename = /filename="?([^";]+)/i.exec(disposition);
    if (xhr.status !== 200 || !filename) {
      let message = "Conversion failed. Check your files and try again.";
      try {
        message = JSON.parse(await xhr.response.text()).error || message;
      } catch {
        // A proxy may return an HTML error page.
      }
      showStatus(message, 0, true);
      return;
    }
    download(xhr.response, filename[1], limit);
  };
  xhr.onloadend = () => setBusy(false);
  xhr.send(data);
});

if (compression) {
  compression.querySelector("#modes").hidden = false;
  compression.addEventListener("input", updateCompression);
  input.addEventListener("change", updateCompression);
  updateCompression();
}

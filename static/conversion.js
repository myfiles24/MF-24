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

const slider = form.querySelector("#quality_slider");
if (slider) {
  const target = form.elements.target_kb;
  const update = () => {
    slider.disabled = Boolean(target.value);
    const value = Number(slider.value);
    form.querySelector("#qualityValue").textContent = value + "%";
  };
  target.addEventListener("input", update);
  slider.addEventListener("input", update);
  update();
}

form.addEventListener("submit", event => {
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
  const data = new FormData(form);
  const xhr = new XMLHttpRequest();
  xhr.open("POST", form.action);
  xhr.responseType = "blob";
  xhr.timeout = 180000;
  button.disabled = input.disabled = true;
  chosen.inert = true;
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
    const link = document.createElement("a");
    link.href = URL.createObjectURL(xhr.response);
    link.download = filename[1];
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    const result = data.get("target_kb") ? ` (${(xhr.response.size / 1000).toFixed(2)} KB)` : "";
    showStatus(`Download started${result}.`, 100);
  };
  xhr.onloadend = () => { button.disabled = input.disabled = chosen.inert = false; };
  xhr.send(data);
});

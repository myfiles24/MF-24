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

input.addEventListener("change", () => {
  chosen.textContent = Array.from(input.files, file => file.name).join(", ") || "No files chosen";
  if (!button.disabled) showStatus("", 0);
});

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
  const update = () => {
    const value = Number(slider.value);
    form.querySelector("#qualityValue").textContent = value + "%";
  };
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
    showStatus("Download started.", 100);
  };
  xhr.onloadend = () => { button.disabled = input.disabled = false; };
  xhr.send(data);
});

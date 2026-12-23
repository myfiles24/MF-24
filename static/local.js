"use strict";

const get = id => document.getElementById(id);
const tool = get("editor").dataset.tool;

function message(text, failed = false) {
  const status = document.querySelector(".conversion-status");
  status.textContent = text;
  status.classList.toggle("text-danger", failed);
}

function download(blob, extension) {
  const link = document.createElement("a");
  link.download = "MyFiles24-" + tool + "." + extension;
  link.href = URL.createObjectURL(blob);
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  message("Download started.");
}

function chooseFile(onSelect) {
  const input = get("source");
  const zone = get("drop-area");
  input.addEventListener("change", () => {
    if (input.files.length) onSelect(input.files[0]);
    input.value = "";
  });
  zone.addEventListener("dragover", event => {
    event.preventDefault();
    zone.classList.add("hover");
  });
  zone.addEventListener("dragleave", () => zone.classList.remove("hover"));
  zone.addEventListener("drop", event => {
    event.preventDefault();
    zone.classList.remove("hover");
    if (input.disabled) return;
    if (event.dataTransfer.files.length !== 1) return message("Drop one file at a time.", true);
    onSelect(event.dataTransfer.files[0]);
  });
}

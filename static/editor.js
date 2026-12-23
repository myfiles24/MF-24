"use strict";

// The editor accepts a local file and renders to a canvas. There is no upload fallback.
const get = id => document.getElementById(id);
const pick = get("source");
const preview = get("preview");
const canvas = preview.querySelector("canvas");
const save = get("save");
const statusLine = document.querySelector(".conversion-status");
const tool = get("editor").dataset.tool;
const width = get("width");
const height = get("height");
let original;
let generation = 0;
let busy = false;

function message(text, error = false) {
  statusLine.textContent = text;
  statusLine.classList.toggle("text-danger", error);
}

function validSize(w, h) {
  return Number.isInteger(w) && Number.isInteger(h) && w > 0 && h > 0 &&
    w <= 8192 && h <= 8192 && w * h <= 16000000;
}

function watermark(ctx, w, h) {
  const text = get("credit").value.trim();
  if (!text) return false;
  const position = get("position").value;
  const middle = position === "center";
  const margin = Math.min(w, h) * 0.045;
  const font = Math.max(1, Math.min(w * 0.07, h * 0.12));
  ctx.font = "bold " + font + "px sans-serif";
  ctx.globalAlpha = Number(get("opacity").value) / 100;
  ctx.textAlign = position;
  ctx.textBaseline = middle ? "middle" : "bottom";
  ctx.fillStyle = "white";
  ctx.strokeStyle = "#111827";
  ctx.lineWidth = font * 0.075;
  ctx.lineJoin = "round";
  const x = middle ? w / 2 : position === "left" ? margin : w - margin;
  const y = middle ? h / 2 : h - margin;
  ctx.strokeText(text, x, y, w - 2 * margin);
  ctx.fillText(text, x, y, w - 2 * margin);
  return true;
}

function draw() {
  if (!original) return;
  const angle = Number(get("angle")?.value || 0);
  const swap = Math.abs(angle) === 90;
  const w = width ? width.valueAsNumber : swap ? original.height : original.width;
  const h = height ? height.valueAsNumber : swap ? original.width : original.height;
  save.disabled = true;
  if (!validSize(w, h)) {
    message("Use whole dimensions from 1 to 8192 pixels, up to 16 megapixels.", true);
    return;
  }
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    message("This device could not draw the image. Try a smaller file.", true);
    return;
  }
  if (get("type").value === "jpeg") {
    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, w, h);
  }
  ctx.save();
  ctx.translate(w / 2, h / 2);
  ctx.rotate(angle * Math.PI / 180);
  ctx.imageSmoothingQuality = "high";
  const dw = swap ? h : w;
  const dh = swap ? w : h;
  ctx.drawImage(original, -dw / 2, -dh / 2, dw, dh);
  ctx.restore();
  get("dimensions").textContent = w + " × " + h + " px";
  if (tool === "watermark-image" && !watermark(ctx, w, h)) {
    message("Enter your watermark text to enable download.");
    return;
  }
  message("");
  save.disabled = busy;
}

async function loadFile(file) {
  if (!file || busy) return;
  const ticket = ++generation;
  original?.close();
  original = null;
  preview.hidden = true;
  canvas.width = canvas.height = 1;
  get("file-chosen").textContent = "";
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size > 20 * 1024 * 1024) {
    message("Choose a JPG, PNG or WebP file of 20 MiB or less.", true);
    return;
  }
  message("Opening image…");
  try {
    const image = await createImageBitmap(file, { imageOrientation: "from-image" });
    if (ticket !== generation) {
      image.close();
      return;
    }
    if (!validSize(image.width, image.height)) {
      image.close();
      message("Choose an image up to 16 megapixels and 8192 pixels per side.", true);
      return;
    }
    original = image;
    if (width) {
      width.value = image.width;
      height.value = image.height;
    }
    get("file-chosen").textContent = file.name;
    preview.hidden = false;
    draw();
  } catch {
    if (ticket === generation) message("Unable to open the image. Try another file or browser.", true);
  }
}

pick.addEventListener("change", () => {
  loadFile(pick.files[0]);
  pick.value = "";
});
const dropZone = get("drop-area");
dropZone.addEventListener("dragover", event => {
  event.preventDefault();
  dropZone.classList.add("hover");
});
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("hover"));
dropZone.addEventListener("drop", event => {
  event.preventDefault();
  dropZone.classList.remove("hover");
  if (event.dataTransfer.files.length !== 1) {
    message("Drop one image at a time.", true);
    return;
  }
  loadFile(event.dataTransfer.files[0]);
});

preview.addEventListener("input", event => {
  if (get("ratio")?.checked && original) {
    const ratio = original.width / original.height;
    if (event.target === height && height.validity.valid) {
      width.value = Math.max(1, Math.round(height.valueAsNumber * ratio));
    } else if ([width, get("ratio")].includes(event.target) && width.validity.valid) {
      height.value = Math.max(1, Math.round(width.valueAsNumber / ratio));
    }
  }
  draw();
});

save.addEventListener("click", () => {
  const format = get("type").value;
  busy = save.disabled = pick.disabled = true;
  const settings = preview.querySelectorAll("input,select");
  settings.forEach(el => { el.disabled = true; });
  canvas.toBlob(blob => {
    busy = save.disabled = pick.disabled = false;
    settings.forEach(el => { el.disabled = false; });
    if (!blob) {
      message("Could not save this image. Try smaller dimensions.", true);
      return;
    }
    const link = document.createElement("a");
    link.download = "MyFiles24-" + tool + (format === "png" ? ".png" : ".jpg");
    link.href = URL.createObjectURL(blob);
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    message("Download started.");
  }, "image/" + format, 0.92);
});

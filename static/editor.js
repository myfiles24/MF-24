"use strict";

// The editor accepts a local file and renders to a canvas. There is no upload fallback.
const pick = get("source");
const preview = get("preview");
const canvas = preview.querySelector("canvas");
const save = get("save");
const crop = tool === "crop-image";
const width = get("width");
const height = get("height");
let original;
let generation = 0;
let busy = false;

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
  if (save) save.disabled = true;
  const x = crop ? get("left").valueAsNumber : 0;
  const y = crop ? get("top").valueAsNumber : 0;
  if (crop && (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || y < 0 ||
      x + w > original.width || y + h > original.height)) {
    message("Keep the crop inside the original image.", true);
    return;
  }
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
  if (get("type")?.value === "jpeg") {
    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, w, h);
  }
  ctx.save();
  ctx.translate(w / 2, h / 2);
  ctx.rotate(angle * Math.PI / 180);
  ctx.imageSmoothingQuality = "high";
  const dw = swap ? h : w;
  const dh = swap ? w : h;
  if (crop) ctx.drawImage(original, x, y, w, h, -w / 2, -h / 2, w, h);
  else ctx.drawImage(original, -dw / 2, -dh / 2, dw, dh);
  ctx.restore();
  get("dimensions").textContent = w + " × " + h + " px";
  if (tool === "color-picker") {
    message("");
    sample(Math.floor(w / 2), Math.floor(h / 2));
    return;
  }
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
    if (crop) get("left").value = get("top").value = 0;
    get("file-chosen").textContent = file.name + " · " + image.width + " × " + image.height;
    preview.hidden = false;
    draw();
  } catch {
    if (ticket === generation) message("Unable to open the image. Try another file or browser.", true);
  }
}

chooseFile(loadFile);

if (crop) {
  get("square").addEventListener("click", () => {
    const side = Math.min(original.width, original.height);
    width.value = height.value = side;
    get("left").value = Math.floor((original.width - side) / 2);
    get("top").value = Math.floor((original.height - side) / 2);
    draw();
  });
  get("reset").addEventListener("click", () => {
    width.value = original.width;
    height.value = original.height;
    get("left").value = get("top").value = 0;
    draw();
  });
}

let pixelX, pixelY;
function sample(x, y) {
  pixelX = Math.max(0, Math.min(canvas.width - 1, x));
  pixelY = Math.max(0, Math.min(canvas.height - 1, y));
  const values = Array.from(canvas.getContext("2d").getImageData(pixelX, pixelY, 1, 1).data);
  const alpha = values.pop();
  if (alpha !== 255) values.push(alpha);
  const hex = "#" + values.map(n => n.toString(16).padStart(2, "0")).join("").toUpperCase();
  get("hex").textContent = hex;
  if (alpha !== 255) values[3] = +(alpha / 255).toFixed(3);
  get("rgb").textContent = (alpha === 255 ? "rgb(" : "rgba(") + values.join(", ") + ")";
  get("swatch").style.backgroundColor = hex;
  get("dimensions").textContent = "Pixel (" + pixelX + ", " + pixelY + ") · " + hex;
}

if (tool === "color-picker") {
  canvas.tabIndex = 0;
  canvas.addEventListener("click", event => {
    const rect = canvas.getBoundingClientRect();
    sample(Math.floor((event.clientX - rect.left) * canvas.width / rect.width),
           Math.floor((event.clientY - rect.top) * canvas.height / rect.height));
  });
  canvas.addEventListener("keydown", event => {
    const delta = {ArrowUp:[0,-1], ArrowDown:[0,1], ArrowLeft:[-1,0], ArrowRight:[1,0]}[event.key];
    if (delta) {
      event.preventDefault();
      sample(pixelX + delta[0], pixelY + delta[1]);
    }
  });
  for (const id of ["rgb", "hex"]) {
    get(id).addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(get(id).textContent);
        message("Copied to clipboard.");
      } catch { message("Copy this value manually: " + get(id).textContent); }
    });
  }
}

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

save?.addEventListener("click", () => {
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
    download(blob, format === "png" ? "png" : "jpg");
  }, "image/" + format, 0.92);
});

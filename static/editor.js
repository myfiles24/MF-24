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
let selection;
const ready = get("ready");

function clearResult() {
  if (!ready?.href) return;
  URL.revokeObjectURL(ready.href);
  ready.removeAttribute("href");
  ready.hidden = true;
}

// Preview and export use the same rectangle in original, oriented image pixels.
function renderCrop(target, {x, y, w, h}, scale) {
  target.width = Math.max(1, Math.round(w * scale));
  target.height = Math.max(1, Math.round(h * scale));
  const ctx = target.getContext("2d");
  if (!ctx) throw new Error("Canvas unavailable");
  if (get("type").value === "jpeg") {
    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, target.width, target.height);
  }
  ctx.drawImage(original, x, y, w, h, 0, 0, target.width, target.height);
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
  if (!original || busy) return;
  clearResult();
  const angle = Number(get("angle")?.value || 0);
  const swap = Math.abs(angle) === 90;
  const adjusted = crop && fitCrop();
  const w = width ? width.valueAsNumber : swap ? original.height : original.width;
  const h = height ? height.valueAsNumber : swap ? original.width : original.height;
  if (save) save.disabled = true;
  const x = crop ? get("left").valueAsNumber : 0;
  const y = crop ? get("top").valueAsNumber : 0;
  if (crop && (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || y < 0 ||
      x + w > original.width || y + h > original.height)) {
    message("Enter whole numbers for the left and top edges.", true);
    return;
  }
  if (!validSize(w, h)) {
    message(crop ? "Enter a whole number for both width and height." :
      "Use whole dimensions from 1 to 8192 pixels, up to 16 megapixels.", true);
    return;
  }
  if (crop) {
    selection = {x, y, w, h};
    try {
      renderCrop(canvas, selection, Math.min(1, 960 / w, 640 / h));
    } catch {
      message("Could not preview this image. Try a smaller photo.", true);
      return;
    }
    get("dimensions").textContent = "Output · " + w + " × " + h + " px";
    message(adjusted ? "Crop adjusted to fit the photo. Output is " + w + " × " + h + " px." : "");
    save.disabled = false;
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
  ctx.drawImage(original, -dw / 2, -dh / 2, dw, dh);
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

async function loadFile(file, alternate = false) {
  if (!file || busy) return;
  clearResult();
  const ticket = ++generation;
  original?.close?.();
  original = null;
  preview.hidden = true;
  canvas.width = canvas.height = 1;
  get("file-chosen").textContent = "";
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type) || file.size > 20 * 1024 * 1024) {
    message("Choose a JPG, PNG or WebP file of 20 MiB or less.", true);
    return;
  }
  const canRetry = crop && !alternate;
  message(alternate ? "Trying another way to open this photo…" : "Opening image…");
  let url;
  const timer = setTimeout(() => {
    if (ticket !== generation) return;
    if (canRetry) return loadFile(file, true);
    generation++;
    if (url) URL.revokeObjectURL(url);
    message("Opening this image took too long. Try again or choose a smaller file.", true);
  }, canRetry ? 6000 : 20000);
  try {
    let image;
    if (alternate) {
      image = new Image();
      url = URL.createObjectURL(file);
      image.src = url;
      await image.decode();
    } else {
      try {
        image = await createImageBitmap(file, { imageOrientation: "from-image" });
      } catch (error) {
        if (canRetry && ticket === generation) return loadFile(file, true);
        throw error;
      }
    }
    if (ticket !== generation) {
      image.close?.();
      return;
    }
    if (!validSize(image.width, image.height)) {
      image.close?.();
      message("Choose an image up to 16 megapixels and 8192 pixels per side.", true);
      return;
    }
    original = image;
    if (width) {
      width.value = image.width;
      height.value = image.height;
    }
    if (crop) {
      get("left").value = get("top").value = 0;
      // Avoid re-encoding large JPEG photos as much larger PNG files by default.
      get("type").value = file.type === "image/jpeg" ? "jpeg" : "png";
    }
    get("file-chosen").textContent = file.name + " · " + image.width + " × " + image.height;
    preview.hidden = false;
    draw();
  } catch {
    if (ticket === generation) message("Unable to open the image. Try another file or browser.", true);
  } finally {
    clearTimeout(timer);
    if (url) URL.revokeObjectURL(url);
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

// Keep the requested origin and fit the crop inside the remaining image.
// Leave incomplete text alone so users can clear a field while typing.
function fitCrop() {
  let adjusted = false;
  function fit(input, max) {
    input.max = max;
    const value = input.valueAsNumber;
    if (!Number.isInteger(value)) return;
    const limited = Math.max(Number(input.min), Math.min(value, max));
    if (limited !== value) {
      input.value = limited;
      adjusted = true;
    }
  }
  const left = get("left");
  const top = get("top");
  fit(left, original.width - 1);
  fit(top, original.height - 1);
  if (left.validity.valid) fit(width, original.width - left.valueAsNumber);
  if (top.validity.valid) fit(height, original.height - top.valueAsNumber);
  return adjusted;
}

preview.addEventListener("input", event => {
  if (!original || busy) return;
  if (get("ratio")?.checked) {
    const ratio = original.width / original.height;
    if (event.target === height && height.validity.valid) {
      width.value = Math.max(1, Math.round(height.valueAsNumber * ratio));
    } else if ([width, get("ratio")].includes(event.target) && width.validity.valid) {
      height.value = Math.max(1, Math.round(width.valueAsNumber / ratio));
    }
  }
  draw();
});

function encode(target, format) {
  let timer;
  return new Promise((resolve, reject) => {
    timer = setTimeout(() => reject(new Error("Export timed out")), 30000);
    target.toBlob(blob => {
      if (blob?.size) resolve(blob);
      else reject(new Error("Empty export"));
    }, "image/" + format, 0.92);
  }).finally(() => clearTimeout(timer));
}

save?.addEventListener("click", async () => {
  if (busy || !original || save.disabled) return;
  const format = get("type").value;
  const settings = preview.querySelectorAll("input,select,button");
  busy = pick.disabled = true;
  settings.forEach(el => { el.disabled = true; });
  clearResult();
  message("Preparing image…");
  const target = crop ? document.createElement("canvas") : canvas;
  try {
    if (crop) renderCrop(target, selection, 1);
    const blob = await encode(target, format);
    const extension = blob.type === "image/jpeg" ? "jpg" : "png";
    if (!ready) return download(blob, extension);
    // Some mobile browsers require a second, direct tap after async encoding.
    ready.download = "MyFiles24-" + tool + "." + extension;
    ready.href = URL.createObjectURL(blob);
    ready.hidden = false;
    message("Image ready. If the download didn’t start, use the link above.");
    ready.click();
  } catch {
    message("Could not save the image. Try smaller dimensions or a different format.", true);
  } finally {
    if (crop) target.width = target.height = 1;
    busy = pick.disabled = false;
    settings.forEach(el => { el.disabled = false; });
  }
});

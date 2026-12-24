"use strict";

// Work from the original pixels on every attempt. Never fall back to an upload.
async function compressImageToTarget(file, limit) {
  const header = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  const matches = (...bytes) => bytes.every((value, index) => header[index] === value);
  const ext = file.name.split(".").pop().toLowerCase();
  let type;
  if (["jpg", "jpeg"].includes(ext) && matches(255, 216, 255)) type = "image/jpeg";
  if (ext === "png" && matches(137, 80, 78, 71, 13, 10, 26, 10)) type = "image/png";
  if (ext === "webp" && /^RIFF....WEBP$/s.test(String.fromCharCode(...header))) type = "image/webp";
  if (!type) throw new Error("Choose a JPG, PNG or WebP file with the correct extension.");

  let image;
  try {
    image = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    throw new Error("This browser could not read the image. Try another image or browser.");
  }
  const canvas = document.createElement("canvas");
  const unavailable = "This browser could not encode the image. Try a smaller image or another browser.";
  function encode(quality) {
    return new Promise((resolve, reject) => {
      canvas.toBlob(blob => {
        // Some browsers silently substitute PNG for unsupported types.
        if (blob?.type === type && blob.size) resolve(blob);
        else reject(new Error(unavailable));
      }, type, quality / 100);
    });
  }

  try {
    if (image.width * image.height > 24000000) throw new Error("Image exceeds 24 megapixels.");
    if (file.size <= limit) return file;
    let scale = 1;
    for (let attempt = 0; attempt < 8; attempt++) {
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error(unavailable);
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height);

      // PNG ignores the quality argument. JPEG and WebP can trade quality for size.
      let best = await encode(40);
      if (best.size <= limit) {
        if (type === "image/png") return best;
        let low = 41, high = 100;
        while (low <= high) {
          const quality = Math.floor((low + high) / 2);
          const blob = await encode(quality);
          if (blob.size <= limit) {
            best = blob;
            low = quality + 1;
          } else {
            high = quality - 1;
          }
        }
        return best;
      }
      scale *= Math.min(0.9, Math.sqrt(limit / best.size));
    }
    throw new Error("Could not reach this size. Try a larger target or crop the image first.");
  } finally {
    image.close();
    canvas.width = canvas.height = 1;
  }
}

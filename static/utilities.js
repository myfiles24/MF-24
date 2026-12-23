"use strict";

const input = get("input");
const output = get("output");
const result = get("result");
const canvas = document.querySelector("#result canvas");
let decoded;
let revision = 0;

function invalidate() {
  revision++;
  decoded = null;
  if (result) result.hidden = true;
  if (output) output.value = "";
  message("");
}

function countWords() {
  const value = input.value;
  const words = value.trim().match(/\S+/gu);
  get("words").textContent = words?.length ?? 0;
  get("characters").textContent = Array.from(value).length;
  get("lines").textContent = value ? value.split("\n").length : 0;
}

function changeCase(value) {
  switch (get("mode").value) {
    case "upper": return value.toUpperCase();
    case "lower": return value.toLowerCase();
    case "title": return value.toLowerCase().replace(/(^|[\s-])\p{L}/gu, part => part.toUpperCase());
    case "sentence": return value.toLowerCase().replace(/(^|[.!?]\s+)([^\p{L}]*\p{L})/gu, part => part.toUpperCase());
  }
}

// Validate syntax, then format original tokens to avoid rounding large numbers
// and losing duplicate object keys during a parse/stringify round trip.
function formatJSON(value, indent) {
  try { JSON.parse(value); } catch { throw new Error("Invalid JSON. Check quotes, commas and brackets."); }
  const tokens = value.match(/"(?:[^"\\]|\\.)*"|[^\s{}[\],:"]+|[{}[\],:]/gu);
  if (!indent) return tokens.join("");
  let depth = 0;
  let formatted = "";
  const newline = () => "\n" + " ".repeat(indent * depth);
  tokens.forEach((token, i) => {
    if (token === "[" || token === "{") {
      if (++depth > 100) throw new Error("Nesting exceeds 100 levels.");
      formatted += token;
      if (!["]", "}"].includes(tokens[i+1])) formatted += newline();
    } else if (token === "]" || token === "}") {
      depth--;
      if (!["[", "{"].includes(tokens[i-1])) formatted += newline();
      formatted += token;
    } else if (token === ",") formatted += "," + newline();
    else formatted += token === ":" ? ": " : token;
    if (formatted.length > 2000000) throw new Error("Result too large. Try compact formatting.");
  });
  return formatted;
}

function drawQR(value) {
  if (new TextEncoder().encode(value).length > 1000) throw new Error("Use 1,000 UTF-8 bytes or fewer.");
  qrcode.stringToBytes = qrcode.stringToBytesFuncs["UTF-8"];
  const qr = qrcode(0, "M");
  qr.addData(value, "Byte");
  qr.make();
  const size = qr.getModuleCount();
  const scale = Math.max(6, Math.floor(800 / (size + 8)));
  canvas.width = canvas.height = (size + 8) * scale;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#000";
  for (let row = 0; row < size; row++) {
    for (let col = 0; col < size; col++) {
      if (qr.isDark(row, col)) ctx.fillRect((4 + col) * scale, (4 + row) * scale, scale, scale);
    }
  }
}

async function checkImage(bytes, show) {
  const header = String.fromCharCode(...bytes.subarray(0,12));
  const type = header.startsWith("\x89PNG\r\n\x1a\n") ? "png"
    : header.startsWith("\xff\xd8\xff") ? "jpeg"
    : header.startsWith("RIFF") && header.endsWith("WEBP") ? "webp" : null;
  if (!type || bytes.length > 3 * 1024 ** 2) throw new Error("Use a valid JPG, PNG or WebP under 3 MiB.");
  const blob = new Blob([bytes], {type: "image/" + type});
  let image;
  try {
    image = await createImageBitmap(blob);
    if (image.width * image.height > 16000000 || Math.max(image.width, image.height) > 8192) {
      throw new Error();
    }
    if (show) {
      canvas.width = Math.min(640, image.width);
      canvas.height = Math.max(1, Math.round(canvas.width * image.height / image.width));
      canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
    }
    return blob;
  } catch {
    throw new Error("Choose a readable image up to 16 megapixels and 8192 pixels per side.");
  } finally { image?.close(); }
}

async function decodeImage(value) {
  const raw = value.trim().replace(/^data:image\/(png|jpeg|jpg|webp);base64,/i, "").replace(/\s/g, "");
  let binary;
  try { binary = atob(raw); } catch { throw new Error("Check your Base64 text or image data URL."); }
  return checkImage(Uint8Array.from(binary, c => c.charCodeAt(0)), true);
}

if (tool === "image-to-base64") {
  let dataURL = "";
  const display = () => {
    output.value = get("prefix").checked ? dataURL : dataURL.slice(dataURL.indexOf(",") + 1);
  };
  get("prefix").addEventListener("change", display);
  chooseFile(async file => {
    invalidate();
    dataURL = "";
    const ticket = revision;
    try {
      if (file.size > 3 * 1024 ** 2) throw new Error("Choose an image under 3 MiB.");
      const blob = await checkImage(new Uint8Array(await file.arrayBuffer()), false);
      const reader = new FileReader();
      reader.onload = () => {
        if (ticket !== revision) return;
        dataURL = reader.result;
        display();
        result.hidden = false;
      };
      reader.onerror = () => message("Could not read this image.", true);
      reader.readAsDataURL(blob);
    } catch (error) {
      if (ticket === revision) message(error.message, true);
    }
  });
}

// A native maxlength silently truncates long pasted links and documents.
input?.addEventListener("input", () => {
  invalidate();
  const limit = Number(input.dataset.limit);
  const over = input.value.length > limit;
  if (get("run")) get("run").disabled = over;
  if (tool === "word-counter") {
    if (over) document.querySelectorAll(".counts strong").forEach(el => { el.textContent = "–"; });
    else countWords();
  }
  if (over) message("Input too long. Limit your text to " + limit.toLocaleString() + " characters.", true);
});
get("mode")?.addEventListener("change", invalidate);
get("run")?.addEventListener("click", async () => {
  invalidate();
  const ticket = revision;
  const value = input.value;
  if (!value.trim()) return message("Enter a value first.", true);
  try {
    if (tool === "qr-code-generator") drawQR(value);
    if (tool === "text-case") output.value = changeCase(value);
    if (tool === "json-formatter") output.value = formatJSON(value, Number(get("mode").value));
    if (tool === "base64-to-image") {
      get("run").disabled = true;
      const blob = await decodeImage(value);
      if (ticket !== revision) return;
      decoded = blob;
    }
    result.hidden = false;
  } catch (error) {
    if (ticket === revision) message(error.message || "Could not convert this input.", true);
  } finally {
    if (ticket === revision) get("run").disabled = false;
  }
});

get("copy")?.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(output.value);
    message("Copied to clipboard.");
  } catch {
    output.select();
    message("Use your device’s copy command on the selected text.");
  }
});
get("save")?.addEventListener("click", () => {
  if (decoded) return download(decoded, decoded.type.split("/")[1]);
  if (canvas) return canvas.toBlob(blob => blob ? download(blob, "png") : message("Could not save this image.", true));
  const json = tool === "json-formatter";
  download(new Blob([output.value], {type: json ? "application/json" : "text/plain"}), json ? "json" : "txt");
});

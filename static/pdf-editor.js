"use strict";

const settings = get("settings");
const pages = get("pages");
const save = get("save");
let original;
let count = 0;
let all = [];

function selection() {
  const seen = new Set();
  for (const part of pages.value.split(",")) {
    const match = part.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/);
    if (!match) throw new Error("Enter page numbers or ranges separated by commas.");
    const from = Number(match[1]);
    const to = Number(match[2] ?? match[1]);
    if (Math.min(from, to) < 1 || Math.max(from, to) > count) {
      throw new Error("Page numbers must be between 1 and " + count + ".");
    }
    for (let n = from; ; n += Math.sign(to - from)) {
      if (seen.has(n)) throw new Error("Page " + n + " is listed twice.");
      seen.add(n);
      if (n === to) break;
    }
  }
  if (tool === "remove-pdf-pages") {
    if (seen.size === count) throw new Error("Keep at least one page.");
    return all.filter(n => !seen.has(n));
  }
  if (tool === "reorder-pdf" && seen.size !== count) throw new Error("List all " + count + " pages once.");
  return Array.from(seen);
}

function update() {
  save.disabled = true;
  get("summary").textContent = "";
  message("");
  if (!pages.value.trim()) return;
  try {
    const chosen = selection();
    const editing = get("angle") || get("stamp");
    get("summary").textContent = (editing ? "Pages to edit · " : "Output order · ") +
      chosen.slice(0, 12).join(", ") + (chosen.length > 12 ? " … (" + chosen.length + " total)" : "");
    save.disabled = Boolean(get("stamp") && !get("stamp").value.trim());
  } catch (error) {
    message(error.message, true);
  }
}

settings.addEventListener("input", update);
get("reverse")?.addEventListener("click", () => {
  try {
    pages.value = selection().reverse().join(", ");
    update();
  } catch (error) { message(error.message, true); }
});
get("reset")?.addEventListener("click", () => {
  pages.value = all.join(", ");
  update();
});

chooseFile(async file => {
  original = null;
  settings.disabled = true;
  get("source").disabled = true;
  get("file-chosen").textContent = get("summary").textContent = pages.value = "";
  message("Reading PDF…");
  try {
    if (file.size > 20 * 1024 ** 2) return message("Choose a PDF under 20 MiB.", true);
    const doc = await PDFLib.PDFDocument.load(await file.arrayBuffer(), { updateMetadata: false });
    count = doc.getPageCount();
    if (count < 1 || count > 300) return message("Choose a PDF with 1 to 300 pages.", true);
    original = doc;
    all = Array.from({length: count}, (_, i) => i + 1);
    get("file-chosen").textContent = file.name + " · " + count + (count === 1 ? " page" : " pages");
    if (tool === "reorder-pdf") pages.value = all.join(", ");
    if (get("angle") || get("stamp")) pages.value = count === 1 ? "1" : "1-" + count;
    settings.disabled = false;
    update();
  } catch {
    message("Choose a readable PDF without password protection.", true);
  } finally {
    get("source").disabled = false;
  }
});

function addStamp(page, font, text) {
  const {x, y, width, height} = page.getCropBox();
  const size = Math.min(76, height / 6, width * 0.82 / font.widthOfTextAtSize(text, 1));
  const length = font.widthOfTextAtSize(text, size);
  const radians = Math.PI / 6 + page.getRotation().angle * Math.PI / 180;
  page.drawText(text, {
    x: x + width / 2 - length / 2 * Math.cos(radians) + size / 3 * Math.sin(radians),
    y: y + height / 2 - length / 2 * Math.sin(radians) - size / 3 * Math.cos(radians),
    font, size, rotate: PDFLib.radians(radians), opacity: Number(get("opacity").value) / 100,
    color: PDFLib.rgb(0.23, 0.27, 0.42),
  });
}

save.addEventListener("click", async () => {
  if (!original) return;
  settings.disabled = get("source").disabled = true;
  message("Building PDF…");
  try {
    const chosen = new Set(selection());
    const order = get("angle") || get("stamp") ? all : Array.from(chosen);
    // Always copy from the original so repeated exports do not stack changes.
    const output = await PDFLib.PDFDocument.create();
    const copies = await output.copyPages(original, order.map(n => n - 1));
    const font = get("stamp") && await output.embedFont(PDFLib.StandardFonts.HelveticaBold);
    copies.forEach((page, index) => {
      output.addPage(page);
      if (!chosen.has(order[index])) return;
      if (font) addStamp(page, font, get("stamp").value.trim());
      if (get("angle")) {
        const angle = page.getRotation().angle + Number(get("angle").value);
        page.setRotation(PDFLib.degrees((angle + 360) % 360));
      }
    });
    download(new Blob([await output.save()], {type: "application/pdf"}), "pdf");
  } catch (error) {
    message(error.message.includes("WinAnsi") ? "Use Latin characters for the watermark." :
      "Could not export this document. Try a smaller, unsigned PDF.", true);
  } finally {
    settings.disabled = get("source").disabled = false;
  }
});

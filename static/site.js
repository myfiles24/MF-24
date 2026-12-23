"use strict";

const theme = document.querySelector("#theme");
function applyTheme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  theme.setAttribute("aria-pressed", String(dark));
}
try {
  applyTheme(localStorage.getItem("theme") === "dark");
} catch { /* Storage may be disabled. */ }
theme.addEventListener("click", () => {
  const dark = !document.documentElement.classList.contains("dark");
  applyTheme(dark);
  try {
    localStorage.setItem("theme", dark ? "dark" : "light");
  } catch { /* Keep the current page usable. */ }
});

const guide = document.querySelector("#guide");
document.querySelector("#help").addEventListener("click", () => guide.showModal());
guide.querySelector("a").addEventListener("click", () => guide.close());

const searchInput = document.querySelector(".search input");
if (searchInput) {
  const device = document.querySelector("#device-only");
  const filters = document.querySelectorAll("[data-category]");
  const cards = document.querySelectorAll(".tool-card");
  const empty = document.querySelector("#empty");
  let category = "all";

  function updateTools() {
    let shown = 0;
    const words = searchInput.value.trim().toLowerCase().split(/\s+/);
    for (const card of cards) {
      const text = (card.textContent + " " + card.pathname.replaceAll("-", " ")).toLowerCase();
      card.hidden = (device.checked && card.dataset.local !== "true") ||
        (category !== "all" && category !== card.dataset.type) ||
        !words.every(word => text.includes(word));
      if (!card.hidden) shown++;
    }
    for (const filter of filters) {
      filter.setAttribute("aria-pressed", String(filter.dataset.category === category));
    }
    empty.hidden = shown > 0;
    document.querySelector("#count").textContent = shown + (shown === 1 ? " tool" : " tools");
  }
  filters.forEach(filter => filter.addEventListener("click", () => {
    category = filter.dataset.category;
    updateTools();
  }));
  device.addEventListener("change", updateTools);
  searchInput.addEventListener("input", updateTools);
  empty.querySelector("button").addEventListener("click", () => {
    searchInput.value = "";
    device.checked = false;
    category = "all";
    updateTools();
    searchInput.focus();
  });
  document.addEventListener("keydown", event => {
    if (event.key === "/" && !guide.open && document.activeElement !== searchInput &&
        !event.metaKey && !event.ctrlKey && !event.altKey) {
      event.preventDefault();
      searchInput.focus();
    }
  });
  updateTools();
}

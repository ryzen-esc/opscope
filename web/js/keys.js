// Keyboard help: "?" (or the ? button in the top bar) lists every shortcut. While it is open it takes all keys, so the
// page underneath doesn't move; Esc, ? or a click outside closes it.
const GROUPS = [
  ["Anywhere", [["⌘K", "Scout another team"], ["?", "Show or hide these shortcuts"]]],
  ["Dashboard", [["1 – 4", "Briefing · Operator · Utility · Map pool"], ["↑ ↓ or J K", "Previous / next tendency or map"],
    ["Enter", "Open the focused tendency or map"], ["Esc", "Close the card · back to all maps · stop watching a round"]]],
  ["Round clock (Operator, Utility)", [["Space", "Play / pause"], ["← →", "Step one second"],
    ["[ ]", "Watch the previous / next round on its own"]]],
  ["Team switcher", [["↑ ↓", "Move"], ["Enter", "Scout the team"], ["Esc", "Close"]]],
];

export function setupKeys() {
  const box = document.createElement("div");
  box.className = "palette keys";
  box.id = "keys";
  box.hidden = true;
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-modal", "true");
  box.setAttribute("aria-label", "Keyboard shortcuts");
  box.innerHTML = `<div class="palette-box"><header><b>Keyboard shortcuts</b><button type="button" class="x" aria-label="Close">×</button></header>
    ${GROUPS.map(([h, rows]) => `<section><h4>${h}</h4><dl>${rows.map(([k, d]) => `<dt>${k.split(" ").map((p) => (/^(or|–)$/.test(p)
      ? `<span>${p}</span>` : `<kbd>${p}</kbd>`)).join(" ")}</dt><dd>${d}</dd>`).join("")}</dl></section>`).join("")}</div>`;
  document.body.appendChild(box);
  let lastFocus = null;
  const open = () => { lastFocus = document.activeElement; box.hidden = false; box.querySelector(".x").focus(); };
  const close = () => { box.hidden = true; lastFocus?.focus?.(); };
  box.addEventListener("click", (e) => { if (e.target === box || e.target.closest(".x")) close(); });
  document.getElementById("keysBtn")?.addEventListener("click", () => (box.hidden ? open() : close()));
  // Capture phase on window: runs before every page and tab handler, so it can swallow keys while open.
  addEventListener("keydown", (e) => {
    if (e.target.closest?.("input, textarea") || !document.getElementById("palette").hidden) return;
    if (e.key === "?" && !e.metaKey && !e.ctrlKey) { e.preventDefault(); e.stopImmediatePropagation(); box.hidden ? open() : close(); return; }
    if (box.hidden) return;
    if (e.key === "Tab") return; // keep focus moving inside the dialog's close button
    e.stopImmediatePropagation();
    if (e.key === "Escape") { e.preventDefault(); close(); }
  }, true);
}

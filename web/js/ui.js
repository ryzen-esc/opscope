// Small shared UI pieces: segmented controls and the hover tooltip.
/** A segmented control with a sliding indicator. */
export function segment(host, options, current, onPick, cls = "") {
  host.className = `seg ${cls}`;
  host.innerHTML = `<div class="ind"></div>` + options.map(([k, l]) => `<button type="button" data-k="${k}">${l}</button>`).join(""); // labels are trusted constants
  const ind = host.querySelector(".ind");
  let cur = current;
  const set = (k) => {
    cur = k;
    host.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.k === k));
    const b = host.querySelector(`button[data-k="${k}"]`);
    if (b) { ind.style.left = `${b.offsetLeft}px`; ind.style.width = `${b.offsetWidth}px`; }
  };
  host.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { set(b.dataset.k); onPick(b.dataset.k); }));
  // Re-place the indicator once laid out, on whatever is selected by then (a tab may have set it in the meantime).
  requestAnimationFrame(() => set(cur));
  set(current);
  return set;
}

/** A URL value if it is one of the known keys (`options` = [[key, label], …] or [key, …]), else the fallback. */
export function oneOf(value, options, fallback) {
  return options.some((o) => (Array.isArray(o) ? o[0] : o) === value) ? value : fallback;
}

export function tooltip() {
  const t = document.createElement("div");
  t.className = "tip";
  document.body.appendChild(t);
  const move = (e) => { t.style.left = `${Math.min(e.clientX + 14, innerWidth - 300)}px`; t.style.top = `${e.clientY + 14}px`; };
  return { show: (e, html) => { t.innerHTML = html; t.classList.add("on"); move(e); }, move, hide: () => t.classList.remove("on"),
    remove: () => t.remove() };
}

/** "13 maps · 18 Jan – 30 Aug 2025": how many maps (games) a map's overlaid rounds come from, and when. Every page that
 * stacks rounds on one map says this, so 134 rounds never read as one game. span = {games, first, last} (YYYY-MM-DD). */
export function spanText(span) {
  if (!span?.games) return "";
  const fmt = (d, year) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-GB",
    { day: "numeric", month: "short", ...(year ? { year: "numeric" } : {}), timeZone: "UTC" });
  const range = span.first === span.last ? fmt(span.last, true)
    : `${fmt(span.first, span.first.slice(0, 4) !== span.last.slice(0, 4))} – ${fmt(span.last, true)}`;
  return `${span.games} map${span.games === 1 ? "" : "s"} · ${range}`;
}

/** The same span for a set of rounds (indices into a payload's `rounds` list, which carry game and date): the rounds a
 * panel actually draws can come from fewer maps than the map's total. */
export function spanOfRounds(rounds, indices) {
  const rs = indices.map((i) => rounds[i]).filter(Boolean);
  const dates = rs.map((r) => r.date).filter(Boolean).sort();
  return { games: new Set(rs.map((r) => r.game)).size, first: dates[0], last: dates.at(-1) };
}

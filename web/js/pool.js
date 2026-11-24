// Dashboard · Map pool tab: every map the team played, ranked by games, with round wins on attack and defense against
// the typical team on that map. "All maps" shows the side balance of the whole pool as a chart; a map shows its
// minimap (plants per site), both evidence bars in the card, and every game and comp in the bottom strip.
import { api } from "./api.js";
import { evidenceBar } from "./evidence.js";
import { COLORS, drawMap, el } from "./map.js";
import { esc } from "./overview.js";
import { oneOf } from "./ui.js";

const title = (s) => String(s || "").replace(/\b\w/g, (c) => c.toUpperCase());
const pct = (v) => `${Math.round(v * 100)}%`;
const SIDES = [["attacker", "atk", "Attack"], ["defender", "def", "Defense"]];
const rateOf = (s) => (s.n ? s.k / s.n : null);

/** "Strong attack" / "Weak defense" for a side whose 95% range clears the typical team (null otherwise). */
const standsText = (s, word) => (s.stands === "above" ? `Strong ${word.toLowerCase()}` : s.stands === "below" ? `Weak ${word.toLowerCase()}` : null);

export function renderPool(ui, { rep, params, setParams, goTab, tip, filterBanner = "" }) {
  const pool = rep.pool;
  const names = pool.map((p) => p.map);
  const st = { map: oneOf(params.get("map"), names, ""), side: oneOf(params.get("side"), ["attacker", "defender"], "both") };
  const shown = () => SIDES.filter(([s]) => st.side === "both" || st.side === s);
  let map = null, token = 0;
  const disposers = [];
  ui.setBadges(Object.fromEntries(pool.map((p) => [p.map, `${p.games}`])));

  // ---- rail ----
  const r = rep.record;
  const peers = pool[0]?.sides.attacker.peers || `typical ${rep.peers} team`;
  ui.rail.innerHTML = `
    <div class="rail-head"><div class="k">Map pool · ${esc(rep.peers)}</div><h2>${esc(rep.name)}</h2>
      <div class="nums"><span><b>${r.wins}–${r.games - r.wins}</b>maps</span><span><b>${pool.length}</b>different maps</span>
        <span><b>${pool.reduce((a, p) => a + p.pis_won, 0)}/${pool.reduce((a, p) => a + p.pis_n, 0)}</b>pistols</span></div></div>
    ${filterBanner}
    <div class="listhelp"><div>Most played first. Bars: round wins on each side. Dot = ${esc(rep.name)}, band = 95% range,
      tick = the ${esc(peers)} on that map.</div>
      <div><span class="mp-flag above">▲</span> / <span class="mp-flag below">▼</span> = the range is clear of the typical team
        (the same rule as a tendency).</div></div>
    <ol class="items" id="mplist"></ol>
    <p class="rail-foot">GRID has no veto data, so this is the maps they played, not their picks or bans. Pistols = rounds 1 and 13.</p>`;
  const list = ui.rail.querySelector("#mplist");

  function renderList() {
    list.innerHTML = pool.map((p) => `
      <li class="mp-row${st.map === p.map ? " on" : ""}" data-m="${esc(p.map)}" tabindex="0">
        <div class="mp-name"><b>${esc(title(p.map))}</b><span><span class="w">${p.wins}</span>–<span class="l">${p.games - p.wins}</span></span></div>
        <div class="mp-bars">${shown().map(([s, c]) => `<div class="mp-side" data-s="${s}"><i style="color:var(--${c})">${c.toUpperCase()}</i>
          <div class="eb"></div><span class="mp-flag ${p.sides[s].stands || ""}">${p.sides[s].stands === "above" ? "▲" : p.sides[s].stands === "below" ? "▼" : ""}</span></div>`).join("")}</div>
      </li>`).join("");
    list.querySelectorAll(".mp-row").forEach((li) => {
      const p = pool.find((x) => x.map === li.dataset.m);
      li.querySelectorAll(".mp-side").forEach((row) => {
        const s = p.sides[row.dataset.s];
        if (!s.n) return;
        row.querySelector(".eb").append(evidenceBar(s, { side: row.dataset.s, labels: false }).node);
      });
      li.addEventListener("click", () => select(p.map));
      li.addEventListener("keydown", (e) => { if (e.key === "Enter") select(p.map); });
      li.addEventListener("mouseenter", (e) => tip.show(e, rowTip(p)));
      li.addEventListener("mousemove", (e) => tip.move(e));
      li.addEventListener("mouseleave", () => tip.hide());
    });
  }
  const rowTip = (p) => `<b>${esc(title(p.map))}</b> · ${p.wins}–${p.games - p.wins} in ${p.games} map${p.games === 1 ? "" : "s"}<br>`
    + SIDES.map(([s, , w]) => { const x = p.sides[s]; return x.n ? `${w}: ${x.k} of ${x.n} rounds (${pct(x.k / x.n)}) · typical ${pct(x.base)}` : `${w}: no rounds`; }).join("<br>");

  // ---- selection ----
  function select(name, { fromKey = false } = {}) {
    st.map = name || "";
    setParams({ map: st.map || null });
    ui.setMap(st.map);
    tip.hide();
    list.querySelectorAll(".mp-row").forEach((li) => li.classList.toggle("on", li.dataset.m === st.map));
    list.querySelector(".mp-row.on")?.scrollIntoView({ block: "nearest", behavior: fromKey ? "auto" : "smooth" });
    if (st.map) showMap(st.map); else showAll();
  }

  // ---- all maps: side balance chart ----
  function showAll() {
    token++;
    map = null;
    ui.stage.classList.remove("carded");
    ui.card.classList.remove("in");
    ui.note.classList.remove("on");
    ui.hud.innerHTML = `<b>All maps</b><span>Side balance · round wins vs typical</span>`;
    ui.legend.innerHTML = `<span><i style="--c:var(--amb)"></i>${esc(rep.name)} (size = rounds)</span>
      <span><i style="--c:transparent;border:1.5px solid #c9d3dd"></i>Typical team on that map</span><span style="color:var(--faint)">Click a map to open it</span>`;
    const svg = ui.svg;
    svg.innerHTML = "";
    const W = 1000, H = 760, L = 90, R = 960, T = 70, B = 690;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("aria-label", "Side balance of every map: attack round wins across, defense round wins up");
    const pts = pool.filter((p) => p.sides.attacker.n && p.sides.defender.n);
    const vals = pts.flatMap((p) => [rateOf(p.sides.attacker), rateOf(p.sides.defender), p.sides.attacker.base, p.sides.defender.base]);
    const lo = Math.max(0, Math.floor((Math.min(...vals, 0.4) - 0.05) * 10) / 10), hi = Math.min(1, Math.ceil((Math.max(...vals, 0.6) + 0.05) * 10) / 10);
    const X = (v) => L + ((v - lo) / (hi - lo)) * (R - L), Y = (v) => B - ((v - lo) / (hi - lo)) * (B - T);
    const g0 = el("g", {}, svg);
    for (let v = lo; v <= hi + 1e-9; v += 0.1) {
      const mid = Math.abs(v - 0.5) < 1e-9;
      el("line", { x1: X(v), x2: X(v), y1: T, y2: B, stroke: mid ? "rgba(255,255,255,.2)" : "rgba(255,255,255,.05)", "stroke-dasharray": mid ? "4 5" : null }, g0);
      el("line", { y1: Y(v), y2: Y(v), x1: L, x2: R, stroke: mid ? "rgba(255,255,255,.2)" : "rgba(255,255,255,.05)", "stroke-dasharray": mid ? "4 5" : null }, g0);
      const tx = el("text", { x: X(v), y: B + 22, fill: "#4d5b69", "font-size": 12, "text-anchor": "middle", "font-family": "JetBrains Mono, monospace" }, g0);
      tx.textContent = pct(v);
      const ty = el("text", { x: L - 12, y: Y(v) + 4, fill: "#4d5b69", "font-size": 12, "text-anchor": "end", "font-family": "JetBrains Mono, monospace" }, g0);
      ty.textContent = pct(v);
    }
    const lab = (x, y, text, fill, extra = {}) => { const t = el("text", { x, y, fill, "font-size": 12, "font-family": "JetBrains Mono, monospace", "letter-spacing": ".08em", ...extra }, g0); t.textContent = text; };
    lab(R, B + 48, "ATTACK ROUND WINS →", COLORS.atk, { "text-anchor": "end" });
    lab(30, T, "DEFENSE ROUND WINS →", COLORS.def, { "text-anchor": "end", transform: `rotate(-90 30 ${T})` });
    lab(R - 6, T + 16, "better on both sides", "#4d5b69", { "text-anchor": "end" });
    lab(L + 6, B - 10, "worse on both sides", "#4d5b69");
    const maxN = Math.max(...pts.map((p) => p.sides.attacker.n + p.sides.defender.n));
    pts.forEach((p, i) => {
      const a = p.sides.attacker, d = p.sides.defender;
      const x = X(rateOf(a)), y = Y(rateOf(d)), bx = X(a.base), by = Y(d.base);
      const rad = 7 + 15 * Math.sqrt((a.n + d.n) / maxN);
      const g = el("g", { class: "marker", tabindex: 0, role: "button", "aria-label": `${title(p.map)}: attack ${pct(rateOf(a))}, defense ${pct(rateOf(d))}` }, svg);
      el("line", { x1: bx, y1: by, x2: x, y2: y, stroke: "rgba(255,255,255,.3)", "stroke-width": 1.5 }, g);
      el("circle", { cx: bx, cy: by, r: 5, fill: COLORS.bg, stroke: "#c9d3dd", "stroke-width": 1.5 }, g);
      el("circle", { class: "mk", cx: x, cy: y, r: rad, fill: "rgba(245,180,60,.22)", stroke: COLORS.amb, "stroke-width": 1.5 }, g);
      const t = el("text", { x, y: y - rad - 7, fill: COLORS.ink, "font-size": 16, "font-weight": 800, "text-anchor": "middle",
        "font-family": "Big Shoulders Display, sans-serif", "letter-spacing": ".06em", stroke: COLORS.bg, "stroke-width": 4, "paint-order": "stroke" }, g);
      t.textContent = p.map.toUpperCase();
      g.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 450, delay: 60 * i, fill: "both" });
      g.addEventListener("click", () => select(p.map));
      g.addEventListener("keydown", (e) => { if (e.key === "Enter") select(p.map); });
      g.addEventListener("mouseenter", (e) => tip.show(e, rowTip(p)));
      g.addEventListener("mousemove", (e) => tip.move(e));
      g.addEventListener("mouseleave", () => tip.hide());
    });
    renderStripAll();
  }

  function renderStripAll() {
    const flagged = pool.flatMap((p) => SIDES.filter(([s]) => p.sides[s].stands).map(([s, , w]) => ({ p, s, w })));
    ui.strip.innerHTML = `<div class="ttl">Stands out<b>${flagged.length ? `${flagged.length} side${flagged.length === 1 ? "" : "s"} clear of typical` : "No side clear of typical"}</b></div>
      <div class="mp-games">${flagged.map(({ p, s, w }) => { const x = p.sides[s]; return `<button type="button" class="mp-game ${x.stands === "above" ? "won" : "lost"}" data-m="${esc(p.map)}">
        <div class="k">${esc(title(p.map))} · ${w}</div><div class="s">${pct(x.k / x.n)} <small>vs ${pct(x.base)}</small></div><div class="o">${x.k} of ${x.n} rounds</div></button>`; }).join("")
        || `<p class="note">On every map both ranges overlap the typical team: no side is clearly stronger or weaker. Ranges narrow as more maps are played.</p>`}</div>
      <p class="note">Green = better than the typical team on that map and side, red = worse; only when the 95% range is clear of it.</p>`;
    ui.strip.querySelectorAll("[data-m]").forEach((b) => b.addEventListener("click", () => select(b.dataset.m)));
  }

  // ---- one map ----
  async function showMap(name) {
    const t = ++token;
    const geo = await api.map(name);
    if (t !== token) return;
    const p = pool.find((x) => x.map === name);
    map = drawMap(ui.svg, geo, { floor: "#111c28" });
    map.drawIn(900);
    ui.hud.innerHTML = `<b>${esc(title(name))}</b><span>${p.wins}–${p.games - p.wins} · pistols ${p.pis_won}/${p.pis_n} · ${p.tendencies} tendenc${p.tendencies === 1 ? "y" : "ies"}</span>`;
    ui.legend.innerHTML = `<span><i class="zone"></i>Bomb site · share of their plants</span><span style="color:var(--faint)">Blue = defense, red = attack</span>`;
    const plants = rep.plants.find((x) => x.map === name);
    for (const s of geo.sites || []) {
      const row = plants?.sites.find((x) => x.site === s.name);
      if (!row || !plants.planted) continue;
      const tx = el("text", { x: s.at[0], y: s.at[1] + 30, fill: COLORS.amb, "font-size": 12, "font-family": "JetBrains Mono, monospace",
        "text-anchor": "middle", opacity: .85, stroke: COLORS.bg, "stroke-width": 3, "paint-order": "stroke" }, map.layers.data);
      tx.textContent = `${pct(row.k / plants.planted)} of plants`;
    }
    renderCard(p);
    renderStrip(p);
  }

  function renderCard(p) {
    const c = ui.card;
    c.classList.remove("in");
    ui.stage.classList.add("carded");
    const flags = SIDES.map(([s, , w]) => standsText(p.sides[s], w) && `${standsText(p.sides[s], w)}: ${pct(p.sides[s].k / p.sides[s].n)} vs ${pct(p.sides[s].base)}`).filter(Boolean);
    c.innerHTML = `<button class="x" type="button" aria-label="Back to all maps">×</button>
      <div class="k">Round wins · ${esc(title(p.map))}</div>
      ${shown().map(([s, cls, w]) => { const x = p.sides[s]; return `<div class="mp-cside">
        <div class="mp-ch"><span class="chip ${cls}">${w}</span><b style="color:var(--${cls})">${x.n ? pct(x.k / x.n) : "–"}</b>
          <span>${x.k} of ${x.n} rounds</span></div><div data-s="${s}"></div></div>`; }).join("")}
      ${flags.length ? `<div class="advice"><small>STANDS OUT</small>${esc(flags.join(" · "))}.</div>` : ""}
      <div class="src">Tick = the ${esc(p.sides.attacker.peers)} on ${esc(title(p.map))}. A side is called out only when its 95% range is clear of it, with 8+ rounds.</div>
      ${p.tendencies ? `<a class="go" href="#" id="mpgo">${p.tendencies} tendenc${p.tendencies === 1 ? "y" : "ies"} on ${esc(title(p.map))} in Briefing →</a>` : ""}`;
    const bars = [];
    c.querySelectorAll("[data-s]").forEach((h) => {
      const x = p.sides[h.dataset.s];
      if (!x.n) return;
      const b = evidenceBar(x, { side: h.dataset.s, baseLabel: x.base_label });
      h.append(b.node);
      bars.push(b);
    });
    c.querySelector(".x").addEventListener("click", () => select(""));
    c.querySelector("#mpgo")?.addEventListener("click", (e) => { e.preventDefault(); goTab({ tab: "briefing", map: p.map, side: null, sel: null, cat: null }); }); // all of them, as the link counts
    requestAnimationFrame(() => { c.classList.add("in"); bars.forEach((b, i) => b.play(150 + 200 * i)); });
  }

  function renderStrip(p) {
    ui.strip.innerHTML = `<div class="ttl">Every game<b>${p.games} on ${esc(title(p.map))}</b></div>
      <div class="mp-games">${p.history.map((g) => `<div class="mp-game ${g.won ? "won" : "lost"}" title="${esc(g.event)}">
        <div class="k">${esc(g.date)}</div><div class="s">${g.us}–${g.them}</div><div class="o">vs ${esc(g.opp_name)}</div></div>`).join("")}</div>
      <div class="mp-comps"><div class="k">Comps · first round</div>${p.comps.slice(0, 3).map((c) => `<div>${esc(c.agents.join(" · "))}
        <span>×${c.games}</span></div>`).join("")}${p.comps.length > 3 ? `<div class="more">+${p.comps.length - 3} more</div>` : ""}</div>`;
  }

  // ---- controls from the frame ----
  ui.onMap((name) => select(name));
  ui.onSide((side) => { st.side = side; setParams({ side: side === "both" ? null : side }); renderList(); if (st.map) { const p = pool.find((x) => x.map === st.map); renderCard(p); } });
  ui.zoom((f) => map?.zoomBy(f));
  const onKey = (e) => {
    if (e.target.closest?.("input, textarea") || !document.getElementById("palette").hidden) return;
    const i = names.indexOf(st.map);
    if (e.key === "ArrowDown" || e.key === "j") { e.preventDefault(); select(names[Math.min(i + 1, names.length - 1)], { fromKey: true }); }
    else if (e.key === "ArrowUp" || e.key === "k") { e.preventDefault(); select(i > 0 ? names[i - 1] : "", { fromKey: true }); }
    else if (e.key === "Escape") select("");
  };
  addEventListener("keydown", onKey);
  disposers.push(() => removeEventListener("keydown", onKey));

  renderList();
  select(st.map);
  return () => { token++; ui.setBadges(null); disposers.forEach((d) => d()); };
}

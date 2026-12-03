// Dashboard · Map pool tab: every map the team played, ranked by games, with round wins on attack and defense against
// the typical team on that map. "All maps" says what stands out (overall round wins, then each side clear of the
// typical team, strongest first) with recent form in the strip; a map shows its
// minimap (plants per site), both evidence bars in the card, and every game and comp in the bottom strip.
import { api } from "./api.js";
import { evidenceBar } from "./evidence.js";
import { COLORS, drawMap, el } from "./map.js";
import { esc } from "./overview.js";
import { oneOf, spanText } from "./ui.js";

const title = (s) => String(s || "").replace(/\b\w/g, (c) => c.toUpperCase());
const pct = (v) => `${Math.round(v * 100)}%`;
const SIDES = [["attacker", "atk", "Attack"], ["defender", "def", "Defense"]];

/** "Strong attack" / "Weak defense" for a side whose 95% range clears the typical team (null otherwise). */
const standsText = (s, word) => (s.stands === "above" ? `Strong ${word.toLowerCase()}` : s.stands === "below" ? `Weak ${word.toLowerCase()}` : null);
/** A side's comparison inside a sentence: "the typical VCT 2025 team", or "all other Game Changers 2026 rounds" when too
 * few teams played the map for a typical one (pooled). */
const tickName = (x) => (x.peers.startsWith("all other") ? x.peers : `the ${x.peers}`);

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
  const peers = `typical ${rep.peers} team`;
  // Maps where too few teams played a side for a typical team: those sides are compared with all other rounds instead.
  const pooledMaps = pool.filter((p) => SIDES.some(([s]) => p.sides[s].peers.startsWith("all other"))).map((p) => title(p.map));
  const andList = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs.at(-1)}`);
  const pooledNote = pooledMaps.length ? ` On ${andList(pooledMaps)}, too few teams played for a typical one, so the tick is all other ${esc(rep.peers)} rounds.` : "";
  ui.rail.innerHTML = `
    <div class="rail-head"><div class="k">Map pool · ${esc(rep.peers)}</div><h2>${esc(rep.name)}</h2>
      <div class="nums"><span><b>${r.wins}–${r.games - r.wins}</b>maps</span><span><b>${pool.length}</b>different maps</span>
        <span><b>${pool.reduce((a, p) => a + p.pis_won, 0)}/${pool.reduce((a, p) => a + p.pis_n, 0)}</b>pistols</span></div></div>
    ${filterBanner}
    <div class="listhelp"><div>Most played first. Bars: round wins on each side. Dot = ${esc(rep.name)}, band = 95% range,
      tick = the ${esc(peers)} on that map.${pooledNote}</div>
      <div><span class="mp-flag above">▲</span> / <span class="mp-flag below">▼</span> = the range is clear of the tick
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
    + SIDES.map(([s, , w]) => { const x = p.sides[s]; return x.n ? `${w}: ${x.k} of ${x.n} rounds (${pct(x.k / x.n)}) · ${esc(x.base_label)} ${pct(x.base)}` : `${w}: no rounds`; }).join("<br>");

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

  /** Zoom buttons only mean something over a map. */
  const zoomCtl = (on) => { const z = ui.stage.querySelector(".zoomctl"); if (z) z.style.display = on ? "" : "none"; };

  // ---- all maps: what stands out ----
  /** How far a flagged side's 95% range sits from the typical rate (the edge, not the dot): the ranking used for tendencies. */
  const gap = (x) => (x.stands === "above" ? x.lo - x.base : x.stands === "below" ? x.base - x.hi : 0);
  function showAll() {
    token++;
    map = null;
    ui.stage.classList.remove("carded");
    ui.card.classList.remove("in");
    ui.note.classList.remove("on");
    ui.svg.innerHTML = "";
    ui.legend.innerHTML = "";
    ui.hud.innerHTML = `<b>All maps</b><span>What stands out · ${pool.length} maps</span>`;
    zoomCtl(false);
    const sum = document.createElement("div");
    sum.className = "mp-sum";
    sum.dataset.lenisPrevent = "";
    // Overall, compared with what a typical team would win on the same maps: each map's typical rate, weighted by
    // how many of the team's rounds were played there.
    const overall = shown().map(([s, cls, w]) => {
      const rows = pool.map((p) => p.sides[s]).filter((x) => x.n && x.base != null);
      const k = rows.reduce((a, x) => a + x.k, 0), n = rows.reduce((a, x) => a + x.n, 0);
      const base = n ? rows.reduce((a, x) => a + x.base * x.n, 0) / n : null;
      return { s, cls, w, k, n, base };
    });
    const flagged = pool.flatMap((p) => shown().filter(([s]) => p.sides[s].stands).map(([s, cls, w]) => ({ p, s, cls, w, x: p.sides[s] })))
      .sort((a, b) => gap(b.x) - gap(a.x));
    sum.innerHTML = `
      <section><div class="k">Round wins, all maps</div><div class="mp-ov">${overall.map((o) => `<div>
        <div class="mp-ch"><span class="chip ${o.cls}">${o.w}</span><b style="color:var(--${o.cls})">${o.n ? pct(o.k / o.n) : "–"}</b>
          <span>${o.k} of ${o.n} rounds${o.base != null ? ` · typical ${pct(o.base)}` : ""}</span></div><div class="eb" data-s="${o.s}"></div></div>`).join("")}</div>
        <p class="mp-why">Typical = what the ${esc(peers)} wins on the same maps, weighted by how often ${esc(rep.name)} played each.${pooledNote}</p></section>
      <section><div class="k">What stands out · ${flagged.length ? `${flagged.length} side${flagged.length === 1 ? "" : "s"}` : "nothing yet"}</div>
        ${flagged.length ? `<div class="mp-cards">${flagged.map(({ p, s, cls, w, x }) => `<button type="button" class="mp-card ${x.stands}" data-m="${esc(p.map)}">
          <div class="mp-ch"><span class="chip ${cls}">${w}</span><span>${esc(title(p.map))} · ${p.games} map${p.games === 1 ? "" : "s"}</span></div>
          <h4>${x.stands === "above" ? "Strong" : "Weak"} ${w.toLowerCase()} on ${esc(title(p.map))}</h4>
          <div class="mp-ch"><b style="color:var(--${cls})">${pct(x.k / x.n)}</b><span>vs ${esc(x.base_label)} ${pct(x.base)} · ${x.k} of ${x.n} rounds</span></div>
          <div class="eb" data-m="${esc(p.map)}" data-s="${s}"></div><span class="go">Open ${esc(title(p.map))} →</span></button>`).join("")}</div>`
        : `<p class="mp-why">On every map, ${st.side === "both" ? "both sides'" : "the"} 95% range${st.side === "both" ? "s" : ""} overlap${st.side === "both" ? "" : "s"} the typical team: nothing is clearly stronger or weaker. Ranges narrow as more maps are played.</p>`}
        <p class="mp-why">A side is listed only when its whole 95% range is clear of the typical team on that map, with 8+ rounds: the same rule as a tendency. Strongest first.</p></section>`;
    ui.stage.querySelector(".mp-sum")?.remove();
    ui.stage.append(sum);
    const bars = [];
    sum.querySelectorAll(".mp-ov .eb").forEach((h) => {
      const o = overall.find((x) => x.s === h.dataset.s);
      if (!o.n) return;
      const [lo, hi] = wilson(o.k, o.n);
      const b = evidenceBar({ k: o.k, n: o.n, lo, hi, base: o.base }, { side: o.s, baseLabel: "typical" });
      h.append(b.node); bars.push(b);
    });
    sum.querySelectorAll(".mp-card .eb").forEach((h) => {
      const x = pool.find((p) => p.map === h.dataset.m).sides[h.dataset.s];
      const b = evidenceBar(x, { side: h.dataset.s, labels: false });
      h.append(b.node); bars.push(b);
    });
    bars.forEach((b, i) => b.play(100 + 120 * i));
    sum.querySelectorAll(".mp-card").forEach((c) => c.addEventListener("click", () => select(c.dataset.m)));
    renderStripAll();
  }

  /** 95% Wilson range, as the server computes it (for the all-maps totals, which are summed here). */
  function wilson(k, n, z = 1.96) {
    if (!n) return [0, 0];
    const p = k / n, d = 1 + (z * z) / n, c = (p + (z * z) / (2 * n)) / d;
    const h = (z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n))) / d;
    return [k === 0 ? 0 : Math.max(0, c - h), k === n ? 1 : Math.min(1, c + h)];
  }

  function renderStripAll() {
    // Newest first by full start time: a series' maps share a date, and the date alone would shuffle them.
    const games = pool.flatMap((p) => p.history.map((g) => ({ ...g, map: p.map }))).sort((a, b) => b.started.localeCompare(a.started));
    const last = games.slice(0, 10), w = last.filter((g) => g.won).length;
    ui.strip.innerHTML = `<div class="ttl">Recent form<b>${w}–${last.length - w} in the last ${last.length}</b></div>
      <div class="mp-games">${last.map((g) => `<button type="button" class="mp-game ${g.won ? "won" : "lost"}" data-m="${esc(g.map)}" title="${esc(g.event)}">
        <div class="k">${esc(g.date)} · ${esc(g.map)}</div><div class="s">${g.us}–${g.them}</div><div class="o">vs ${esc(g.opp_name)}</div></button>`).join("")}</div>`;
    ui.strip.querySelectorAll("[data-m]").forEach((b) => b.addEventListener("click", () => select(b.dataset.m)));
  }

  // ---- one map ----
  async function showMap(name) {
    const t = ++token;
    const geo = await api.map(name);
    if (t !== token) return;
    const p = pool.find((x) => x.map === name);
    ui.stage.querySelector(".mp-sum")?.remove();
    zoomCtl(true);
    map = drawMap(ui.svg, geo, { floor: "#111c28" });
    map.drawIn(900);
    const span = { games: p.history.length, first: p.history.at(-1)?.date, last: p.history[0]?.date }; // newest first
    ui.hud.innerHTML = `<b>${esc(title(name))}</b><span>${esc(spanText(span))} · ${p.wins}–${p.games - p.wins} · pistols ${p.pis_won}/${p.pis_n} · ${p.tendencies} tendenc${p.tendencies === 1 ? "y" : "ies"}</span>`;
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
    const flags = shown().map(([s, , w]) => standsText(p.sides[s], w) && `${standsText(p.sides[s], w)}: ${pct(p.sides[s].k / p.sides[s].n)} vs ${pct(p.sides[s].base)}`).filter(Boolean);
    c.innerHTML = `<button class="x" type="button" aria-label="Back to all maps">×</button>
      <div class="k">Round wins · ${esc(title(p.map))}</div>
      ${shown().map(([s, cls, w]) => { const x = p.sides[s]; return `<div class="mp-cside">
        <div class="mp-ch"><span class="chip ${cls}">${w}</span><b style="color:var(--${cls})">${x.n ? pct(x.k / x.n) : "–"}</b>
          <span>${x.k} of ${x.n} rounds</span></div><div data-s="${s}"></div></div>`; }).join("")}
      ${flags.length ? `<div class="advice"><small>STANDS OUT</small>${esc(flags.join(" · "))}.</div>` : ""}
      <div class="src">Tick = ${esc([...new Set(shown().map(([s]) => tickName(p.sides[s])))].join(" / "))} on ${esc(title(p.map))}. A side is called out only when its 95% range is clear of it, with 8+ rounds.</div>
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
  ui.onSide((side) => { st.side = side; setParams({ side: side === "both" ? null : side }); renderList(); if (st.map) renderCard(pool.find((x) => x.map === st.map)); else showAll(); });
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
  return () => { token++; ui.stage.querySelector(".mp-sum")?.remove(); zoomCtl(true); ui.setBadges(null); disposers.forEach((d) => d()); };
}

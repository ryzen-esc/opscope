// Dashboard frame: tabs (Briefing · Operator · Utility · Map pool), map chips, side, filters drawer, and the
// rail / stage / bottom-strip layout each tab draws into. Tab state lives in the URL (replaceState, no reload).
import { api } from "./api.js";
import { renderBriefing } from "./briefing.js";
import { renderOperator } from "./operator.js";
import { renderPool } from "./pool.js";
import { renderUtility } from "./utility.js";
import { lenisStart, lenisStop } from "./motion.js";
import { esc } from "./overview.js";
import { oneOf, segment, tooltip } from "./ui.js";

const TABS = [["briefing", "Briefing"], ["operator", "Operator"], ["utility", "Utility"], ["pool", "Map pool"]];
const SIDES = [["both", "Both"], ["attacker", "Attack"], ["defender", "Defense"]];
const title = (s) => String(s || "").replace(/\b\w/g, (c) => c.toUpperCase());

/** Draws the dashboard and returns its cleanup. `isCurrent()` turns false when a newer render has started while the
 * data was loading: then nothing is drawn and the page's scrolling is left alone. */
export async function renderDashboard(app, { meta, team, filters, params, setParams, navigate, isCurrent = () => true }) {
  const [rep, tf] = await Promise.all([api.report(team, filters), api.filters(team)]);
  if (!isCurrent()) return () => {};
  // The board owns the whole window (no page scroll) only from here on; any failure below undoes it.
  document.body.classList.add("board");
  lenisStop();
  const tip = tooltip();
  let disposeTab = () => {}, onKey = null;
  const cleanup = () => {
    disposeTab();
    if (onKey) removeEventListener("keydown", onKey);
    tip.remove();
    document.body.classList.remove("board");
    lenisStart();
  };
  try {
    draw();
  } catch (e) {
    cleanup();
    throw e;
  }
  return cleanup;

  function draw() {
    let tab = TABS.some(([k]) => k === params.get("tab")) ? params.get("tab") : "briefing";
    const nFilters = filters.opponents.length + filters.patches.length + filters.events.length;

    app.innerHTML = `
    <div class="board-wrap" data-lenis-prevent>
      <div class="dbar">
        <div id="tabs"></div>
        <span class="dlabel" title="Map and side only narrow what's shown; they don't change any number.">Show</span>
        <div class="mapchips" id="mapchips" role="toolbar" aria-label="Map"></div>
        <div id="sides"></div>
        <button class="fbtn${nFilters ? " active" : ""}" id="fbtn" type="button"
          title="Opponents, event and patch: every number is recomputed for the matches you keep.">Filters${nFilters ? ` <b>${nFilters}</b>` : ""}</button>
      </div>
      <aside class="rail" id="rail" data-lenis-prevent></aside>
      <section class="bstage" id="bstage">
        <svg id="bmap"></svg>
        <div class="hud" id="hud"></div>
        <div class="legend" id="legend"></div>
        <div class="stagenote" id="stagenote"></div>
        <div class="live" id="live" data-lenis-prevent></div>
        <div class="ecard" id="ecard" data-lenis-prevent></div>
        <div class="zoomctl"><button type="button" id="zin" aria-label="Zoom in">+</button><button type="button" id="zout" aria-label="Zoom out">−</button></div>
      </section>
      <footer class="strip" id="strip"></footer>
    </div>
    <aside class="drawer" id="drawer" data-lenis-prevent aria-label="Filters"></aside>`;
    const $ = (s) => app.querySelector(s);
    const ui = {
      rail: $("#rail"), svg: $("#bmap"), hud: $("#hud"), legend: $("#legend"), card: $("#ecard"), strip: $("#strip"), stage: $("#bstage"),
      note: $("#stagenote"), live: $("#live"),
      _map: null, _side: null, _zoom: null,
      onMap(fn) { this._map = fn; }, onSide(fn) { this._side = fn; }, zoom(fn) { this._zoom = fn; },
      /** A tab that fetches its data shows a loader over the stage until its map is drawn. */
      busy(on) { this.stage.classList.toggle("busy", on); },
    };
    // The zoom level lives in each tab's map (map.zoomBy), so it carries on from wherever the camera flew.
    $("#zin").addEventListener("click", () => ui._zoom?.(1.4));
    $("#zout").addEventListener("click", () => ui._zoom?.(1 / 1.4));

    // ---- map chips: maps this team played, with how many tendencies each has ----
    const pool = rep.pool || [], insights = rep.insights || []; // an empty report (no games match the filters) has neither
    const perMap = Object.fromEntries(pool.map((p) => [p.map, insights.filter((i) => i.map === p.map).length]));
    const chips = $("#mapchips");
    const setChip = (m) => chips.querySelectorAll("button").forEach((b) => {
      b.classList.toggle("on", b.dataset.m === m);
      if (b.dataset.m === m) chips.scrollTo({ left: b.offsetLeft - chips.offsetWidth / 2 + b.offsetWidth / 2, behavior: "smooth" });
    });
    chips.innerHTML = `<button type="button" data-m="">All maps</button>` + pool.map((p) => `<button type="button" data-m="${p.map}"
      class="${perMap[p.map] ? "has" : ""}" title="${p.games} map${p.games === 1 ? "" : "s"} played">${esc(title(p.map))}${perMap[p.map] ? `<sup>${perMap[p.map]}</sup>` : ""}</button>`).join("");
    chips.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { setChip(b.dataset.m); ui._map?.(b.dataset.m); }));
    setChip(oneOf(params.get("map"), pool.map((p) => p.map), ""));

    ui.setSide = segment($("#sides"), SIDES, oneOf(params.get("side"), SIDES, "both"), (k) => ui._side?.(k), "small");
    ui.setMap = (m) => setChip(m || "");
    const chipBadges = (badges) => chips.querySelectorAll("button[data-m]").forEach((b) => {
      if (!b.dataset.m) return;
      const v = badges ? badges[b.dataset.m] : perMap[b.dataset.m];
      b.querySelector("sup")?.remove();
      if (v) b.insertAdjacentHTML("beforeend", `<sup>${esc(String(v))}</sup>`);
      b.classList.toggle("has", !!v);
    });
    ui.setBadges = chipBadges;

    // When filters are on, say so where the numbers are read, with a way out.
    const fnames = [
      ...filters.opponents.map((id) => `vs ${tf.opponents.find((o) => o.id === id)?.name || id}`),
      ...filters.events.map((e) => e.replace(/^VCT [^-]+ - /, "")),
      ...filters.patches.map((p) => `patch ${p}`),
    ];
    const filterBanner = fnames.length ? `<div class="fbanner"><span><b>Filtered:</b> every number is recomputed for ${esc(fnames.join(", "))}.</span>
      <button type="button" data-clear-filters>Clear</button></div>` : "";
    ui.rail.addEventListener("click", (e) => { if (e.target.closest("[data-clear-filters]")) navigate({ opponents: [], patches: [], events: [] }, { keepTab: true }); });

    // ---- tabs ----
    function showTab(k) {
      disposeTab();
      tip.hide();
      tab = k;
      setParams({ tab: k === "briefing" ? null : k });
      if (rep.empty) return showEmpty();
      ui.card.classList.remove("in");
      ui.stage.classList.remove("carded");
      ui.note.classList.remove("on");
      ui.legend.innerHTML = "";
      ui._map = ui._side = ui._zoom = null;
      ui.note.classList.remove("amber");
      ui.live.classList.remove("in");
      ui.strip.className = "strip";
      ui.busy(false);
      // A short fade on the parts a tab redraws, so switching reads as a change rather than a flicker.
      for (const n of [ui.rail, ui.stage, ui.strip]) { n.classList.remove("tabin"); void n.offsetWidth; n.classList.add("tabin"); }
      if (k === "operator" || k === "utility") {
        // Clear the previous tab's map and strip, so nothing stale shows while this one loads.
        ui.svg.innerHTML = ""; ui.hud.innerHTML = ""; ui.strip.innerHTML = ""; ui.busy(true);
      }
      if (k === "operator") {
        ui.rail.scrollTop = 0;
        disposeTab = renderOperator(ui, { team, filters, params: new URLSearchParams(location.search), setParams, tip, filterBanner });
        return;
      }
      if (k === "utility") {
        ui.rail.scrollTop = 0;
        disposeTab = renderUtility(ui, { team, filters, params: new URLSearchParams(location.search), setParams, tip, filterBanner });
        return;
      }
      if (k === "briefing") {
        ui.setSide(oneOf(new URLSearchParams(location.search).get("side"), SIDES, "both"));
        ui.legend.innerHTML = `<span><i class="dia" style="--c:var(--def)"></i>Utility habit spot</span><span><i style="--c:transparent;border:2px solid var(--def)"></i>Gun choice, usual area</span>
          <span><i class="zone"></i>Bomb site · their plant count</span><span style="color:var(--faint)">Blue = defense, red = attack</span>`;
        disposeTab = renderBriefing(ui, { rep, params: new URLSearchParams(location.search), setParams, tip, goTab, filterBanner });
      } else {
        ui.rail.scrollTop = 0;
        ui.setSide(oneOf(new URLSearchParams(location.search).get("side"), SIDES, "both"));
        disposeTab = renderPool(ui, { rep, params: new URLSearchParams(location.search), setParams, tip, goTab, filterBanner });
      }
    }
    /** No games match the filters: say so on every tab, with the way out (the Filters drawer stays usable too). */
    function showEmpty() {
      ui.svg.innerHTML = ""; ui.hud.innerHTML = ""; ui.strip.innerHTML = ""; ui.legend.innerHTML = "";
      ui.rail.innerHTML = `<div class="rail-head"><div class="k">No games</div><h2>${esc(rep.name)}</h2></div>${filterBanner}
        <div class="empty-note"><p>No games match these filters${nFilters ? ", so there is nothing to compare." : "."}</p>
          ${nFilters ? `<p style="margin-top:12px"><button type="button" class="fbtn" data-clear-filters>Clear filters</button>
            or open Filters and keep fewer.</p>` : ""}</div>`;
      disposeTab = () => {};
    }
    function goTab(target) {
      const { tab: k, ...rest } = target;
      setParams(rest);
      setTabUI(k);
      showTab(k);
    }
    const setTabUI = segment($("#tabs"), TABS, tab, showTab);

    // ---- filters drawer (opponents, patch, event: they change the analysis, so they refetch) ----
    const drawer = $("#drawer");
    const group = (key, label, opts) => opts.length ? `<h4>${label}</h4>` + opts.map((o) => `<label><input type="checkbox" data-f="${key}" value="${esc(o.v)}"
      ${filters[key].includes(o.v) ? "checked" : ""}>${esc(o.l)}${o.n != null ? `<small>${o.n} rds</small>` : ""}</label>`).join("") : "";
    drawer.innerHTML = `<header><b>Filters</b><button class="fbtn" type="button" id="dclose">Close</button></header>
      <div class="body">
        <p style="color:var(--dim);font-size:13px;margin-top:8px">These change the analysis itself: every rate and comparison is recomputed for the matches you keep.</p>
        ${group("opponents", "Opponents", tf.opponents.map((o) => ({ v: o.id, l: o.name, n: o.rounds })))}
        ${group("events", "Event", tf.events.map((e) => ({ v: e, l: e })))}
        ${group("patches", "Patch", tf.patches.map((p) => ({ v: p, l: `Patch ${p}` })))}
      </div>
      <footer><button type="button" id="dclear">Clear all</button><button type="button" class="apply" id="dapply">Apply</button></footer>`;
    const toggleDrawer = (open) => drawer.classList.toggle("open", open);
    $("#fbtn").addEventListener("click", () => toggleDrawer(!drawer.classList.contains("open")));
    drawer.querySelector("#dclose").addEventListener("click", () => toggleDrawer(false));
    drawer.querySelector("#dclear").addEventListener("click", () => navigate({ opponents: [], patches: [], events: [] }, { keepTab: true }));
    drawer.querySelector("#dapply").addEventListener("click", () => {
      const pick = (k) => [...drawer.querySelectorAll(`input[data-f="${k}"]:checked`)].map((i) => i.value);
      navigate({ opponents: pick("opponents"), patches: pick("patches"), events: pick("events") }, { keepTab: true });
    });

    onKey = (e) => {
      if (e.target.closest?.("input, textarea") || !document.getElementById("palette").hidden || e.metaKey || e.ctrlKey) return;
      const i = ["1", "2", "3", "4"].indexOf(e.key);
      if (i >= 0) { setTabUI(TABS[i][0]); showTab(TABS[i][0]); }
    };
    addEventListener("keydown", onKey);

    showTab(tab);
  }
}

// The match strip: a finding map by map, oldest to newest, with the typical rate as a line and the forecast for the
// next time as an outlined bar. It answers "is this still true?", which one rate over a whole season can't.
import { baseLabel } from "./evidence.js";
import { esc } from "./overview.js";

const pct = (v) => `${Math.round(v * 100)}%`;
const title = (s) => String(s || "").replace(/\b\w/g, (c) => c.toUpperCase());
const SHOWN = 14; // bars that fit the evidence card; older maps are counted in the note
const day = (d) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });

/** "rising" when the forecast lands further from typical than their rate so far: the recent maps are clearly more extreme
 * than the average, because every forecast is otherwise pulled toward typical. */
export function trend(ev) {
  if (ev.next == null || ev.base == null) return null;
  const away = Math.sign(ev.rate - ev.base);
  return away && (ev.next - ev.rate) * away >= 0.01 ? (away > 0 ? "rising" : "rarer") : null;
}
export const TREND_TEXT = { rising: "▲ rising", rarer: "▼ rarer lately" };

/** What to expect next time, and why it isn't simply the rate so far. */
function nextText(ev) {
  const t = trend(ev), next = pct(ev.next), rate = pct(ev.rate);
  if (t) return `about <b>${next}</b>. That is ${t === "rising" ? "above" : "below"} their ${rate} so far, because recent maps count more.`;
  if (next === rate) return `about <b>${next}</b>, the same as so far.`;
  return `about <b>${next}</b>, not ${rate}: unusual rates tend to drift back toward typical.`;
}

/** Returns the strip's element, or null for a finding without per-match counts. */
export function matchStrip(ev, { side = ev.side } = {}) {
  if (!ev.matches?.length) return null;
  const shown = ev.matches.slice(-SHOWN), older = ev.matches.length - shown.length;
  const node = document.createElement("div");
  node.className = `mstrip${side === "attacker" ? " atk" : ""}`;
  const what = (m) => `${day(m.date)} vs ${m.opp}: ${m.k} of ${m.n}`;
  const dated = (i) => i === 0 || (i === shown.length - 1 && i > 1); // first and last; two bars leave room for one date
  const base = ev.base != null ? `<div class="ms-base" style="bottom:${ev.base * 100}%"></div>` : "";
  node.innerHTML = `
    <div class="ms-head"><span>Map by map${older ? ` · last ${shown.length} of ${ev.matches.length}` : ""}</span>${
      ev.base != null ? `<span class="ms-key"><i></i>${esc(baseLabel(ev))}</span>` : ""}</div>
    <div class="ms-plot">${base}${shown.map((m, i) => `<button type="button" class="ms-col" data-i="${i}" aria-label="${esc(what(m))}">
      <i style="height:${(m.k / m.n) * 100}%"></i>${dated(i) ? `<span>${day(m.date)}</span>` : ""}</button>`).join("")}${
      ev.next != null ? `<div class="ms-col next"><i style="height:${ev.next * 100}%"></i><span>Next</span></div>` : ""}</div>
    <p class="ms-say" aria-live="polite"></p>`;
  const say = node.querySelector(".ms-say");
  const rest = ev.next != null ? `<b>Next time on ${esc(title(ev.map))}:</b> ${nextText(ev)}` : "Each bar is one map they played.";
  say.innerHTML = rest;
  node.querySelectorAll("button.ms-col").forEach((b) => {
    const m = shown[+b.dataset.i];
    const on = () => { say.innerHTML = `<b>${day(m.date)} vs ${esc(m.opp)}:</b> ${m.k} of ${m.n} ${esc(ev.unit)} (${pct(m.k / m.n)})`; };
    const off = () => { say.innerHTML = rest; };
    b.addEventListener("mouseenter", on); b.addEventListener("focus", on);
    b.addEventListener("mouseleave", off); b.addEventListener("blur", off);
  });
  return node;
}

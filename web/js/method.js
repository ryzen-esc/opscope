// How it works: where the numbers come from, how to read a finding, the rules behind every comparison, what each
// view is built from, how the landing estimates were checked, and where the data stops. Every figure is live.
import { evidenceBar } from "./evidence.js";
import { countUp, onEnter, reveals, splitIn } from "./motion.js";
import { esc } from "./overview.js";

const pct = (v) => `${Math.round(v * 100)}%`;
const num = (v) => Number(v).toLocaleString("en-US");

/** One molly seen from above, to scale (thrower to real landing ≈ the typical 21 m, guess ≈ 7 m short). With victims:
 * the real landing and how far off the guess is. Without: the real landing is unknown and the guess is what is drawn. */
function throwSvg(hit) {
  const X = 34, LAND = 300, GUESS = 207, Y = 120;
  const cross = `<path d="M${GUESS - 9} ${Y - 9} L${GUESS + 9} ${Y + 9} M${GUESS + 9} ${Y - 9} L${GUESS - 9} ${Y + 9}" stroke="#00aeef" stroke-width="3.5" stroke-linecap="round"/>`;
  return `<svg viewBox="0 0 400 ${hit ? 262 : 196}" role="img" aria-label="${hit
    ? "A molly that burned three enemies: the real landing is known, and OpScope's guess is about 7 metres short of it"
    : "A molly that burned no one: the real landing is unknown, so OpScope's guess is what the Utility tab draws"}">
    <line x1="${X + 12}" y1="${Y}" x2="380" y2="${Y}" stroke="#4d5b69" stroke-width="1.5" stroke-dasharray="6 6"/>
    <path d="M372 ${Y - 6} L382 ${Y} L372 ${Y + 6}" fill="none" stroke="#4d5b69" stroke-width="1.5"/>
    <text x="110" y="${Y - 12}" class="hw-s">aim</text>
    ${hit ? `<circle cx="${LAND}" cy="${Y}" r="36" fill="rgba(245,180,60,.18)" stroke="#f5b43c" stroke-width="1.5"/>
      <circle cx="${LAND - 14}" cy="${Y - 10}" r="5.5" fill="#f2545b"/><circle cx="${LAND + 14}" cy="${Y + 12}" r="5.5" fill="#f2545b"/><circle cx="${LAND + 4}" cy="${Y - 20}" r="5.5" fill="#f2545b"/>
      <text x="${LAND}" y="${Y - 60}" class="hw-l" text-anchor="middle">Real landing</text>
      <text x="${LAND}" y="${Y - 44}" class="hw-s" text-anchor="middle">the 3 enemies it burned</text>`
    : `<circle cx="${LAND}" cy="${Y}" r="36" fill="none" stroke="#4d5b69" stroke-width="1.5" stroke-dasharray="4 5"/>
      <text x="${LAND}" y="${Y + 6}" class="hw-q" text-anchor="middle">?</text>
      <text x="${LAND}" y="${Y - 60}" class="hw-l" text-anchor="middle">Real landing</text>
      <text x="${LAND}" y="${Y - 44}" class="hw-s" text-anchor="middle">unknown: nobody was burned</text>`}
    <circle cx="${X}" cy="${Y}" r="10" fill="#06080b" stroke="#8796a5" stroke-width="2"/>
    <text x="${X - 8}" y="${Y + 34}" class="hw-l">Thrower</text>
    ${cross}
    <text x="${GUESS}" y="${Y + 34}" class="hw-l hw-b" text-anchor="middle">OpScope's guess</text>
    <text x="${GUESS}" y="${Y + 51}" class="hw-s" text-anchor="middle">${hit ? "checked against the burn" : "what the Utility tab draws"}</text>
    ${hit ? `<path d="M${GUESS} ${Y + 70} V${Y + 78} H${LAND} V${Y + 70}" fill="none" stroke="#00aeef" stroke-width="1.5"/>
      <text x="${(GUESS + LAND) / 2}" y="${Y + 96}" class="hw-s hw-b" text-anchor="middle">7 m off</text>
      <path d="M${X} ${Y + 104} V${Y + 112} H${LAND} V${Y + 104}" fill="none" stroke="#8796a5" stroke-width="1.5"/>
      <text x="${(X + LAND) / 2}" y="${Y + 128}" class="hw-s" text-anchor="middle">21 m off if drawn at the thrower</text>` : ""}
  </svg>`;
}

export function renderMethod(app, { m, go }) {
  const disposers = [];
  const F = m.forecast, pts = (v) => Math.round(v * 100);
  const p = m.pipeline, r = m.rules, L = m.landing, ex = m.example;
  const steps = [
    ["Read", p.series, "series", `of GRID match events, ${num(p.events)} in all, streamed straight from the compressed files. Nothing is unpacked to disk.`],
    ["Correct", p.rollbacks, "events undone", `by GRID's own corrections (it re-sends history with new IDs), including ${num(p.cancelled_maps)} cancelled map starts.`],
    ["Rebuild", p.rounds, "rounds", `on ${num(p.maps)} maps, each map's round count matching its official score; ${num(p.casts)} ability casts, ${(p.precise_share * 100).toFixed(1)}% with precise positions.`],
    ["Compare", null, "same tier, same season", `Each team against the typical other team in its own tier and season, on the same map and side. Tiers and seasons play different metas, so they are never mixed.`],
    ["Show", null, "k of n", "Every finding with its sample, its 95% range and what it is compared with, so a coach can check it instead of trusting it."],
  ];

  app.innerHTML = `
  <section class="hw-hero">
    <div class="kicker">How it works</div>
    <h1 id="hwTitle">Scouting you can check</h1>
    <p class="sub">OpScope reads every recorded event of ${num(p.series)} pro VALORANT series (${esc(m.summary.first)} to
      ${esc(m.summary.last)}) and turns them into scouting a coach can check: every number shows the rounds behind it, and
      every team is compared with other teams in its own tier and season.</p>
  </section>

  <section class="chead"><div class="num">01 · The pipeline</div><h2>From raw events to a finding</h2></section>
  <ol class="hw-pipe">${steps.map(([h, v, unit, d], i) => `<li class="reveal" style="transition-delay:${i * 90}ms">
    <div class="hw-n">0${i + 1}</div><h3>${h}</h3>
    <div class="hw-v">${v == null ? `<span class="hw-word">${esc(unit)}</span>` : `<span data-to="${v}">0</span><small>${esc(unit)}</small>`}</div>
    <p>${esc(d)}</p></li>`).join("")}</ol>

  ${ex ? `<section class="chead"><div class="num">02 · Reading a finding</div><h2>One bar, four facts</h2>
    <p>Every finding in OpScope carries the same evidence bar. Here is a real one for ${esc(m.example_team)}.</p></section>
  <section class="hw-read reveal">
    <div class="hw-quote">${ex.text}</div>
    <div class="hw-anat" id="hwAnat"></div>
    <ol class="hw-keys">
      <li><b class="hw-k">1</b><div><h4>The dot: what they did</h4><p>${pct(ex.rate)}: ${ex.k} of ${ex.n} ${esc(ex.unit)}. The sample is always shown, so 3 of 4 never passes for a habit.</p></div></li>
      <li><b class="hw-k">2</b><div><h4>The band: how sure we are</h4><p>The 95% range, ${pct(ex.lo)} to ${pct(ex.hi)}: where their true rate plausibly sits, given ${ex.n} ${esc(ex.unit)} (a Wilson interval). Fewer rounds, wider band.</p></div></li>
      <li><b class="hw-k">3</b><div><h4>The tick: what is normal</h4><p>The ${esc(ex.peers)}: ${pct(ex.base)}. The median of every other team's own rate on the same map and side, so one extreme team can't move it.</p></div></li>
      <li><b class="hw-k">4</b><div><h4>Why it is listed</h4><p>The whole band is clear of the tick, with at least ${r.min_sample} ${esc(ex.unit)}. If the band touched the tick, OpScope would say nothing.</p></div></li>
    </ol>
  </section>` : ""}

  <section class="chead"><div class="num">03 · The rules</div><h2>Behind every number</h2></section>
  <div class="hw-grid">
    ${[
      [ex ? `“${ex.k} of ${ex.n} ${ex.unit}”` : "“k of n rounds”", `The evidence: how often it happened and out of how many chances. Small samples are still shown with their count, but nothing on fewer than ${r.min_sample} rounds is called out.`],
      ["Typical team", `The median of every other team's own rate in the same tier and season, on the same map and side. A team needs ${r.typical_min_rounds}+ rounds to count, and at least ${r.typical_min_teams} teams must qualify; otherwise the comparison is the pooled rate of all other rounds, and the page says so.`],
      ["Season by season", "VCT 2025, Game Changers 2025 and Game Changers 2026 are compared only with themselves. A team that played two seasons is compared with each, weighted by its rounds in each."],
      ["Listed only when clear", `A tendency needs its whole 95% range clear of the typical rate and at least ${r.min_sample} rounds. The same rule flags a side on the Map pool tab.`],
      ["Ranked by the gap", "Tendencies are ranked by the distance between the range and the typical rate, so the top ones are both unusual and well supported. #1 is the most unusual."],
      ["Rosters", "Each team's latest roster in the data is shown. Tendencies about players who later left are marked and kept out of the game plan."],
    ].map(([h, d], i) => `<div class="hw-card reveal" style="transition-delay:${(i % 3) * 80}ms"><h4>${esc(h)}</h4><p>${esc(d)}</p></div>`).join("")}
  </div>

  ${F ? `<section class="chead"><div class="num">04 · Track record</div><h2>What happened next</h2>
    <p>A scouting report describes the past, and a coach plans for the next match. So OpScope went back to every match,
      listed its findings from earlier matches only, and checked them against what the team then did.</p></section>
  <section class="hw-next reveal">
    <div class="hw-nchart" role="table" aria-label="Average rate per kind of finding: scouted, forecast and what happened next">
      <div class="hw-nkey"><span><i class="s"></i>Scouted so far</span><span><i class="f"></i>OpScope's forecast</span><span><i class="a"></i>What happened next</span><span><i class="t"></i>Typical</span></div>
      ${F.kinds.map((k) => `<div class="hw-nrow" role="row"><b role="rowheader">${esc(k.kind)}</b>
        <div class="hw-ntrack" role="cell" aria-label="scouted ${pct(k.avg_raw)}, forecast ${pct(k.avg_forecast)}, happened ${pct(k.avg_actual)}, typical ${pct(k.avg_typical)}">
          <u style="left:${k.avg_actual * 100}%;width:${(k.avg_raw - k.avg_actual) * 100}%"></u>
          <i class="t" style="left:${k.avg_typical * 100}%"></i><i class="s" style="left:${k.avg_raw * 100}%"></i>
          <i class="a" style="left:${k.avg_actual * 100}%"></i><i class="f" style="left:${k.avg_forecast * 100}%"></i></div>
        <span class="hw-nnum" role="cell">${pct(k.avg_raw)} → <b>${pct(k.avg_actual)}</b><small>forecast ${pct(k.avg_forecast)}</small></span></div>`).join("")}
      <div class="hw-nrow hw-naxis" aria-hidden="true"><b></b><div class="hw-ntrack">${[0, 25, 50, 75, 100].map((v) => `<span style="left:${v}%">${v}%</span>`).join("")}</div><span></span></div>
    </div>
    <div class="hw-nsay">
      <h4>Teams drift back toward normal</h4>
      <p>Whatever stands out in a scouting report tends to be less extreme next time. So each finding also shows a forecast: their
        rate with recent maps counted more, pulled toward the typical team by as much as past findings of that kind were.</p>
      <h4>Checked on seasons it never saw</h4>
      <p>The settings come from ${esc(F.tuned_on)} alone. This chart is ${esc(F.tested_on.join(" and "))}: ${num(F.all.matches)} forecasts over ${num(F.all.rounds)} rounds.
        The forecast's typical miss was <b>${pts(F.all.miss_forecast)} points</b>, against ${pts(F.all.miss_raw)} for repeating the scouted rate and
        ${pts(F.all.miss_typical)} for assuming a typical team. Some miss is unavoidable: one side of one map is only about ${Math.round(F.all.rounds / F.all.matches)} rounds.</p>
    </div>
  </section>` : ""}

  <section class="chead"><div class="num">05 · The views</div><h2>What each page is built from</h2></section>
  <div class="hw-grid hw-views">
    ${[
      ["Overview & Briefing", [
        "Each ranked tendency becomes one short suggestion, written from your side: their defense is your attack.",
        "For Cloud9's own rosters the same tendencies become a predictability check: what an opponent scouting Cloud9 would see.",
        "Suggestions follow simple, readable rules and always cite the evidence. They are prompts for preparation, not orders."]],
      ["Operator", [
        "Who has the gun: every player's inventory at the end of the buy phase. “Survived” uses the inventory at round end, once per round.",
        "Pickups aren't recorded, so one is inferred when someone who didn't buy the gun deals damage with it.",
        "A dot is one recorded moment of the holder: dealing damage, taking damage or using an ability, about ±1–4 m. GRID has no missed shots and no movement, so quiet rounds leave gaps.",
        `Early setup: the first position in the first ${r.setup_window_s} s, from 0 (defender spawn) to 1 (attacker spawn), ranked against other teams' setups on that map and side.`,
        "Win rate with and without the gun is compared within full buys only, so eco rounds don't skew it."]],
      ["Utility", [
        "Where the player stood when casting, from the ability supplement (movement sampled 5 times a second; once a second in VCT Americas 2025, so a moving player can be a few metres off there).",
        `Habit spots: casts within ${r.spot_radius_m} m count as one spot, counted in rounds the player was on that agent, so a rarely played agent can't look like a strong habit.`,
        "Some utility is always placed the same way (a Viper wall lineup), so a habit is only a tendency when it is more predictable than the typical player with the same ability on that map and side.",
        "Where utility lands is not recorded: thrown utility shows its aim line, and damaging utility gets a checked landing estimate (below)."]],
      ["Map pool", [
        "Round wins on attack and defense, per map, against the typical team on that same map and side.",
        "Pistols are rounds 1 and 13. Comps are the five agents in each map's first round.",
        "GRID has no veto data, so this is the maps a team played, not its picks or bans."]],
      ["Sites and named areas", [
        `Bomb sites come from clustering ${num(m.sites.plants)} plant positions on ${m.sites.maps} maps.`,
        `Area names (A Site, B Main, Mid Courtyard…) come from valorant-api.com, which uses the same coordinates as GRID. A spot within ${r.site_radius_m} m of a site centre is named after the site.`,
        "The site letter is reliable; the exact area is a best guess near borders, because each callout is a single point."]],
      ["Maps", [
        "Outlines are traced from the official minimap images and placed with each map's public minimap transform, then turned so attackers start at the bottom.",
        "GRID's x and y sit on the minimap with the axes swapped; every layer goes through the same transform, so dots, sites and spawns line up."]],
    ].map(([h, items], i) => `<div class="hw-card reveal" style="transition-delay:${(i % 3) * 80}ms"><h4>${esc(h)}</h4><ul>${items.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>`).join("")}
  </div>

  <section class="chead"><div class="num">06 · Landing estimates</div><h2>Where utility lands, checked</h2>
    <p>GRID doesn't record where utility lands. But damaging utility leaves evidence: the players it hurts were standing where it landed.</p></section>
  <section class="hw-land">
    <figure class="hw-throw reveal">
      <div class="hw-panels">
        <div class="hw-panel"><div class="hw-ph"><b>A molly that hurt someone</b><span>so the guess can be checked</span></div>${throwSvg(true)}</div>
        <div class="hw-panel"><div class="hw-ph"><b>A molly that hurt no one</b><span>the guess is all there is</span></div>${throwSvg(false)}</div>
      </div>
      <figcaption>
        <p><b>The blue ✕ is OpScope's guess of where the molly landed</b>, made only from what GRID records for every throw: where the
          thrower stood, which way they aimed, and how far that ability usually flies at that angle. The molly does not land there; it is
          an answer that can be checked whenever the molly burned someone (the first drawing), and the only landing spot there is
          when it burned no one (the second).</p>
        <p><b>Why guess at all?</b> Only ${num(L.pairs)} of ${num(L.throws)} throws of these abilities (about 1 in
          ${Math.round(L.throws / L.pairs)}) hurt anyone. The rest were thrown to clear a corner or stall a push, and nothing records where
          they landed. The throws that did hurt someone are the answer key: OpScope learns from them how far each ability flies,
          checks the guess on matches it never saw, then draws every throw at its guess.</p>
        <p><b>Why the guess is closer:</b> utility flies where it is aimed (only 2–3 m to the side of the aim line), and each ability
          thrown at a given angle travels about the same distance. The thrower's spot is off by the whole throw.</p></figcaption>
    </figure>
    <div class="hw-lhead reveal">
      <div><div class="hw-v"><span data-to="${L.median_cast_m}" data-dec="1">0</span><i class="hw-unit">m</i><small>Drawn where it was thrown</small></div></div>
      <div class="hw-arrow">→</div>
      <div><div class="hw-v" style="color:var(--def)"><span data-to="${L.median_model_m}" data-dec="1">0</span><i class="hw-unit">m</i><small>Drawn at OpScope's guess</small></div></div>
      <p>How far the drawn spot typically is from where the utility really landed (the middle of the players it damaged),
        in metres. Measured on ${L.test_series} matches held out from fitting (${num(L.test_casts)} casts). A fixed distance
        along the aim misses by ${L.median_fixed_m} m.</p>
    </div>
    <ol class="hw-how">
      <li>Each molly, nanoswarm, shock dart or similar cast is paired with the damage that player later did with that ability in the round (${num(L.pairs)} casts). The victims' median position stands in for the landing.</li>
      <li>Utility lands along the aim (the typical sideways miss is 2–3 m), so the model is just how far along the aim this ability lands for this aim angle: the median, in 5° bins.</li>
      <li>Estimates are shown only for the ${L.abilities} abilities this improves. Smokes, alarmbots and cameras deal no damage, so they can't be checked and stay at the cast spot. Turrets hit players about 23 m away, so their victims say where enemies were, not where the turret was.</li>
    </ol>
    <div class="hw-table reveal" role="table" aria-label="Typical miss per ability">
      <div class="hw-tr hw-th" role="row"><span role="columnheader">Ability</span><span role="columnheader">Test casts</span><span role="columnheader">Typical miss: thrower's spot vs guess</span></div>
      ${(() => { const max = Math.max(...L.by_ability.map((a) => a.cast)); return L.by_ability.map((a) => `<div class="hw-tr" role="row">
        <span role="cell">${esc(a.ability)}</span><span role="cell" class="mono">${num(a.n)}</span>
        <span role="cell" class="hw-pair"><i class="c" style="width:${(a.cast / max) * 100}%"><em>${a.cast} m</em></i><i class="e" style="width:${(a.model / max) * 100}%"><em>${a.model} m</em></i></span></div>`).join(""); })()}
      <p class="hw-legend"><i class="c"></i>Thrower's spot <i class="e"></i>OpScope's guess · shorter is better</p>
    </div>
  </section>

  <section class="chead"><div class="num">07 · Limits</div><h2>Where the data stops</h2></section>
  <div class="hw-grid">
    ${[
      ["Positions only at events", "There is no continuous movement: a player's position exists only when they deal or take damage or use an ability. Pages always say how many rounds they cover."],
      ["Landing spots are estimates", "Only for damaging utility, and checked as above. Everything else is drawn where it was cast."],
      ["Rosters change", "Cloud9 (VCT Americas 2025) and Cloud9 GC (Game Changers NA 2026) are separate teams here, and so are other eras."],
      ["Buy types", `By total team loadout: eco under ${num(r.eco_below)}, full buy at ${num(r.full_from)} and up; rounds 1 and 13 are pistols.`],
      ["What GRID recorded", "The data covers the 2025–2026 events in the hackathon set. Matches GRID didn't record aren't included, and there is no veto data."],
      ["Small samples", "Ranges are wide on few rounds and OpScope stays quiet rather than guess. More maps played means narrower ranges and more findings."],
    ].map(([h, d], i) => `<div class="hw-card reveal" style="transition-delay:${(i % 3) * 80}ms"><h4>${esc(h)}</h4><p>${esc(d)}</p></div>`).join("")}
  </div>

  <section class="cta"><div><div class="kicker">Built with</div><h2>Python, pandas, Starlette, plain JS</h2>
    <p>Built in PyCharm with Junie and JetBrains AI Assistant, and Claude Code. Match data © GRID eSports GmbH and Riot Games, Inc.;
      ability supplement © Cloud9 Esports, Inc. Map outlines are traced from the official minimaps via valorant-api.com.
      VALORANT is © Riot Games, Inc.; OpScope is not endorsed by Riot Games.</p></div>
    <a class="btn" href="#" id="hwBack">Back to the scouting report →</a></section>
  <div class="foot">OPSCOPE · Full method and validation: METHODOLOGY.md in the repository</div>`;

  splitIn(app.querySelector("#hwTitle"));
  disposers.push(reveals(app));
  app.querySelectorAll("[data-to]").forEach((n) => disposers.push(onEnter(n, () => {
    const dec = +(n.dataset.dec || 0);
    countUp(n, +n.dataset.to, { ms: 1400, fmt: (v) => (dec ? v.toFixed(dec) : num(Math.round(v))) });
  })));
  if (ex) {
    const host = app.querySelector("#hwAnat");
    const b = evidenceBar(ex, { side: ex.side, labels: false });
    host.append(b.node);
    // Numbered markers matching the list below: 1 (dot) and 3 (tick) above the bar, 2 (band) below it, plus a scale.
    // Dot and tick both sit above the bar: the one on the left gets its label on its left, so the two never collide.
    const pins = [[ex.rate, `up${ex.rate < ex.base ? " flip" : ""}`, pct(ex.rate)], [(ex.lo + ex.hi) / 2, "down", `${pct(ex.lo)}–${pct(ex.hi)}`],
      [ex.base, `up${ex.base <= ex.rate ? " flip" : ""}`, `typical ${pct(ex.base)}`]];
    host.insertAdjacentHTML("beforeend", pins.map(([v, d, label], i) => `<span class="hw-pin ${d}" style="left:${v * 100}%"><b class="hw-k">${i + 1}</b>${label}</span>`).join("")
      + `<div class="hw-scale">${[0, 25, 50, 75, 100].map((v) => `<span style="left:${v}%">${v}%</span>`).join("")}</div>`);
    disposers.push(onEnter(host, () => b.play(200)));
  }
  app.querySelector("#hwBack").addEventListener("click", (e) => { e.preventDefault(); go("overview"); });
  return () => disposers.forEach((d) => d());
}

# OpScope — context for Claude Code

Eli's entry in the **Cloud9 x JetBrains "Sky's The Limit" Hackathon 2026** (Devpost: cloud9.devpost.com),
**Category 1: VALORANT Tactical Scouting, Utility Placement & Operator Profiler**.
**Deadline: Jan 12, 2027, 11:00am PT** (aim to submit by Jan 9). Judging Jan 27–Feb 3, 2027.
Public repo: **https://github.com/ryzen-esc/opscope**.

## Where things stand (checkpoint: Dec 22, 2026)
- **Dec 22 (Opus 5.6; reviewed by Eli Dec 22, on local branch `next-match-forecast`, not pushed):** next-match forecast (`analytics/forecast.py`),
  the map-by-map strip on every finding (`web/js/matches.js`: Briefing card, Overview steps; "▲ rising" tag in the rail) and
  How it works section 04 "What happened next". METHODOLOGY section 9 has the validation. Existing rates, ranks and plan numbers
  are unchanged. A first Operator tab load takes 5–8× less CPU time, a report 1.3–2× less (see "Speed" below). 96 tests. Site "tells" were tried and
  **dropped** (they describe the map, not the team: METHODOLOGY section 9); don't rebuild them without beating that check.
- **The web app is the product; Streamlit is retired (Dec 3).** Analytics and numbers are unchanged since the redesign,
  except one approved fix (Nov 24): `stats.wilson` is exact at k = 0 / k = n, which removed fake "0 of n vs typical 0%"
  findings (C9 unaffected; doc figures unchanged). Everything through `9829e26` is
  pushed; the Dec 3 Map pool / How it works review fixes are local only. Ask Eli before pushing anything new.
- **Plan** (approved by Eli; full text in `/Users/eli/.claude/plans/a-look-good-as-expressive-riddle-of-d17ce326-734c-4f59-8f9c-47ddc1d32f21.md`):
  1. ✅ Accurate maps (official minimap frame + traced minimaps). 2. ✅ JSON API + local server. 3. ✅ Overview story.
  4. ✅ Dashboard + Briefing tab. 5. ✅ Operator tab + round clock. 6. ✅ Utility tab.
  7. ✅ Map pool tab (Eli picked layout "B · list + map" from 4 mockups, Nov 24). ✅ How it works page (Nov 24, reviewed).
     ✅ Polish (Nov 24, awaiting Eli's review): stage loader, narrow layouts, keyboard help, fades.
  8. ✅ Retire Streamlit (Dec 3): `app.py`, `views/`, `src/opscope/ui/`, `.streamlit/`, `assets/` (duplicate icon),
     `tests/test_app.py`, streamlit + plotly removed; `maps.py` keeps only `spawns` and `aggression`; PyCharm's "OpScope
     app" run config starts `opscope.server`; README, METHODOLOGY, DEVPOST, DEMO_SCRIPT (rewritten for the web app),
     the checklist and `.junie/guidelines.md` describe the web app. Fresh-clone check passed Dec 3 (setup steps without a
     cache, two-series build, every view renders with traced minimaps, no console errors). Map pool / How it works /
     polish reviewed Dec 3 (4 fixes); demo dry run done Dec 3 at 1400×900 (map no longer runs under the card/panel; tips in
     the script). **Next:** Eli's part (play-test, screenshots, video, Devpost).
- **Eli's review style:** he reviews each step in Chrome (`http://127.0.0.1:8000/…`) and sends screenshots of anything
  confusing. Every question so far was a real gap (see "Lessons" below); answer from the data, then offer the fix.
- **Left for Eli (`notes/SUBMISSION_CHECKLIST.md`):** play-test, screenshots (after the redesign), demo video from
  `notes/DEMO_SCRIPT.md` (rewritten for the web app Dec 3), Devpost from `notes/DEVPOST.md`.
- **Before submitting:** fresh clone in the scratchpad → `uv sync` → `uv run pytest` → small build
  (`--series 2748746 --series 2972877`) → `uv run opscope` renders every view; re-check every number quoted in the docs.

## The product: new web app (what judges will see)
`uv run opscope` (`server.py`) serves `web/` and the JSON API on **127.0.0.1:8000** only and opens a browser. Preview
config `opscope-web` in `/Users/eli/hackathon/.claude/launch.json`. Plain HTML/CSS/ES modules, no build step; Lenis
(MIT) vendored in `web/vendor/`. State lives in the URL (`?team=79&view=dashboard&tab=operator&map=haven&side=defender…`).
- **Overview** (`web/js/overview.js`): hero dossier (name, record/win rates counting up, roster, most-played map drawing
  in, quick picks), then the top 3 game-plan items told over a sticky map that flies to each spot with its evidence bar,
  then plan items 4–8 as rows (they open that finding in the dashboard), then "Open the dashboard". Items are labelled
  "Plan 01…" to match the dashboard's PLAN tags.
- **Dashboard** (`dashboard.js` frame): tabs Briefing · Operator · Utility · Map pool (keys 1–4), map chips (badge = tendencies
  / gun rounds / casts per tab), a "Show" side toggle, a Filters drawer (opponents/event/patch: these recompute the numbers;
  a banner says so), left rail, centre map, floating card/live panel, bottom strip/timeline.
  - **Briefing** (`briefing.js`): every tendency, numbered by **rank** (`#1` = most unusual and best supported; ranks don't
    change when filtering); `PLAN 0N` tag = its number in the overview. Selecting (click/↑↓) flies the map and opens an
    evidence card with the game-plan advice (self-scout: tip only) and a link to the Operator/Utility tab with filters set.
    Findings with no single spot say so. Bottom strip: plant share per site vs the **typical team** (same as the findings).
  - **Operator** (`operator.js`): weapon switch, rate vs typical, rate by map (click to switch), who holds it, first-shot
    timing, full-buy wins with/without (95% ranges), survived (per distinct gun round), early setup on the selected map
    (`maps[m].aggression`: percentile = share of other teams' setups the median is further forward than, flipped for
    attack since aggression runs 0 = defender spawn to 1 = attacker spawn; None on both sides or < 8 setups). Map + **round clock** (`timeline.js`: play/drag/←→, 1×/2×/4×,
    Build up / Moment = last 5 s). A **dot is one recorded moment of the holder**: they dealt damage, took damage or used
    an ability (GRID has no missed shots or movement), with whatever was in hand; same-tick events are merged and listed
    (a trade shows both). Kill lines = kills with the gun (ring = shooter, ✕ = victim). The map **overlays every round by
    time in round**: each dot names its round ("Round 1 of 6 here · map round 5 vs X, date · lost"), hover lights the round
    up with a path, "Watch one round" / click plays a single round with a list of what GRID recorded; ‹ › or [ ] step.
    Amber notes: 0 gun rounds ("that absence is the finding") or < 8.
  - **Utility** (`utility.js`): type (traps default, recon, smokes, stalls, flashes, all), phase, Cast spot / Landing (est.),
    aim lines (on by default for thrown utility), habit rings (4 m spots; each ring is sized to hold every cast counted, ①②③, click to zoom), **player chips** (whole roster
    that played the map; players with none of that utility greyed "no smokes here"; names in "Who uses what" also filter),
    legend toggles (top 8 abilities coloured, rest grouped grey). Clock starts at −0:30 (buy phase ~28.5 s; earlier casts
    sit at the start, real time in the tooltip). Same round labels / hover / watch-one-round as Operator.
  - **Map pool** (`pool.js`): rail = every map played, most played first, with record and compact attack/defense
    bars (round wins vs the **typical team on that map and side**, `insights.map_sides`, same comparison rule; ▲/▼ only
    when the 95% range clears it with 8+ rounds, the tendency rule). "All maps" = a summary in the stage (`.mp-sum`):
    overall round wins per side vs typical on the same maps (each map's typical rate weighted by the team's rounds there),
    then a card per side that stands out, strongest first (gap = range edge to typical); strip = recent form (last 10
    games, any map). Eli rejected a side-balance scatter for this view ("weird to look at": crossing lines). A map =
    minimap with each site's share of plants, card with both evidence bars + link to its tendencies in Briefing
    (clears the side so the count matches), strip = every game (date, score, opponent) and comps (first round's five
    agents). Chip badges = maps played. Pistols = rounds 1 and 13. GRID has no veto data: "maps played", never picks.
- **How it works** (`method.js`, `view=method`, data from `/api/method` = `present.method()`): hero, the pipeline
  (live counts: series, rollbacks, rounds…), "One bar, four facts" (a real finding, C9 Haven Op 30 of 80, with numbered
  markers on its evidence bar), the rules, what each view is built from, landing estimates (21.3 m → 6.9 m and a
  per-ability miss chart), limits, credits. Ported from `views/about.py` and updated for the web app. Buy thresholds
  are `operator.ECO_BELOW` / `FULL_FROM`. `motion.splitIn` groups characters per word (`.wd`), so big titles wrap
  between words.
- **Polish (Nov 24):** Operator/Utility clear the stage and show a loader (`ui.busy`, `.bstage.busy`) until their map is
  drawn. Under 980 px the board is one scrolling column (`.board-wrap` scrolls, `data-lenis-prevent`): controls, map
  (56vh), the card/live panel under it, rail, strip; under 640 px the top bar compacts (icon only, no ⌘K hint).
  Keyboard help = `keys.js` ("?" or the ? button; capture-phase handler swallows keys while open). Views and tabs fade
  in (opacity only: a transform would break the fixed board and drawer). `ui.segment`'s first-paint rAF keeps the
  latest choice (it used to reset Operator's side to "Both"). `insights.ABILITY_NAMES` fixes "Frag/ment".
- **Every overlay says how many maps it covers** (Eli asked why Lotus showed 134 rounds "if it's one game"): map headers on
  Briefing, Operator, Utility and Map pool read "13 maps · 18 Jan – 30 Aug 2025" (`ui.spanText`; payload `maps[m].span`
  from `present._span`, Briefing/Map pool from `pool[].history`). The live panels count the maps of the rounds they
  actually draw (`ui.spanOfRounds`), e.g. "2 rounds from 2 maps" for the Operator on Lotus.
- **Changed hands:** Operator round info carries `buyers` (everyone holding the gun at buy end). Watching one round, if
  a kill line's shooter isn't a buyer, the panel says "The Operator changed hands between teammates: OXY bought it, mitch
  fired it (2 kills). GRID doesn't record drops…" (Pearl vs FURIA, map round 11, checked in the raw inventories).

## Lessons from Eli's reviews (keep doing these)
- Maps were mirrored: GRID x/y map to the minimap with axes swapped. Fixed with the valorant-api transform (see Design).
- Explain what a mark means on the page itself: rank vs plan numbers, filters vs view controls, "no single spot",
  what a dot is, why dots at the same time come from different rounds, why only 3 players show.
- Verify claims in the raw data before answering (e.g. the "kill + took damage" dot was a real trade at 0:08.9).

## Design (Nov 23 design pass)
- **Style:** "tactical dossier", chosen by Eli from mockups: dark navy (`#0b0f14`), cyan accent `#00AEEF` (= defense),
  red = attack, amber = "pay attention"; cut-corner panels; reticle logo (`web/img/opscope-icon.svg`).
- **Signature:** the **evidence bar** on every finding: the team's rate, its Wilson 95% range (shaded) and a grey tick for
  the typical team. Category labels shown to users: Gun choice / Utility habit / Plant site (internal: Operator/Utility/Attack).
- **Layout chosen by Eli:** "Briefing" (key insight first, details on demand), over tabbed / map board / ranked feed.
- **No Riot art, except traced minimaps.** Eli asked for official agent icons and VALORANT backgrounds, then dropped the
  idea: the hackathon rules bar third-party copyrighted material without permission and require compliance with Riot's
  developer policies, which allow game assets only from Riot's own sources in products registered on the Developer
  Portal. Don't re-add icons, splash art or logos without written permission.
  - **Minimaps (Eli's decision, Nov 23, after being told the risk):** map outlines are traced from the official minimap
    images (valorant-api.com `displayIcon`). `geometry.py` downloads them on first use into `cache/v1/minimaps/`
    (gitignored) and traces floor, walls, props and plant-site zones into vectors in `cache/v1/geometry/`. Never commit
    the images or the traced vectors. Offline, it falls back to outlines drawn from precise match positions.
- **Map frame:** GRID x/y map onto the official minimap with x and y swapped (`u = y·x_mult + x_add`,
  `v = x·y_mult + y_add`, constants in `src/opscope/minimaps.yaml`). The old plots (x right, y up) were mirrored. Every
  layer must go through `geometry.to_view()`, which also turns each map so attackers start at the bottom.
- **New web app look:** same dark tactical palette (`--def #00aeef`, `--atk #f2545b`, `--amb #f5b43c`), Big Shoulders
  Display headings, Inter body, JetBrains Mono numbers (Google Fonts). Time in round uses a cool ramp (light blue → purple),
  so red only means attack and kills. Evidence bar = `web/js/evidence.js`; map renderer = `web/js/map.js` (`drawMap`,
  `focus` with camera clamped inside the map, `pulse`, `highlightSite`, `findingAt`).

Judging (equal weight): technical implementation (incl. depth of JetBrains tool use), design (complete product), impact, idea, and presentation (demo under 3 min). Bonus $1k: "Best AI-Powered Workflow Story", covered by `AI_SHOWCASE.md` (+ the dated log in `notes/AI_WORKFLOW_LOG.md`).

## Docs in the repo (keep them consistent with the code)
- `README.md`: judge-facing (what it does, findings, run steps, JetBrains tools, credits).
- `METHODOLOGY.md`: full method + validation + limits. The How it works page (`web/js/method.js`) is the in-app short version.
- `AI_SHOWCASE.md`: the AI workflow story, written in Eli's voice. `notes/AI_WORKFLOW_LOG.md`: add a row for each notable AI step.
- `notes/`: `PLAN.md` (original roadmap M1–M6), `DEVPOST.md`, `DEMO_SCRIPT.md`, `SUBMISSION_CHECKLIST.md`.
- **Figures quoted in the docs** (re-pull them if the data or method changes): C9 Op on Lotus defense 2 of 134 vs typical VCT 2025 team 8%; Haven 30 of 80 vs 19%; OXY 93 of 96 Op rounds; NRG Odin on Lotus defense 47 of 117 vs 11%; neT turret near Mid Boiler 25 of 26 vs typical Killjoy 64%; Viper wall typical = 100% (other 21 VCT 2025 Vipers); landing miss 21.3 m → 6.9 m on 171 held-out series; 13,255 rollbacks; NRG Lotus Odin 0 of 50 to April then 47 of 67 from August, forecast 53%; habits 79% → 61% (forecast 63%), forecast miss 20 points vs 25 and 24 over 1,891 forecasts; 96 tests.

## Data (GRID): hard rules
- Lives at `$STL_DATA_DIR` = `/Users/eli/hackathon/stl-hackathon-2026-grid-starter` (sparse: val, val-ability-supplements, meta), outside the repo. Read its `AGENTS.md`/README for the format.
- **Never copy, commit or redistribute the data** (or decompressed copies, extracts, caches). Stream `.zst` with `compression.zstd`; never decompress to disk. No real data in tests or Junie prompts (tests use synthetic fixtures).
- Before every commit/push: `git diff --cached --name-only | grep -Ei '\.(zst|jsonl|parquet|sqlite|duckdb|png)$|cache/'` must print nothing. Never `git add` the cache.
- Committed derived files are aggregate only: `src/opscope/sites.yaml` (site centres), `src/opscope/callouts.yaml` (community callouts from valorant-api.com) and `src/opscope/minimaps.yaml` (public minimap transforms).
- Track teams/players by **ID**, never by name. Times are UTC.

## How the code works (`src/opscope/`)
- `data.py`: streaming readers. `ingest/feed.py`: `SeriesParser`, one pass per series.
  - **GRID rollbacks** (`!` actions, 13k in VAL) undo events newest-first with new IDs. Handled with an undo stack keyed by (type, actor, target).
  - A cancelled map start drops its rows; restored maps' bookkeeping rounds are excluded via `rounds.played`.
  - Side per round comes from the round segment at freeze end.
- `ingest/supplement.py` joins precise cast positions. `ingest/build.py` builds the parallel cache → `cache/v1/*.parquet` (~4 min). The report merges per series across runs, then precomputes baselines (`cache/v1/baselines/`).
- `load.py`: `load()` → DataFrames with `map, patch, tier, event, season, cohort, started_at` attached. `cohort` = tier-season (`vct-2025`, `gc-2025`, `gc-2026`); `peer_group()` names it in sentences.
- `analytics/`:
  - `operator.py`: Scope, `team_rounds()`, `league_scope`, `season_weighted_rate`, OperatorReport.
  - `utility.py`: habits via `repeat_spots`, 4 m, counted in rounds on the agent.
  - `insights.py`: gun/plant/habit insights, ranked by `surprise` = gap between the team's Wilson 95% interval and the comparison rate.
  - `antistrat.py`: game plan + predictability check; skips former players.
  - `forecast.py`: next-match forecast = recency-weighted rate pulled toward typical; settings tuned on `gc-2025`, scored on the
    other seasons by walking forward; saved in `cache/v1/baselines/forecast_v1.json` (bump `FORECAST_VERSION` when the method
    changes). Too small a cache → no settings, `next` is null and the page shows the strip alone. Each insight carries `matches`
    (k of n per match, adding up to k and n) and `next`.
  - `landing.py`: validated landing model. `roster.py`: rosters per event and departed flags. `stats.py`: Wilson, `typical_rate`.
- **Comparison rule:** a team is compared with the **typical other team** (median of per-team rates, 16+ rounds, at least 4 teams, else pooled) in the **same tier and season**. Multi-season teams are compared season by season, weighted by rounds. The habit baseline = median same-spot share of **other teams'** players, following the Patch/Event filters.
- `zones.py`: bomb sites (k-means on 28,952 plants) + `nearest_callout` (a site centre within 8 m wins, else the nearest callout within 25 m). valorant-api.com uses the **same x/y as GRID**.
- **Web app:** `present.py` builds each page's JSON (report, operator, utility, meta, team filters; positions/kills/casts carry view-frame `at`, time `t` (negative = buy phase) and a round index for the timeline). `api.py` serves it (Starlette, gzip; list filters repeat the param, `side` = attacker/defender/both, default defender; missing cache → 503 with setup steps; `TrustedHostMiddleware`
answers only Host 127.0.0.1/localhost, against DNS rebinding, so tests use `base_url="http://127.0.0.1"`). Plan items
carry `index` = their finding's position in `insights` (findings can share map/side/category/k/n). `server.py`: `uv run opscope` serves `web/` + the API on 127.0.0.1:8000. Preview config `opscope-web`.
- `geometry.py`: the official minimap frame (`to_minimap`, `to_view`), traced minimap layers (`map_geometry`: floor rings, props, site zones, spawns, sites, callouts) with a data-drawn fallback. `maps.py`: spawns, aggression.
- **Positions only exist at events** (dealing damage, taking damage, ability casts, plants; GRID has no missed shots or movement), ±1–4 m. Always state coverage ("seen in k of n rounds").

## Speed
- Pages must not search the 1.4M-row tables map by map: use `load.team_casts`, `team_loadouts`, `team_games_events` and
  `operator.gun_loadouts` / `gun_positions`, which cache the slices. `load.COLUMNS` lists the only columns read from the two
  big tables: add one there before using it.

## Gotchas
- `df.map` is the DataFrame method: always write `df["map"]`.
- Web front end (`web/css/app.css`): every class is global. Names already used for page-level layout (`.bar` = top nav, `.soon` = full-screen placeholder, `.story` = overview scroll layout, `.stage`, `.step`, `.row`) have clashed three times with small components: grep the CSS before naming a class.
- Empty pandas frames: build boolean masks with an explicit `dtype=bool`.
- `uv run opscope` has no auto-reload. After changing `src/` (e.g. `present.py`, `api.py`), restart it
  (preview: `preview_stop` + `preview_start opscope-web`). Front-end files need only a reload (the server sends
  `Cache-Control: no-cache`). Payloads are `lru_cache`d per scope inside the process.
- Map geometry is cached as JSON in `cache/v1/geometry/` keyed by `GEOMETRY_VERSION`; bump it when the tracing or the
  payload changes. Minimap PNGs are in `cache/v1/minimaps/` (gitignored, never commit).
- Testing the front end from the preview pane: the pane is usually hidden, so animations stall; finish them with
  `document.getAnimations().forEach(a => a.finish())` before screenshots. Lenis fights `window.scrollTo`; real wheel
  scrolling works. Dispatch synthetic key events on `document.body`, not `document`.
- The preview server started from this app gets stopped when the app closes its Browser pane; if Eli says the page won't
  load, check `lsof -iTCP:8000` and restart it. Eli can also run `uv run opscope` himself.
- The preview launch config lives at `/Users/eli/hackathon/.claude/launch.json` (`opscope-web`, port 8000). PyCharm's "OpScope app" run config starts the web app on port 8000.

## Tools and workflow
- **Stack:** Python 3.14, uv, pandas 3, pyarrow, starlette + uvicorn (web app), pillow (minimap tracing), pytest + httpx2. PyCharm project files are committed (`.idea/`: src = source root, cache excluded; shared run configs in `.run/`). Junie guidelines are in `.junie/guidelines.md`.
- **JetBrains AI Ultimate** is active until Jan 22, 2027, with detailed data collection **off** (decline any consent prompt). Junie (Code mode) edits and runs code; AI Assistant "Chat" mode can't touch files.
- **Division of labour:** JetBrains AI drafts small, well-specified showcase tasks (tests, commit messages, docs); Claude Code reviews and fixes them critically; core analytics stay with Claude. Log both honestly in `notes/AI_WORKFLOW_LOG.md`.
- **Git:**
  - Commit identity for this repo is `Eli Claros <80992499+ryzen-esc@users.noreply.github.com>` (already set in the local git config). Keep the school email out of commits.
  - `gh` is logged in as `ryzen-esc`.
  - Ask Eli before pushing anything new or making public changes, unless he has asked for it.
  - A local branch `backup-before-email-rewrite` holds the old-email history. **Never push it.**

## Working with Eli
CS student (cybersecurity, math minor), strong in Python and C#, plays VALORANT, and his game knowledge has caught real mistakes (turrets do deal damage; fair comparisons across tiers and rosters). Explain data and format decisions briefly, check claims against the data before stating them, and keep commits focused.

For design work, Eli likes to pick from 3–4 concrete options shown as mockups, then review the built result in Chrome and
send screenshots of anything confusing. His first-look feedback has caught real problems (kill lines not following the
time filter, empty-looking map panels, repeated findings, "too much information"), so treat "this is confusing" as a bug
report: find the cause, fix it, and make the page explain itself.

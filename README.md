# OpScope

**Scouting reports for VALORANT coaches, built from every recorded event of 2,079 pro maps.**
Built for the Cloud9 x JetBrains "Sky's The Limit" Hackathon 2026, Category 1 (Tactical Scouting, Utility Placement & Operator Profiler).

Coaches spend hours scrubbing VODs to answer questions like *"Who holds the Op on their Haven defense, and where?"* or *"Where does their Killjoy put her nanoswarm?"*. OpScope answers them in seconds, and every answer shows its evidence: **"30 of 80 defense rounds"**, compared with other teams in the same tier and season.

<!-- Screenshots: add docs/screenshots/overview.png, briefing.png, operator.png, utility.png (see notes/SUBMISSION_CHECKLIST.md) -->

## What it does

OpScope is a local web app. Pick a team (⌘K or Ctrl+K, or the quick picks) and it opens on an **overview**, then a **dashboard** with four tabs; **How it works** explains the method.

| View | What a coach gets |
|---|---|
| **Overview** | The team's dossier (record, roster, most-played map) and its **game plan**: counters to their most unusual tendencies, written from your side, each told over the map with its evidence. Pick Cloud9 and it becomes a **predictability check**: what an opponent scouting Cloud9 would see. |
| **Briefing** | Every tendency, ranked: most unusual and best supported first. Each one is shown **map by map**, with a **forecast for the next time** they play that map. Selecting one flies the map to the spot and opens its evidence card and the counter, with a link to the round-by-round view behind it. Plant share per site vs the typical team along the bottom. |
| **Operator** | Who buys the Operator (or Odin, Outlaw, Marshal), how often per map and side vs the typical team, first-shot timing, full-buy win rate with and without it, and whether it changes hands. A **round clock** plays every recorded moment of the holder and every kill with the gun by time in round; "Watch one round" replays a single round with what GRID recorded. |
| **Utility** | Where traps, recon, smokes, stalls and flashes are cast, from the buy phase on, filterable by player. **Habit spots** are utility a player puts in the same place round after round; for mollies, nanoswarms and other damaging utility, a **validated estimate of where it lands**. |
| **Map pool** | Every map played, with record and round wins per side vs the typical team on that map, the sides that stand out, plant share per site, every game and the comps used. |
| **How it works** | The method and its limits in plain language, with live pipeline numbers and one real finding taken apart. |

The opponent, event and patch filters recompute every number; map and side are view controls. Each team is compared only with teams in its own **tier and season** (e.g. VCT 2025), and tendencies of players who later left the roster are marked and kept out of the game plan. Map areas are named the way players say them ("near B Main", "C Site"), and every map view says how many rounds and maps it covers.

### A few things it found

- **Cloud9 (VCT Americas 2025)** ran an Operator in **30 of 80** Haven defense rounds but only **2 of 134** on Lotus, their most-played map (typical VCT 2025 team: 8% on Lotus). OXY held it in 93 of their 96 Op rounds.
- **NRG** brought an **Odin** in **47 of 117** Lotus defense rounds, against 11% for the typical VCT 2025 team. It was usually s0m on Omen (41 of 47), and early in the round the gun was seen near **A Door** in 32 of the 45 rounds where its holder showed up.
- That Odin is recent, which a season rate hides: **0 of 50** rounds from January to April, **47 of 67** from August. OpScope shows it map by map, marks it as rising and forecasts 53% next time.
- **Scouted rates don't last.** Checked on 1,891 later matches, a habit scouted at 79% was used 61% of the time in the next one. OpScope's forecast said 63%. Its typical miss is 20 points, against 25 for repeating the scouted rate.
- Habits are compared with other players. neT's Viper wall goes up from the same spot in 70 of 71 rounds, but so does the typical Viper's (a standard lineup), so OpScope doesn't flag it. It does flag neT's Killjoy turret near Mid Boiler on Icebox defense: the same spot in 25 of 26 rounds, where the typical VCT 2025 Killjoy is at 64%.

## Run it

Requires Python 3.14 and [uv](https://docs.astral.sh/uv/). The match data is licensed for the hackathon and **is not in this repository**; you clone it yourself next to this project.

```bash
git clone https://github.com/ryzen-esc/opscope.git
git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
cd stl-hackathon-2026-grid-starter && git sparse-checkout set val val-ability-supplements meta && cd ..
cd opscope
cp .env.example .env                       # set STL_DATA_DIR to the data clone's full path
uv sync
uv run python -m opscope.ingest.build      # ~4 min on 10 cores: builds the local cache in cache/ (gitignored)
uv run opscope                             # serves the app on http://127.0.0.1:8000 and opens it
```

If you open the app before building the cache, it shows these steps instead of an error. The app listens on 127.0.0.1 only; `uv run opscope --port 8001` picks another port, `--no-browser` skips opening a tab.

**Tests:** `uv run pytest` (96 tests). They use synthetic GRID events; the tests that read your local cache (the API checks of the figures quoted here) are skipped when no cache exists.

In **PyCharm**, the shared run configurations in `.run/` (OpScope app, Build cache, Tests, Explore data) appear automatically.

## How it's built

```
src/opscope/
  ingest/      stream each GRID series (zstd, never decompressed to disk) into parquet tables;
               replays GRID's rollback events so every map matches its official score
  analytics/   operator · utility · insights (typical-team comparison + ranking) · antistrat · landing ·
               forecast (what to expect next match, scored on later matches)
  zones.py     bomb sites from 29k plant positions; area names from map callouts
  geometry.py  the official minimap frame, and map outlines traced from the minimaps
  present.py   what each view shows, as JSON; api.py serves it, server.py runs it (Starlette + uvicorn)
web/           the front end: plain HTML, CSS and ES modules, no build step
tests/         pytest, synthetic fixtures only
```

The full method, validation numbers and limits are in **[METHODOLOGY.md](METHODOLOGY.md)**. How the AI tools were used is in **[AI_SHOWCASE.md](AI_SHOWCASE.md)**.

## JetBrains tools

- **PyCharm Professional:** the IDE for the whole project. The project setup (`.idea/`: `src` as source root, the cache excluded from indexing), shared run configurations (`.run/`), and the pytest runner.
- **Junie:** drafted the synthetic GRID fixtures and the first ingest test suite in Code mode, and fixed its own failing import. The draft was then reviewed and extended (see AI_SHOWCASE.md).
- **JetBrains AI Assistant:** set up with detailed data collection **off**, as the data license requires.

## Data and credits

Uses official GRID esports data provided for the hackathon (© GRID eSports GmbH and Riot Games, Inc.; ability supplement © Cloud9 Esports, Inc.). The data is not included or redistributed.
Map callout names and positions (`src/opscope/callouts.yaml`) come from the community API at [valorant-api.com](https://valorant-api.com), which uses the same coordinate system as GRID. Bomb-site centres (`src/opscope/sites.yaml`) are averaged from plant positions and contain no match data.
Map outlines are traced from the official minimap images published through valorant-api.com. OpScope downloads them on first use into the local, gitignored cache; they are not included in or redistributed by this repository. Without network access it falls back to outlines drawn from recorded player positions. Map placement uses each map's public minimap transform (`src/opscope/minimaps.yaml`). VALORANT and its maps are © Riot Games, Inc.; OpScope is not endorsed by Riot Games.

Built with Python, pandas, Starlette and plain JavaScript (with [Lenis](https://github.com/darkroomengineering/lenis), MIT, for smooth scrolling), using PyCharm, Junie, JetBrains AI Assistant and Claude Code.

## License

MIT

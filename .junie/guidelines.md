# OpScope — agent guidelines

VALORANT scouting tool for Cloud9 coaches (Cloud9 x JetBrains "Sky's The Limit" hackathon, Category 1).

## Stack
- Python 3.14, uv, pandas 3 (pyarrow-backed strings), Starlette + uvicorn; tests with pytest (`uv run pytest`)
- Web app: `uv run opscope` (`server.py`) serves `web/` (plain HTML/CSS/ES modules, no build step) and the JSON API
  (`api.py`, payloads built in `present.py`) on 127.0.0.1:8000. Shared run configs live in `.run/`.
- Roadmap: `notes/PLAN.md`. Current status: `CLAUDE.md`.

## Code map (`src/opscope/`)
- `data.py`: streaming readers (`iter_envelopes`, `iter_jsonl`, `load_meta`).
- `ingest/feed.py`: `SeriesParser` turns one GRID feed into rows (games, rounds, loadouts, engagements, casts, snapshots). It handles GRID rollbacks (`!` actions) with an undo stack keyed by (type, actor id, target id).
- `ingest/supplement.py`: joins precise cast positions on `grid_event_id`. `ingest/build.py`: parallel build into `cache/v1/*.parquet`.
- `load.py`: `load()` returns a `Dataset` of DataFrames. `taxonomy.py`: weapon groups and ability → utility class.
- `analytics/`: `operator.py` (Scope → OperatorReport, `team_rounds`, `league_scope`, `season_weighted_rate`), `utility.py` (habits), `insights.py` (ranked insights), `antistrat.py` (game plan), `landing.py` (landing estimates), `roster.py` (rosters per event), `stats.py` (Wilson interval, `typical_rate`, "k of n" text).
- `zones.py` + `sites.yaml`/`callouts.yaml`: bomb sites and area names. Comparisons are always with the typical *other* team in the same tier and season.
- `maps.py`: spawns, aggression. `geometry.py`: the official minimap frame (`to_view`) and traced map outlines; every
  map layer goes through `to_view`.

## Testing rules
- Tests use **synthetic** GRID envelopes built in `tests/fixtures.py`. Never put real data (or excerpts) in tests or prompts.
- Feed the parser `(occurredAt, event)` pairs: `parse_envelopes(series_id, pairs)` from `opscope.ingest.feed`.
- Full-state events (`includesFullState: true`) carry `seriesState.games[].teams[].players[]` with `inventory.items[].id`,
  `character.id`, `position {x,y}`, `alive`, `money`, `loadoutValue`, and `games[].segments[-1].teams[].side`.

## Data rules (hard requirements)
- GRID data lives at `$STL_DATA_DIR` (set in `.env`). Never copy it into this repo or commit it.
- Read `$STL_DATA_DIR/AGENTS.md` for the data format before writing parsers.
- Stream `.zst` files with `compression.zstd`; never decompress to disk.
- Use team IDs, not team names, to track teams. Times are UTC.

## Product rules
- Every insight shown to coaches must display its sample size (e.g. "48 of 64 rounds").
- Show insights visually (maps, evidence bars, counts), not as chatbot text.
- Keep the UI usable by coaches with no technical background.

# Demo video script (target 2:45, hard limit 3:00)

Start the app with `uv run opscope` and record **http://127.0.0.1:8000** in a 1400×900 or larger browser window.
Click through every view once before recording, so the data and map outlines are cached and load instantly on camera.
Keep the cursor slow, zoom the browser to ~110% for readability, and narrate over the recording (script below).

| Time | On screen | Say (about 150 words a minute) |
|---|---|---|
| 0:00–0:15 | Overview → quick pick **NRG**. Let the dossier count up (record, roster, most-played map). | "Scouting a VALORANT team means hours of VOD review. OpScope turns every recorded event from two thousand pro maps into a scouting report in seconds, and every number shows the rounds behind it." |
| 0:15–0:45 | Scroll into the game plan to **Plan 02** (Odin near A Door, Lotus): the map flies to A Door and its evidence bar fills in. | "Pick an opponent and you get a game plan. NRG bring an Odin on Lotus defense in 47 of 117 rounds, against 11 percent for a typical VCT team that year, usually near A Door. So: cut that angle before you cross. And look map by map: nothing until April, then every map since August. So OpScope expects 53 percent next time, not 40." |
| 0:45–1:05 | **Open the dashboard** → Briefing. Click a few findings (the map flies to each), then the PLAN 02 card's link to the Operator tab. | "The dashboard ranks every tendency, most unusual and best supported first. Teams are compared only with teams in their own tier and season, players who've since left are flagged, and a tendency is only listed when the team's 95% range clears the typical rate." |
| 1:05–1:40 | Switch team to **Cloud9 (VCT 2025)** (⌘K), then the **Operator** tab (it opens on Haven, Defense). The **round clock** plays on its own; hover a dot to light up its round, then **click a red kill line** to watch that round on its own. | "For our own team: Cloud9 ran an Op in 30 of 80 Haven defense rounds but only 2 of 134 on Lotus, and OXY held it in 93 of 96. Each dot is a moment GRID recorded: the holder dealt damage, took damage or used an ability. The clock plays every round at once, or one round on its own." |
| 1:40–2:15 | **Utility** tab (it opens on Lotus, Defense, Traps): numbered habit rings, click ring ① to zoom. Then **Stalls** → **Landing (est.)**, tick the **Aim direction** box, and let the clock run (it restarts at 0:05). | "Habit spots: neT's sonic sensor goes near B Site in 24 of 34 rounds. For mollies and nanoswarms, GRID only records where the player stood, about 20 meters from where it lands. We learned the throw from who it later damaged, and on held-out matches the miss drops from 21 meters to 7." |
| 2:15–2:30 | Quick pick **Cloud9 · self-scout** on the overview: the plan becomes "predictable" items. Brief cut to the **Map pool** tab. | "Point it at Cloud9 and it becomes a predictability check: what an opponent scouting us would see. The map pool shows each map's side balance against the typical team." |
| 2:30–2:50 | **How it works**: the pipeline numbers, then **What happened next**. Optional 2-second cut to PyCharm with the Tests run config passing. | "We replayed two seasons to check our own reports: habits scouted at 79 percent came in at 61 the next match, and our forecast said 63. Built in PyCharm with Junie and JetBrains AI, plus Claude Code. Ninety-six tests, from rollback handling to the numbers in this video." |
| 2:50–3:00 | Back to the NRG overview. | "OpScope: scouting you can check." |

**Found in the Dec 3 dry run (1400×900):**
- After ⌘K the app opens the new team on Briefing, so click Operator yourself.
- Don't use "Watch one round" for the Operator demo: its first Haven round has OXY's kills with a Phantom. A red kill line always opens a round with an Operator kill.
- Switching utility type restarts the clock near the start, with few dots showing; let it play through before talking about landings.
- Click the Aim direction box itself, not the space beside it.
- An opponent may show as "MIBR (1)": that is GRID's own team name.
- Narration is about 2:07 at 150 words a minute, so every section has spare time; don't rush the clicks.

**Changed Dec 22 (not rehearsed yet):** the Plan 02 lines and the How it works line above are new; time them once. Plan numbers are unchanged. New figures: NRG Odin 0 of 50 to April, 47 of 67 from August, next 53%; habits 79% → 61%, forecast 63%.

**Before recording:** make sure the numbers on screen match the script. They come from the current data; if anything changed, use what the app shows. Checked Dec 3, 2026: NRG Plan 02 = Odin near A Door on Lotus, 47 of 117 vs 11%; Cloud9 Haven Op 30 of 80, Lotus 2 of 134, OXY 93 of 96; neT sonic sensor near B Site 24 of 34 (Lotus defense, Traps).

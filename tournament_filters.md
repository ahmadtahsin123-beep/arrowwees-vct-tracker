# Tournament Filters

Status: **COMPLETED WITH FIXTURE TESTS**; live GRID tournament naming is **NOT LIVE TESTED**.

## Current official VCT structure (checked 2026-12-25)

The 2027 VCT season has three stages, each with an open qualifier circuit, a
territory event and a global event:

- Kickoff: four territory events (Americas, EMEA, Pacific, China), then Masters Seoul.
- Stage 1: Opens, four Cup 1 territory events, then Masters Valencia.
- Stage 2: Opens, four Cup 2 territory events, then Champions Austin.

The filter is metadata-based and allowlist-editable. It does not hardcode GRID
tournament IDs. It also recognises the 2026 names (Kickoff, Masters, Stage 1,
Stage 2, Champions) so a season format change does not break it.

## Default approved events

A series is approved only when all of these are true:

1. The title is VALORANT (`config/competitions.json` `title_match`).
2. The tournament is not in the blocklist and matches no exclude pattern.
3. The tournament name matches an official VCT indicator (`VCT`, `Valorant
   Champions Tour`, `Valorant Champions`, `Champions` or `Masters`).
4. The name has an approved phase: `Kickoff`, `Masters`, `Champions`,
   `Cup 1`, `Cup 2`, `Stage 1` or `Stage 2`.

Regions come from event-name metadata:
- Americas, EMEA, Pacific, China when a territory word is present.
- International for global `Masters` and `Champions` events.
- Unknown if the tournament name has no region information.

Taxonomy values: `Kickoff`, `Masters`, `Cup 1`, `Cup 2`, `Stage 1`,
`Stage 2`, `Champions`, `VCT`.

## Excluded by default

`config/competitions.json` excludes qualifiers, Opens, Challengers, Game
Changers, off-season, showmatches, exhibitions, Premier, Academy, Tier 2/3/4,
community, collegiate, high school, Red Bull Home Ground and Esports World Cup.
Third-party events are also excluded because they fail the official VCT name
check. Ranked, Premier and ordinary community events are not included.

## Editable allowlist

- Global rules: `config/competitions.json` (`allowlist_events`,
  `blocklist_events`, `include_patterns`, `exclude_patterns`, `regions`).
- Runtime overrides: `/vct admin allow-event <name>` and
  `/vct admin block-event <name>`. These are stored in SQLite settings and
  require Manage Server.
- Blocklist wins over allowlist. Explicit allowlist overrides include/exclude
  patterns but not a non-VALORANT title or a blocklist entry.
- Run `/vct admin sync` after changing filters.

## Fixture test results

`test_filter_2027_taxonomy_and_exclusions` checks:

| Tournament name | Result |
|---|---|
| Valorant Champions Tour 2027: VCT Americas Kickoff | Approved, Americas, Kickoff |
| VCT EMEA Cup 1 2027 | Approved, EMEA, Cup 1 |
| Masters Seoul 2027 | Approved, International, Masters |
| VCT CN Kickoff 2027 | Approved, China, Kickoff |
| VCT Pacific Cup 2 2027 | Approved, Pacific, Cup 2 |
| Champions Austin | Approved, International, Champions |
| VCT 2026 Stage 1 Playoffs | Approved, Stage 1 |
| VCT Pacific Kickoff Qualifier 2027 | Excluded |
| VCT Game Changers Championship 2027 | Excluded |
| VCT Americas Stage 1 Opens 2027 | Excluded |
| VCT Challengers 2027 | Excluded |
| Esports World Cup 2027 | Excluded |
| VCT 2027: Stage 2 Cup 2 | Approved, Cup 2 |

A League of Legends title is rejected even if the tournament name says
Masters. Runtime allow/block override behavior is also tested.

## Known limits

- GRID's real tournament names may differ from the official site names. Use
  `/vct admin allow-event` or update the patterns after the first live sync.
- No match is created for an excluded event. Excluded events are not shown in
  the channel.
- If GRID changes naming for a future season, add the new phase pattern to
  `config/competitions.json`; no code rewrite is needed.

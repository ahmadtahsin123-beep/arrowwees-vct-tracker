# Data Sources

## Primary: Riot Games Open Access powered by GRID

Status: **BLOCKED BY API ACCESS** until the owner registers and provides a key.

Official pages checked on 2026-12-25:

- Product and eligibility: <https://grid.gg/riot-open-access/>
- Registration: <https://riot.grid.gg/register>
- Authentication docs: <https://docs.grid.gg/public/documentation/api-reference/getting-started/authentication>
- Central Data Feed reference: <https://docs.grid.gg/public/documentation/api-reference/central-data-feeds/central-data-feed-api>
- Series State reference: <https://docs.grid.gg/public/documentation/api-reference/live-data-feed/api-reference-series-state-api>
- Open Access quick start: <https://grid.helpjuice.com/en_US/client-help/open-access-quickstart>
- Rate limits: <https://grid.helpjuice.com/2283003>

### Open Access facts

- Free for students, researchers, hobbyists and early-stage projects.
- Eligibility ceiling: total annual revenue below USD 100,000 and less than
  USD 1 million raised. No betting, gambling or wagering use. One account per
  person. Registrants must be at least 18 years old and accept the GRID terms.
- Open Access includes the Central Data Feed and Series State API, including
  Loopfeed, for VALORANT and League of Legends per Riot's announcement.
- Live series data is delayed by about five minutes to protect competitive
  integrity. The bot displays this delay and never claims instant data.
- Open Access endpoints:
  - Central Data: `https://api-op.grid.gg/central-data/graphql`
  - Series State: `https://api-op.grid.gg/live-data-feed/series-state/graphql`
- Authentication header: `x-api-key: <GRID_API_KEY>`.
- Rate limits documented for Open Access: Central Data 20 requests/min;
  Series State 180 requests/min overall and 6 requests/min per series.
- The APIs are GraphQL. The bot's queries are in `vct_bot/queries.py` and are
  based on the public documentation. They have **not** been run against a live
  key yet because no key is available. The first live run must inspect the
  actual response and fix any schema mismatch.

### What the bot uses

Central Data query fields: series ID, scheduled start, update time, format,
title, tournament ID/name/short name, participating teams with logo URL, and
series stream URLs. Series State query fields: series state, teams and series
score, games/maps, map teams and map score, and per-player agent, kills, deaths,
assists (`killAssistsGiven`), headshots, damage dealt, damage taken and
`firstKill`.

The old 2022 GRID Open Access knowledge-base article says Open Access had
scope limitations. The current Riot/GRID Open Access page (launched November
2026) says VALORANT Esports data is included. If the owner's key returns no
VALORANT data, the status must be changed to **BLOCKED BY DATA COVERAGE**; do
not substitute scraped data.

### Safety rules

- The API key is read from `GRID_API_KEY` and is never logged, printed, put in
  Discord messages or stored in documentation.
- The bot never calls commercial GRID endpoints and never buys a licence.
- No delay bypass or unauthorized access is attempted.

## Reference only: VLR.gg

Status: **CONFIGURED BUT NOT LIVE TESTED** (no verified live URLs saved).

- VLR is an external navigation destination only. The bot does not request,
  scrape or parse VLR pages and does not call unofficial VLR APIs.
- A VLR button is shown only after an administrator runs
  `/vct admin set-vlr <match_id> <exact_url>` to confirm that the exact VLR
  match page corresponds to that match. The command requires an
  `https://www.vlr.gg/<numeric-id>/...` URL.
- No VLR URL is generated from team names, dates or guesses.
- For automated VLR integration, contact `community@vlr.gg` for written
  permission first. That is not part of this build.

## Official VALORANT Esports (validation reference)

Status: **RESEARCH VERIFIED** for the 2027 season structure on 2026-12-25.

- <https://valorantesports.com/en-US/season/117246370678200773> — VCT 2027
  season: Kickoff Stage (Kickoff Qualifiers, 4 territory Kickoff events,
  Masters Seoul), Stage 1 (Stage 1 Opens, 4 Cup 1 events, Masters Valencia),
  Stage 2 (Stage 2 Opens, 4 Cup 2 events, Champions Austin).
- <https://valorantesports.com/en-US/events> — current official event names:
  VCT Pacific/CN/EMEA/Americas Kickoff, Masters Seoul, VCT EMEA/CN/Americas/
  Pacific Cup 1 2027, Masters Valencia, Cup 2 events, Champions Austin.
- Open qualifiers and Opens are excluded by default because they are not the
  major Tier 1 main events requested.
- 2026 legacy structure (Kickoff, Masters, Stage 1, Stage 2, Champions) also
  passes the filter, so the filter is not locked to one season format.
- Official stream destinations are listed in `stream_links.md`.

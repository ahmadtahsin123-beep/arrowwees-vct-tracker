# Stream Links

Status: **SOURCES VERIFIED** on 2026-12-25; Discord buttons are **NOT LIVE TESTED**.

The bot never invents an individual match stream URL. Selection order:

1. Use a series-specific `streams { url }` value returned by GRID Central Data,
   if it is present and starts with `http://` or `https://`.
2. Otherwise use the verified official regional/global channel from
   `config/streams.json`.
3. Otherwise omit the stream button. If the final result has no verified URL,
   no replay button is shown.

## Verified official destinations

Sources checked: official VALORANT Esports articles on `valorantesports.com`
(VCT Americas 2027 Kickoff "Where to watch"; VCT 2026 Stage 1 Shotcall
broadcast list; VCT EMEA/ Pacific pages) and official YouTube channel pages.

| Region | Official Twitch | Official YouTube |
|---|---|---|
| International / global | <https://www.twitch.tv/valorant> | <https://www.youtube.com/@ValorantEsports> |
| Americas | <https://www.twitch.tv/valorant_americas> | <https://www.youtube.com/@valorant_americas> |
| EMEA | <https://www.twitch.tv/valorant_emea> | <https://www.youtube.com/@vctemea> |
| Pacific | <https://www.twitch.tv/valorant_pacific> | <https://www.youtube.com/@VCTPacific> |
| China | No official Twitch link verified | <https://www.youtube.com/@VALORANTEsportsCN> |

Other official language channels exist (for example `valorant_br`,
`valorant_la`, `valorant_jpn`, `valorant_th`, `valorant_id`, `valorant_es`,
`valorant_tur`). They are not used by default; the English regional channel is
the default verified destination.

## Button labels

- Upcoming/postponed: `📺 OFFICIAL BROADCAST`
- Live: `📺 WATCH LIVE`
- Finished: `📺 OFFICIAL REPLAY` (official YouTube channel or GRID series stream)

A generic or unrelated stream is never used. If a specific official match
stream is not available, the button points to the relevant official regional
channel, or the official global channel, or is omitted.

## VLR match page

Only an administrator-verified exact page is shown:

```text
/vct admin set-vlr <match_id> https://www.vlr.gg/<numeric-id>/<slug>
```

The URL must use HTTPS on `www.vlr.gg` or `vlr.gg` and start with a numeric
match ID. No URL is generated from team names or dates. No VLR page is fetched
or scraped by the bot. No verified live VLR link is saved yet.

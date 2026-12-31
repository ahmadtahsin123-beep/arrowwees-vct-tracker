# Image asset policy

## Allowed sources

| Asset | Source | Field |
|---|---|---|
| Team logo | GRID Central Data `logoUrl` (stored in `teams.logo_url` and match `team*_logo` columns) | `profile["logo"]`, `match.team*.logo_url` |
| Player portrait | None available | GRID Open Access does not provide player photos |
| Tournament artwork | None available | GRID Open Access does not provide event posters |
| Agent / map art | Not used | No licensed asset source configured |

Only `https://` or `http://` URLs supplied by GRID are used. The bot does not
invent logos, generate fake portraits, use stock images or hotlink unlicensed
press kits.

## Where images are used

- Team panel: `embed["thumbnail"] = {"url": profile["logo"]}` (all team pages).
- Match card: `embed["thumbnail"]` uses the first verified team logo on the
  match row (live, upcoming and finished cards).
- Everything else: no image.

## Fallback

- No logo or a bad URL: the embed renders normally without a thumbnail. Text
  and buttons never depend on an image.
- Player profile: no portrait. The profile uses name, verified team and stats.
  The note "GRID Open Access does not provide real name, country, age or
  profile photo" stays in the profile.

## Caching and cost

- Discord fetches thumbnail URLs itself; the bot does not download, store or
  re-upload team logos, so no disk cache and no extra memory is used.
- The bot does not proxy images and does not use paid image hosting.

## Limits

- Thumbnail URLs must be short enough for the embed payload; GRID logo URLs
  are small HTTPS links.
- Do not put a `thumbnail` and an `image` URL that duplicate each other.
- No image may replace a data table, score, schedule or statistics list.

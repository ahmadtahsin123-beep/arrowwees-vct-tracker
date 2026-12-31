# Player Intelligence

Status: profiles/form/consistency IMPLEMENTED AND TESTED; country/biography BLOCKED BY DATA ACCESS; PNG report images DESIGNED FOR FUTURE RELEASE.

## Overview
Nickname, current GRID team, matches, maps, wins/losses, win rate, K/D/A, K/D, ADR, KPR, APR, first/last seen, filters, coverage block. No real name, country, age or photo is invented (GRID Open Access does not provide them).

## New analytics
- **ARROWWEE'S PLAYER FORM** (last 10 matches, min 5): 100 × (0.35 × min(K/D/2,1) + 0.35 × min(ADR/200,1) + 0.30 × win rate); when ADR is unavailable: 100 × (0.55 × min(K/D/2,1) + 0.45 × win rate). Proprietary.
- **Consistency Index** (last 50 maps, min 10): 100 × (1 − min(1, std/mean)) of per-map impact = kills + 0.5 × assists − deaths. Proprietary.
- Both are shown on the Performance tab with methodology text and in `/vct report player`.
- Agent Mastery, Map Performance, Recent, Teams, Events tabs already exist and use full stored history.
- Player comparison: `/vct compare kind:Players` (existing) with K/D, ADR, maps, agents and record from stored history.

## Validation sample (local snapshot, backfill ~95% done)
aspas: 96 stored matches, Form 46.1 (last 10: K/D 1.09, ADR 102.9, win rate 30%), Consistency 0.0 (high variance in last 50 maps). These are real stored values, not official metrics.

## Data limits
ACS, KAST, Rating, headshot-kill %, clutches, first deaths, country and verified career transfers are not in GRID Open Access. Headshots are shown as raw count only.

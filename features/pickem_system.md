# Pick'em & Community Predictions

Status: IMPLEMENTED AND TESTED (engine, lock, scoring, leaderboards); interactive view: IMPLEMENTED, AWAITING LIVE CHECK. Free community game — **no betting, no wagers, no cash prizes, no odds**.

## Rules
- Predict the winner of upcoming major matches (`live_feed=1`, status `upcoming` or `postponed`).
- Optional exact series score: 2-0, 2-1, 3-0, 3-1, 3-2.
- **Scoring**: correct winner = **3 points**; exact series score (as winner maps–loser maps, e.g. 2-1) = **+2 bonus** (5 total). Wrong winner = 0. Only finished matches count.
- **Lock**: predictions are rejected once the match is live/finished or the scheduled start time has passed; enforced in `save_prediction` and in the view (disabled buttons).
- You can change your pick until the lock.

## Leaderboards
- Global (all predictions), Monthly (finished match in current calendar month), Tournament (finished match event name matches the selected match's event), My Picks.
- Friends leaderboard: not implemented separately — the bot currently serves one community server, so global equals this server's leaderboard. DESIGNED FOR FUTURE RELEASE (Discord friend lists are not available to bots).

## Storage
`pickem_predictions(user_id, match_id, winner_id, winner_name, predicted_score, created_at, updated_at)`; score computed on read. `pickem_champion` stores champion picks for future bracket predictor; no UI yet.

## Tournament bracket predictor
PARTIALLY IMPLEMENTED / BLOCKED BY DATA ACCESS: GRID Open Access has no bracket graph or seeds, so ArrowWee's does not invent bracket paths. Champion picks can be stored but not scored automatically without official placements.

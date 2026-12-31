# Backup and Recovery

## Automatic backups (bot)

`vct_bot/backup.py` creates a consistent SQLite backup with the SQLite online
backup API (`sqlite3.Connection.backup`), checks the copy, gzip-compresses it
and writes it to `backups/` next to the app (outside `data/`, ignored by Git):

- File name: `backups/vct_tracker-YYYYMMDD-HHMMSS.sqlite3.gz`
- Retention: newest 3 files (older ones are removed).
- Schedule: `Bot._backup_once` task runs on startup and every 24 hours in a
  worker thread (`asyncio.to_thread`), so it does not block Discord.
- First backup happens shortly after the bot is online each deploy/restart.

No secrets are added to backups; the DB already contains only bot settings
(no Discord/GRID tokens).

## Manual commands

```
python -m vct_bot.backup create --db data/vct_tracker.sqlite3 --out backups --keep 3
python -m vct_bot.backup verify backups/vct_tracker-YYYYMMDD-HHMMSS.sqlite3.gz
python -m vct_bot.backup restore backups/vct_tracker-....sqlite3.gz --db data/restored.sqlite3
```

`restore` and `verify` decompress to a temporary file, run
`PRAGMA integrity_check`, count core tables, and only then copy to the target.

## Recovery scenarios

| Failure | Action |
|---|---|
| FadeHost restart / crash | WAL + committed transactions recover automatically; bot resumes poll/discovery/backfill from DB state |
| Bad deploy | FadeHost deploy history rollback (or redeploy previous commit); DB schema only adds columns/tables, so older code still runs |
| Migration issue | Restore newest backup to `data/vct_tracker.sqlite3` while the bot is stopped, then start |
| GRID outage / rate limit | Requests retry with backoff; FAILED rows retry later; no data loss |
| Ingestion interrupted | `history_partitions.cursor` + `series_ingest.state` resume from last checkpoint |
| Disk full | Old backups capped at 3; only normalized data stored; see `storage_benchmark.md` |

## Restore test

A restore test is run against the local full-history database after the
local backfill: create backup → verify → restore into a separate temp DB →
compare row counts (`matches`, `games`, `player_stats`) and
`integrity_check = ok`. Result is recorded in `storage_benchmark.md` and
`../CHANGELOG.md`.

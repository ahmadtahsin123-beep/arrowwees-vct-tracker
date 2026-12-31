"""SQLite backup and restore helpers (Phase 5).

Backups use the SQLite online backup API, so they are safe while the bot is
running. Files are gzip-compressed and kept outside the live database.
No secrets are included beyond what is already in the bot database.
"""
from __future__ import annotations

import gzip
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_KEEP = 3


def create_backup(db_path: str | Path, backup_dir: str | Path, *, keep: int = DEFAULT_KEEP) -> Path:
    """Create a consistent gzip backup and keep only the newest `keep` files."""
    db_path = Path(db_path)
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"vct_tracker-{stamp}.sqlite3.gz"
    tmp = backup_dir / f".tmp-{stamp}.sqlite3"
    src = sqlite3.connect(str(db_path), timeout=30)
    try:
        dst = sqlite3.connect(str(tmp))
        try:
            src.backup(dst)
            dst.execute("PRAGMA integrity_check").fetchone()
        finally:
            dst.close()
    finally:
        src.close()
    with tmp.open("rb") as fh_in, gzip.open(target, "wb", compresslevel=6) as fh_out:
        shutil.copyfileobj(fh_in, fh_out)
    tmp.unlink(missing_ok=True)
    if keep > 0:
        backups = sorted(backup_dir.glob("vct_tracker-*.sqlite3.gz"))
        for old in backups[:-keep]:
            old.unlink(missing_ok=True)
    return target


def restore_backup(backup_file: str | Path, db_path: str | Path) -> dict:
    """Restore a gzip backup into a (usually new) SQLite file and verify it."""
    backup_file = Path(backup_file)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "restore.sqlite3"
        with gzip.open(backup_file, "rb") as fh_in, tmp.open("wb") as fh_out:
            shutil.copyfileobj(fh_in, fh_out)
        check = sqlite3.connect(str(tmp))
        try:
            result = check.execute("PRAGMA integrity_check").fetchone()[0]
            tables = [r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            counts = {}
            for table in ("matches", "games", "player_stats"):
                if table in tables:
                    counts[table] = int(check.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        finally:
            check.close()
        if result != "ok":
            raise RuntimeError(f"backup integrity check failed: {result}")
        shutil.copyfile(tmp, db_path)
    return {"ok": True, "integrity": result, "tables": len(tables), "counts": counts, "path": str(db_path)}


def verify_backup(backup_file: str | Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        target = Path(td) / "verify.sqlite3"
        return restore_backup(backup_file, target)


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="VCT Tracker SQLite backup/restore")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("--db", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--keep", type=int, default=DEFAULT_KEEP)
    v = sub.add_parser("verify")
    v.add_argument("file")
    r = sub.add_parser("restore")
    r.add_argument("file")
    r.add_argument("--db", required=True)
    args = parser.parse_args()
    if args.cmd == "create":
        path = create_backup(args.db, args.out, keep=args.keep)
        print(json.dumps({"ok": True, "file": str(path), "bytes": path.stat().st_size}))
    elif args.cmd == "verify":
        print(json.dumps(verify_backup(args.file)))
    else:
        print(json.dumps(restore_backup(args.file, args.db)))

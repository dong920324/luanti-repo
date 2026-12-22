#!/bin/bash
set -euo pipefail
umask 077

WORLD="/opt/luanti/data/.minetest/worlds/world"
BUCKET="<BACKUP_BUCKET>"
REGION="ap-southeast-2"
STAMP=$(TZ=UTC date +%Y%m%dT%H%M%SZ)
WORK=$(mktemp -d /var/tmp/luanti-r4-backup.XXXXXXXX)
ARCHIVE="luanti-world-${STAMP}.tar.gz"

trap 'rm -rf -- "$WORK"' EXIT

echo "[INFO] Backup started: $STAMP"

test -d "$WORLD"
test -f "$WORLD/world.mt"
test -f "$WORLD/map.sqlite"

# Verify AWS identity
ROLE=$(aws sts get-caller-identity \
    --query Arn --output text --region "$REGION")

case "$ROLE" in
    arn:aws:sts::*:assumed-role/luanti-ec2-role/*) ;;
    *) echo "[ERROR] Unexpected AWS role"; exit 1 ;;
esac

# Create consistent SQLite copies and copy other files
timeout 120s python3 - "$WORLD" "$WORK/world" <<'PY'
import sys
import sqlite3
import shutil
from pathlib import Path
from contextlib import closing

source = Path(sys.argv[1])
target = Path(sys.argv[2])
target.mkdir()

for src in sorted(source.rglob("*")):
    dst = target / src.relative_to(source)

    if src.is_symlink():
        raise RuntimeError(f"Unexpected symlink: {src.name}")

    if src.is_dir():
        dst.mkdir(parents=True, exist_ok=True)
        continue

    if not src.is_file():
        raise RuntimeError(f"Unexpected file type: {src.name}")

    dst.parent.mkdir(parents=True, exist_ok=True)

    if src.name.endswith((".sqlite-wal", ".sqlite-shm",
                          ".sqlite-journal")):
        continue

    if src.suffix == ".sqlite":
        with closing(sqlite3.connect(
                src.as_uri() + "?mode=ro", uri=True)) as db:
            with closing(sqlite3.connect(dst)) as backup:
                db.backup(backup, pages=128, sleep=0.1)
                result = backup.execute(
                    "PRAGMA quick_check"
                ).fetchall()
                if result != [("ok",)]:
                    raise RuntimeError(
                        f"Database check failed: {src.name}"
                    )

        print(f"[OK] SQLite backup: {src.name}")
    else:
        shutil.copy2(src, dst)
        print(f"[OK] File copied: {src.name}")
PY

# Compress and verify archive
tar -czf "$WORK/$ARCHIVE" -C "$WORK" world
tar -tzf "$WORK/$ARCHIVE" > /dev/null

echo "[OK] Archive created: $ARCHIVE"
du -h "$WORK/$ARCHIVE"

# Upload to S3
aws s3 cp "$WORK/$ARCHIVE" \
    "s3://$BUCKET/backups/$ARCHIVE" \
    --region "$REGION" --no-progress

echo "[SUCCESS] Backup completed"

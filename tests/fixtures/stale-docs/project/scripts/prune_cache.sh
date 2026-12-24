#!/bin/sh
# Delete stored entries older than DAYS (default 30).
# Usage: scripts/prune_cache.sh [DAYS] [DATABASE]
set -eu

days="${1:-30}"
database="${2:-feedsync.db}"

case "$days" in
  ''|*[!0-9]*) echo "DAYS must be a number" >&2; exit 2 ;;
esac

sqlite3 "$database" \
  "DELETE FROM entries WHERE published < strftime('%s', 'now', '-$days days'); VACUUM;"

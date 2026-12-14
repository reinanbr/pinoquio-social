#!/usr/bin/env bash
# Daily job: render today's posts from the global rotation and keep a log.
# Usage: scripts/daily.sh [posts_per_day]   (default 2)
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs
COUNT="${1:-2}"
LOG="logs/$(date +%F).log"
{
  echo "=== $(date -Is) investpost auto --count $COUNT"
  python3 -m investpost auto --count "$COUNT"
  # keep two weeks of output and logs
  find out -maxdepth 1 -type d -name '20??-??-??_*' -mtime +14 -exec rm -rf {} + 2>/dev/null || true
  find logs -name '*.log' -mtime +30 -delete 2>/dev/null || true
  echo "=== done $(date -Is)"
} >>"$LOG" 2>&1

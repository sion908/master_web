#!/usr/bin/env bash
# 一定間隔で1回だけ接続して SELECT 1 を実行し、所要秒数を記録する(夜間の散発アクセスの再現)。
# 使い方: SECRET_ARN=... PATTERNS="240:5 360:4 480:4" LOG=/tmp/sporadic.log ./sporadic.sh
#   PATTERNS は "間隔秒:回数" の空白区切り
source "$(dirname "$0")/common.sh"
LOG=${LOG:-/tmp/sporadic.log}
for p in $PATTERNS; do
  interval=${p%%:*}; count=${p##*:}
  for n in $(seq "$count"); do
    s=$(date +%s.%N)
    mysql -h "$DB_HOST" -u "$DB_USER" --connect-timeout=120 -e 'SELECT 1' >/dev/null 2>&1; rc=$?
    e=$(date +%s.%N)
    printf '%s interval=%s n=%s rc=%s seconds=%.1f\n' "$(date -u +%T)" "$interval" "$n" "$rc" "$(echo "$e - $s" | bc)" >> "$LOG"
    [ "$n" -lt "$count" ] && sleep "$interval"
  done
  sleep "$interval"   # 次のパターンとの間隔
done
echo "$(date -u +%T) DONE" >> "$LOG"

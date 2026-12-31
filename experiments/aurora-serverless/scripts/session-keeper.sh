#!/usr/bin/env bash
# 1本の接続を張りっぱなしにして毎秒クエリし、接続IDと時刻をログに残す。切断されたら終了する。
# 使い方: SECRET_ARN=... LOG=/tmp/session.log nohup ./session-keeper.sh &
source "$(dirname "$0")/common.sh"
LOG=${LOG:-/tmp/session.log}
(while true; do echo "SELECT CONNECTION_ID() cid, @@aurora_server_id sid;"; sleep 1; done) \
 | mysql -h "$DB_HOST" -u "$DB_USER" --batch --skip-column-names --unbuffered 2>&1 \
 | while IFS= read -r l; do echo "$(date -u +%T) $l"; done >> "$LOG"
echo "$(date -u +%T) SESSION_ENDED" >> "$LOG"

#!/usr/bin/env bash
# 再開時間の計測。事前に auto-pause 済み(ACU=0)であることを確認してから実行する。
# 使い方: SECRET_ARN=... ./measure-resume.sh
source "$(dirname "$0")/common.sh"
start=$(date +%s.%N)
# 再開待ちでタイムアウトしないよう 120 秒、失敗時は 2 秒間隔でリトライ
until mysql -h "$DB_HOST" -u "$DB_USER" --connect-timeout=120 -e 'SELECT 1' >/dev/null 2>&1; do
  sleep 2
done
end=$(date +%s.%N)
printf '%s resume_seconds=%.1f\n' "$(date -u +%FT%TZ)" "$(echo "$end - $start" | bc)"

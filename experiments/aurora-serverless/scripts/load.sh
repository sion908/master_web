#!/usr/bin/env bash
# 負荷生成。sysbench は dnf に無いため、SQL を並列実行する簡易負荷にする。
# 使い方: SECRET_ARN=... DURATION=300 PARALLEL=16 ./load.sh
source "$(dirname "$0")/common.sh"
DURATION=${DURATION:-300}
PARALLEL=${PARALLEL:-16}
mysql -h "$DB_HOST" -u "$DB_USER" exp -e \
 'CREATE TABLE IF NOT EXISTS t(id INT AUTO_INCREMENT PRIMARY KEY, v CHAR(200), n INT)'
worker() {
  end=$((SECONDS + DURATION))
  while [ $SECONDS -lt $end ]; do
    mysql -h "$DB_HOST" -u "$DB_USER" exp -e \
     "INSERT INTO t(v,n) SELECT MD5(RAND()), FLOOR(RAND()*1000) FROM information_schema.columns LIMIT 2000; SELECT COUNT(*), AVG(n) FROM t WHERE n % 7 = 0;" >/dev/null
  done
}
for _ in $(seq "$PARALLEL"); do worker & done
wait
echo "load finished: duration=${DURATION}s parallel=${PARALLEL}"

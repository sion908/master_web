#!/usr/bin/env bash
# ACU 推移を CloudWatch から取得 (1分平均)。ローカルから実行。
# 使い方: AWS_PROFILE=iot CLUSTER_ID=... HOURS=2 ./acu.sh
: "${CLUSTER_ID:?}"
HOURS=${HOURS:-2}
aws cloudwatch get-metric-statistics --namespace AWS/RDS --metric-name ServerlessDatabaseCapacity \
  --dimensions Name=DBClusterIdentifier,Value="$CLUSTER_ID" \
  --start-time "$(date -u -v-${HOURS}H +%FT%TZ)" --end-time "$(date -u +%FT%TZ)" \
  --period 60 --statistics Average --query 'sort_by(Datapoints,&Timestamp)[].[Timestamp,Average]' --output text

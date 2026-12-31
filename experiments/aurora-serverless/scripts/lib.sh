# ローカル用ヘルパー。source して使う
export AWS_PROFILE=iot AWS_PAGER=""
OUT="$(dirname "${BASH_SOURCE[0]}")/../outputs.json"
export CLUSTER_ID=$(jq -r '.AuroraServerlessExperiment.ClusterId' "$OUT")
export SECRET_ARN=$(jq -r '.AuroraServerlessExperiment.SecretArn' "$OUT")
export INSTANCE_ID=$(jq -r '.AuroraServerlessExperiment.ClientInstanceId' "$OUT")
acu() { aws cloudwatch get-metric-statistics --namespace AWS/RDS --metric-name ServerlessDatabaseCapacity \
  --dimensions Name=DBClusterIdentifier,Value=$CLUSTER_ID --start-time $(date -u -v-${1:-4}M +%FT%TZ) --end-time $(date -u +%FT%TZ) \
  --period 60 --statistics Average --query 'sort_by(Datapoints,&Timestamp)[-1].Average' --output text; }
scaling() { aws rds describe-db-clusters --db-cluster-identifier $CLUSTER_ID --query 'DBClusters[0].[ServerlessV2ScalingConfiguration.MinCapacity,ServerlessV2ScalingConfiguration.MaxCapacity,ServerlessV2ScalingConfiguration.SecondsUntilAutoPause,Status]' --output text; }
inst() { aws rds describe-db-instances --query 'DBInstances[0].[DBInstanceStatus]' --output text; }
ssm() { local CID S
  CID=$(aws ssm send-command --instance-ids $INSTANCE_ID --document-name AWS-RunShellScript --timeout-seconds 900 --parameters "$(jq -n --arg c "$1" '{commands:[$c]}')" --query Command.CommandId --output text)
  for _ in $(seq 1 200); do S=$(aws ssm get-command-invocation --command-id $CID --instance-id $INSTANCE_ID --query Status --output text 2>/dev/null)
    case $S in Success|Failed|TimedOut|Cancelled) break;; esac; sleep 3; done
  aws ssm get-command-invocation --command-id $CID --instance-id $INSTANCE_ID --query '[Status,StandardOutputContent,StandardErrorContent]' --output text; }

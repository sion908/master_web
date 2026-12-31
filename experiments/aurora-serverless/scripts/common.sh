# 共通: Secrets Manager から接続情報を読む。パスワードは標準出力に出さない
set -euo pipefail
: "${SECRET_ARN:?SECRET_ARN を指定してください}"
SECRET_JSON=$(aws secretsmanager get-secret-value --secret-id "$SECRET_ARN" --query SecretString --output text)
export DB_HOST=$(jq -r .host <<<"$SECRET_JSON")
export DB_USER=$(jq -r .username <<<"$SECRET_JSON")
export MYSQL_PWD=$(jq -r .password <<<"$SECRET_JSON")

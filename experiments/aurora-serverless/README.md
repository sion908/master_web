# Aurora serverless (MySQL) 検証

CDK で Aurora MySQL (最小 0 ACU / 最大 4 ACU) を作り、auto-pause と再開時間、ACU の増減を計測する。

- 実行アカウント: `AWS_PROFILE=iot` (ap-northeast-1)
- `npx cdk deploy` / `npx cdk destroy`
- 接続元は Session Manager 経由の EC2。スクリプトは `scripts/` を参照

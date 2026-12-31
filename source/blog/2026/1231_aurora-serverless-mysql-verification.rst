Aurora serverless(MySQL)の0 ACU停止と再開を実測した
=====================================================

.. post:: 2026-12-31
   :tags: AWS, DB
   :author: sion908
   :language: ja
   :location: blog/2026

.. meta::
   :description:
     Aurora serverless(MySQL)をCDKで作り、0 ACUの停止と再開、夜間アクセスの影響を実測。東京の単価も比べ、人が使う時間帯だけ動くWebアプリはRDS for MySQLにした理由をまとめた。

TL;DR
-------

- Aurora serverless(MySQL)を触ったことがなかったので、CDKで作って、停止と再開の挙動を実測した。手元のRDSはMySQLで、一般向けサービスで使えるかを知りたかった。
- 停止中のインスタンスに接続すると、つながるまで **10.5〜12.6秒** かかった。公式ドキュメントの「約15秒以内」の範囲に収まっている。
- 再開後は約2 ACUに上がって約5分続き、そのあと0に戻る。このため、停止と再開を繰り返すと、最小0.5 ACUで置きっぱなしにするより平均ACUが高くなった。
- 起動中に最小ACUを0と0.5の間で切り替えても、張っていた接続は切れなかった。EventBridge Schedulerから ``modifyDBCluster`` を呼んで、時刻で切り替えられる。
- 接続が0本のときの下限は0.5 ACUだった。
- 人が使う時間帯だけ動くサーバーレスのWebアプリなら、DBは **RDS for MySQL** にする。東京リージョンの単価で、メモリが同じ規模で比べると、AuroraのACUはRDSの3倍高い。
- Auroraのほうが安くなるのは、動いている時間がRDSの3分の1以下(1日8時間未満)のとき。Multi-AZにしても、RDSのスタンバイとAuroraのリーダーがどちらも2倍になるので、この比は変わらない。
- 夜間は止まるとはいえ、昼に16時間動くなら届かない。負荷の波が大きくて読めないときは、Auroraを選ぶ理由になる。

検証日は2026-12-30(単価の確認は2026-12-31)、リージョンはap-northeast-1、エンジンは ``8.0.mysql_aurora.3.13.0`` 。2026年4月にAurora Serverless v2はAurora serverlessに改名されたそうだが、この記事ではどちらの名前も使う。

なぜ試したか
--------------

手元のDBはRDSのMySQLで、いまのところ困ってはいない。ただ、今後サーバーレスで組む可能性があるので、Aurora serverlessを一度触っておきたかった。

調べて分かったのは、使う前から気になる点が3つあることだった。

- 0 ACUで止まるなら、夜間は料金が下がるはず。でも一般向けで、初回アクセスが何秒も待たされるのは困る。
- 夜間に誰かが少しアクセスしたら、止まったり動いたりを繰り返すのでは。
- 昼だけ最小を上げる、夜だけ0にする、のような運用ができるのか。

どれもドキュメントを読むだけでは判断しきれなかったので、空のAWSアカウントにCDKで作って測った。

構成
------

CDK(TypeScript)で1スタックにした。

- デフォルトVPCをそのまま使う(NAT Gatewayを作らない)
- Aurora MySQLのライターを1台、``db.serverless`` で作る
- 最小0 ACU、最大4 ACU、自動停止までの時間は300秒
- 接続元はt4g.microのEC2で、Session Manager経由で入る。DBは非公開
- パスワードはSecrets Managerの自動生成

クラスタの定義はこれだけで済んだ。

.. code-block:: typescript

   const cluster = new rds.DatabaseCluster(this, 'Cluster', {
     engine: rds.DatabaseClusterEngine.auroraMysql({
       version: rds.AuroraMysqlEngineVersion.of('8.0.mysql_aurora.3.13.0', '8.0'),
     }),
     credentials: rds.Credentials.fromGeneratedSecret('admin'),
     defaultDatabaseName: 'exp',
     writer: rds.ClusterInstance.serverlessV2('writer', { publiclyAccessible: false }),
     serverlessV2MinCapacity: 0,
     serverlessV2MaxCapacity: 4,
     serverlessV2AutoPauseDuration: cdk.Duration.minutes(5),
     vpc,
     vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
     securityGroups: [dbSg],
     removalPolicy: cdk.RemovalPolicy.DESTROY,
     deletionProtection: false,
   });

エンジンバージョンは指定が要る。``describe-db-engine-versions`` で見ると、0 ACUに対応しているのは3.12以降と8.4系で、既定バージョンは3.10.3だった。つまり何も指定しないと、0 ACUにできない古いバージョンで作られる。

最初は3.14.1を選んだが、CDKのsynthでCloudFormationの検証リストにない、という警告が出た。AWS CLIでは見えているバージョンなので、反映が遅れているだけかもしれない。警告を避けて3.13.0にした。

PerformanceInsightsは使わなかった。ドキュメントによると、PIには最小2 ACU以上が必要で、0 ACUとは両立しない。

停止状態からの再開
--------------------

作成直後は最大の4 ACUで始まり、数分維持したあとで段階的に下がった。デプロイ完了からおよそ10分で0になった。放っておけば、ちゃんと止まる。

止まったところでEC2から接続し、``SELECT 1`` が通るまでの時間を測った。

.. list-table::
   :header-rows: 1

   * - 回
     - 再開にかかった時間
   * - 1
     - 12.6秒
   * - 2
     - 11.6秒
   * - 3
     - 12.4秒

後の実験でも10.5〜12.1秒だった。公式の説明は「通常15秒以内」で、実測はそれより少し短い。再開したときの接続のタイムアウトは、15秒より長く設定してリトライを入れるよう、公式も勧めている。

再開後のACUも見ておくといい。停止前の容量には戻らず、約2 ACUから始まって、アクセスがなくなってから約5分続き、その後0に戻る。つまり、1回つながるごとに「約2 ACU × 約5分」が課金される。この点が、後の実験で効いてくる。

負荷をかけたときのACU
-----------------------

EC2からmysqlクライアントを16並列で5分間動かした。INSERTと集計を繰り返す簡易な負荷で、性能の比較をするものではない。ACUが増減するかを見るのが目的だ。

.. list-table::
   :header-rows: 1

   * - 時間
     - ACU
   * - 開始前(停止中)
     - 0.1
   * - 開始1分後
     - 2.0
   * - 2分後
     - 2.7
   * - 3分後
     - 4.0(最大)

最大の4 ACUには、3分で届いた。意外だったのは下がるときで、負荷が終わっても約3分は4 ACUのままだった。その後2 ACUまで下がり、そこから約7分で0になった。上がるのは速く、下がるのは遅い。

最小ACUの切り替え
-------------------

一般向けサービスなら、昼は止めたくない。夜だけ最小を0にして、朝の開始前に戻す運用ができるかを確かめた。

まず、``modify-db-cluster`` で最小を切り替えた結果。

- **停止中に0から0.5に変えると、再開する。** 約13秒で再開し、クラスタは約3分 ``modifying`` になった。イベントには ``due to user activity`` と出る。
- **起動中に0.5と0を往復しても、接続は切れなかった。** EC2に接続を1本張りっぱなしにして毎秒クエリを投げ、CLIで2回、Schedulerで2回切り替えた。接続IDは最後まで同じで、1,252件のクエリがすべて通った。クラスタは約1.5分 ``modifying`` になるが、その間もクエリは止まらなかった。
- **接続を張ったままだと、最小が0でも止まらない。** 最小を0にした約4分間、ACUは0.5のままだった。

Schedulerからは、``aws-sdk:rds:modifyDBCluster`` のuniversal targetで呼べた。CDKのコードはこうなる。

.. code-block:: typescript

   const schedulerRole = new iam.Role(this, 'SchedulerRole', {
     assumedBy: new iam.ServicePrincipal('scheduler.amazonaws.com'),
   });
   schedulerRole.addToPolicy(new iam.PolicyStatement({
     actions: ['rds:ModifyDBCluster'],
     resources: [cluster.clusterArn],
   }));

   new scheduler.CfnSchedule(this, 'ScaleToZero', {
     scheduleExpression: 'at(2026-12-30T20:15:00)',
     scheduleExpressionTimezone: 'Asia/Tokyo',
     flexibleTimeWindow: { mode: 'OFF' },
     target: {
       arn: 'arn:aws:scheduler:::aws-sdk:rds:modifyDBCluster',
       roleArn: schedulerRole.roleArn,
       input: JSON.stringify({
         DbClusterIdentifier: cluster.clusterIdentifier,
         ApplyImmediately: true,
         ServerlessV2ScalingConfiguration: { MinCapacity: 0, MaxCapacity: 4 },
       }),
     },
   });

検証では1回限りの ``at()`` にしたが、本番ならcron式で毎日回すことになる。昼の開始に合わせるなら、少し前に最小を上げておくといい。止まっている状態で上げると再開が走って約13秒かかるので、ユーザーが来る前に済ませておきたい。

夜間の散発アクセス
--------------------

一番知りたかったのはここだ。最小0、停止までの時間300秒のまま、一定間隔で1回だけ接続して ``SELECT 1`` を実行した。

.. list-table::
   :header-rows: 1

   * - アクセス間隔
     - 何が起きたか
     - 平均ACU
   * - 4分(5回)
     - 一度も止まらなかった。初回の11.5秒以外は待ちなし
     - 0.99
   * - 6分(4回)
     - 3回とも止まった直後にあたり、約12秒待った
     - 1.51
   * - 8分(4回)
     - 4回とも止まっていて、約11秒待った
     - 1.40

平均ACUは、CloudWatchの ``ServerlessDatabaseCapacity`` の1分平均を単純に平均したもので、請求額とは違う。4分間隔の数字には、最初の8分ほどの2 ACUが含まれている。それを除くと、4分間隔は0.5 ACUで落ち着いていた。

6分間隔が一番まずかった。ACUが0.5まで下がったあと、停止するのがちょうどアクセスの直前になり、毎回12秒待たされる。なのに、平均ACUは4分間隔の約1.5倍もある。

仕組みとしては、停止と再開のたびに約2 ACUを約5分払うので、頻繁に再開するほど、停止による節約が消える。夜間に10分に1回くらいアクセスが来るなら、止めずに最小0.5 ACUで置いたほうが、安くて待たされないことになる。

試行は各パターン4〜5回だけなので、傾向として読んでほしい。

最小0.5 ACUのアイドル下限
---------------------------

最小を0.5にして接続を全部切り、14分間見た。ACUは0.5のまま動かず、停止もしなかった。最小を0.5に変えた直後は1.5 ACUだったので、0.5に落ち着くまでに約6分かかっている。

最小0で起動しているだけのときも、アクセスが続く間は0.5まで下がり、0にはならなかった(4分間隔の実験)。この下限は、最小を0にしても変わらないらしい。

単価の比較
------------

止まっている間は課金されないとはいえ、動いている間の単価が高ければ意味がない。東京リージョンの単価を、AWS Pricing APIで取得した(2026-12-31、オンデマンド、Aurora StandardとMySQL)。

.. list-table::
   :header-rows: 1

   * - 項目
     - 単価
   * - Aurora serverless(MySQL)
     - 0.15 USD / ACU時間
   * - RDS MySQL db.t4g.micro(1 GiB)
     - 0.025 USD / 時間(Multi-AZは0.05)
   * - RDS MySQL db.t4g.small(2 GiB)
     - 0.05 USD / 時間(Multi-AZは0.101)
   * - RDS MySQL db.t4g.medium(4 GiB)
     - 0.101 USD / 時間(Multi-AZは0.202)

1 ACUは約2 GiBなので、メモリを揃えると、0.5 ACU(1 GiB)は0.075 USD / 時間で、db.t4g.microの3倍になる。1か月730時間で計算すると、こうなる。

.. list-table::
   :header-rows: 1

   * - 構成
     - 月額の目安
   * - Aurora 0.5 ACUを24時間
     - 約55 USD
   * - Aurora 0.5 ACUを昼16時間だけ(夜は0 ACU、月480時間)
     - 約36 USD
   * - RDS db.t4g.micro(Single-AZ、24時間)
     - 約18 USD
   * - RDS db.t4g.micro(Multi-AZ、24時間)
     - 約37 USD

ストレージ、I/O、バックアップ、RDS Proxyは含めていない。Auroraのストレージ単価は確認できていない。

Auroraが安くなる条件は、動いている時間がRDSの3分の1以下のときで、1日だと8時間未満になる。昼16時間では、止まる8時間を足しても届かない。しかも実測では、アクセスのたびに約2 ACUが約5分続くので、実際のACUは0.5より大きくなりやすい。

Multi-AZを入れても、この比は変わらない。RDSのMulti-AZはスタンバイの分だけ単価がちょうど2倍になる。Auroraで同じ可用性を取るなら、リーダーを足すことになり、こちらも2倍だ。公式ブログによると、ライターが再開すると、フェイルオーバー優先度0と1のリーダーも一緒に再開するらしいので、止まっているときも2台分が一緒に動く。

Auroraをリーダーなしの1台にして、RDSのMulti-AZと比べると、Auroraのほうが有利な範囲は3分の2(1日16時間)まで広がる。ただ、この比較は可用性が揃っていない。リーダーがないと、インスタンスに障害が出たときの切り替え先がなく、復旧に時間がかかる(今回は未検証)。

DBの選び方
------------

人が使う時間帯だけ動く、サーバーレスのWebアプリなら、自分はRDS for MySQLにする。理由は単価で、昼に16時間動く、しかも本番でMulti-AZにするなら、Auroraが安くなる場面がない。

Auroraを選ぶのは、次のようなときだと思う。

- 負荷の波が大きく、読めない。ACUが自動で追従する。ただし、実測では最大まで約3分かかる
- 利用が1日8時間未満で、夜間は誰も来ないと、ログで確認できている。朝はSchedulerで先に最小を上げておく
- 読み取りを増やしたい。リーダーを足しやすい

Lambdaから使うなら、接続数の急増に備えてRDS Proxyが要りそうだ。これはRDSでもAuroraでも変わらない。Data APIはAuroraの機能で、今回は試していない。

つまずいた点
--------------

- ``ts-node`` が、入れたTypeScriptのバージョンで起動時に落ちた。``tsx`` に替えたら動いた。
- 既定のエンジンバージョンが0 ACU非対応だった。バージョンを明示する。
- 検証用にCDKを ``bootstrap`` すると、S3バケットとIAMロールが残る。使わなくなったら消す。

検証の限界
------------

- 各パターンの試行回数は4〜5回で、サンプルは少ない。
- 単価はPricing APIで確認したが、ストレージとI/Oは含めていない。実際の請求額は見ていない。ACUの平均値は、CloudWatchの値で比べている。
- リーダーを足した構成、RDS Proxy、Lambdaからの接続、Data APIは試していない。
- 負荷は簡易で、性能比較には使えない。
- 検証が終わったあと、``cdk destroy`` で全部消した。RDSのスナップショットも残っていない。

参考
------

- `Aurora serverless の仕組み <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2.how-it-works.html>`_
- `Scaling to Zero ACUs with automatic pause and resume <https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html>`_
- `Introducing scaling to 0 capacity with Amazon Aurora Serverless v2 (AWS Database Blog) <https://aws.amazon.com/blogs/database/introducing-scaling-to-0-capacity-with-amazon-aurora-serverless-v2/>`_
- `Amazon Aurora の料金 <https://aws.amazon.com/rds/aurora/pricing/>`_
- `Amazon RDS for MySQL の料金 <https://aws.amazon.com/rds/mysql/pricing/>`_
- `Evaluating the right fit for your Amazon Aurora workloads: provisioned or Serverless v2 (AWS Database Blog) <https://aws.amazon.com/blogs/database/evaluating-the-right-fit-for-your-amazon-aurora-workloads-provisioned-or-serverless-v2/>`_

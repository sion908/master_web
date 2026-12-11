Raspberry Pi Zero WをAWS IoTのShadowとCommandsで操作する
========================================================

.. subtitle:: vol.3 設定変更と即時実行編

.. post:: 2026-12-10
   :tags: AWS, IoT, 個人開発, 運用
   :author: sion908
   :language: ja
   :location: blog/2026

.. meta::
   :description: AWS IoTのDevice ShadowとCommandsを、armv6のRaspberry Pi Zero Wで試した。desiredの変更が反映される条件、切断中の変更、Commandsの応答時間、Fleet Indexingで版を検索する際のつまずきを記録する。

JobsはPiに更新を配る仕組みだった。それでは、実行中のエージェントの設定を変えたいときや、いまのメモリ残量を聞きたいときはどうするか。更新のたびにバイナリを配るのは大げさだ。AWS IoTには、この用途向けにDevice ShadowとCommandsがある。同じPi Zero Wで両方を試した。

結論は、Shadowは「あるべき設定」をAWS側に置いておく仕組みで、切断中に変えた設定も復帰後に反映された。Commandsは1台への即時の問い合わせで、結果は約1秒で返った。どちらもJobsより軽い。ただ、使い分けは機能名ではなく、「結果を待つか」「状態を残すか」で決まると感じた。

:doc:`vol.2 </blog/2026/1207_iot-zerow-jobs-self-update>` の続きで、機体と構成は同じだ。


Device Shadowの設計
-------------------

ShadowはThingごとに持てるJSONで、 ``desired`` (こうあってほしい状態)と ``reported`` (デバイスが報告する実際の状態)を分けて持つ。両者に差があると、AWSが ``delta`` を作って、デバイスに通知する。

今回Shadowに載せたのは2つだ。

- ``appVersion`` : エージェントのバージョン(reportedのみ)
- ``telemetryIntervalSec`` : テレメトリの送信間隔(秒)。desiredで変更できる

Pi側の動きはこうした。

1. MQTTに接続するたびに、reportedに ``appVersion`` と現在の間隔を送る。
2. 続けて ``$aws/things/<thing名>/shadow/get`` に空のメッセージを送り、AWS側のdesiredを取りにいく。
3. ``delta`` か ``get/accepted`` でdesiredを受けたら、値を検証して適用し、reportedを更新する。

3番の検証は、整数で5〜3600だけを受け付ける。範囲外や文字列は適用せず、reportedも変えない。deltaは残るので、不正なdesiredがあることはAWS側から見える。

2番の ``get`` は、vol.2でJobsに ``start-next`` を送っていたのと同じ考え方だ。切断中に変わったdesiredは、通知を購読しているだけでは取りこぼす。接続のたびに自分から取りにいく形にしておけば、復帰直後の状態が揃う。


Shadowの試験
------------

AWS CLIでdesiredを書き換えて、reportedが追従するかを見た。

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - desired
     - 結果(reportedの ``telemetryIntervalSec`` )
   * - 30
     - 30に変わった。deltaは解消
   * - 2(範囲外)
     - 30のまま。deltaが残った
   * - ``"abc"`` (型不正)
     - 30のまま。deltaが残った
   * - 10
     - 10に戻った。deltaは解消

どれも書き込みから数秒以内に結果が出た。 ``tests/zerow-test.sh shadow`` でこの4ケースを再実行できる。

次に、切断中にdesiredを変える試験をした。Piが繋がっているWi-Fiを切り、切断を検知した直後にdesiredを45秒にした。

.. code-block:: text

   00:07:08 切断を検知
   00:07:14 切断中に desired=45 を設定。reported=10 のまま
   00:09:32 再接続を検知
   00:09:41 復帰後 reported=45

再接続から9秒以内にreportedが45になった。切断の検知は、Fleet Indexingの接続状態( ``connectivity.connected`` )をポーリングして行っている。


CommandsはJobsと何が違うか
--------------------------

Commandsは、1台のデバイスに指示を送って、結果を返してもらう機能だ。再利用できる指示(Command)を先に作り、それを対象のデバイスに実行(Execution)させる。実行は ``CREATED`` 、 ``IN_PROGRESS`` 、 ``SUCCEEDED`` などの状態を持ち、AWS側から結果を取得できる。

今回は2つ作った。

- ``zerow-uptime`` : 稼働時間と負荷を返す
- ``zerow-meminfo`` : メモリとスワップの残量を返す

どちらも ``{"action":"uptime"}`` のような固定のペイロードで、デバイス側は ``/proc`` を読んで返すだけにした。許可する ``action`` は2つに限り、知らない値には ``REJECTED`` を返す。シェルは一切呼ばない。リモートから任意のコマンドを実行できる仕組みは作りたくなかった。

デバイスは ``$aws/things/<thing名>/...`` ではなく、次のトピックを購読する。

.. code-block:: text

   $aws/commands/things/<thing名>/executions/+/request/json

``+`` の部分が実行IDで、応答は同じ実行IDのトピックの ``response/json`` に返す。まず ``IN_PROGRESS`` を送り、続けて ``SUCCEEDED`` と結果を送る。

.. code-block:: json

   {
     "status": "SUCCEEDED",
     "result": {
       "uptime_sec": {"s": "1336.89"},
       "idle_sec": {"s": "1154.68"},
       "load1": {"s": "0.21"}
     }
   }

結果の値は、文字列なら ``s`` 、真偽値なら ``b`` というキーで型を示す必要がある。 ``get-command-execution`` で読み出すと、このキーが大文字( ``S`` )で返ってきた。


つまずいた点
------------

Commandsまわりでは、AWS CLIで3か所つまずいた。

1つ目は、 ``create-command`` のペイロードの指定だ。ドキュメントの別ページを見て ``payloadBlob`` と書いたら、 ``Unknown parameter in payload: "payloadBlob", must be one of: content, contentType`` と叱られた。正しくは ``content`` にBase64の文字列を入れる。

.. code-block:: sh

   aws iot create-command --command-id zerow-uptime --namespace AWS-IoT \
     --payload '{"content":"eyJhY3Rpb24iOiJ1cHRpbWUifQ==","contentType":"application/json"}'

2つ目は、実行を始めるときのエンドポイントだ。ドキュメントには ``iot:Jobs`` のエンドポイントを使うとあったが、 ``describe-endpoint --endpoint-type iot:Jobs`` はエラーになった。

.. code-block:: text

   IoT Jobs and Commands APIs are now available through iot:Data-ATS endpoints instead of iot:Jobs endpoints. Please use iot:Data-ATS.

``iot:Data-ATS`` のエンドポイントに ``https://`` を付けると通った。実行は ``aws iot-jobs-data start-command-execution`` で、IoT Dataではなくjobs-dataの側に入っている点も、探すのに少し手間取った。

3つ目は、IoTポリシーだ。CommandsとShadowのトピックを追加しないと、購読も応答も拒否される。ポリシーに入れたのは、 ``$aws/things/<thing名>/shadow/*`` と ``$aws/commands/things/<thing名>/executions/*`` で、どちらも ``${iot:Connection.Thing.ThingName}`` で自分のThingだけに絞った。


応答時間
--------

``uptime`` を3回実行して、実行開始から ``SUCCEEDED`` を読み取れるまでの時間を測った。結果は1.0秒、1.2秒、1.0秒で、AWS CLIの起動時間を含んでいる。

Jobsの更新は、Job作成から完了まで約27秒だった。比較できる処理ではないが、「いま聞く」用途にJobsは向かないと、数字を見て納得した。

.. list-table::
   :header-rows: 1
   :widths: 20 40 40

   * - 項目
     - Commands
     - Jobs
   * - 対象
     - 1台に即時
     - 1台以上、状況に応じて段階配布
   * - 結果の受け取り
     - 約1秒で返る
     - デバイスが処理できるタイミングで返る
   * - デバイスが停止中
     - 既定のタイムアウトは10秒(今回は30秒に設定)。今回は検証していない
     - ``QUEUED`` で保持され、復帰後に実行された
   * - 向く用途
     - 状態の問い合わせ、単発の操作
     - 更新、段階展開、失敗時の中止

Commandsの停止中の挙動は、ドキュメントを読んだだけで、実機では試していない。


Fleet IndexingでShadowの版を検索する
------------------------------------

Shadowに ``appVersion`` を載せた理由は、版で機器を検索したかったからだ。Fleet Indexingのインデックス設定を ``REGISTRY_AND_SHADOW`` にして、接続状態も有効のままにした。

.. code-block:: sh

   aws iot update-indexing-configuration \
     --thing-indexing-configuration \
     thingIndexingMode=REGISTRY_AND_SHADOW,thingConnectivityIndexingMode=STATUS

   aws iot search-index --query-string 'shadow.reported.appVersion:v5-shadow' \
     --query 'things[].thingName' --output text

設定を変えた直後の検索は、空の結果が返った。あとで ``describe-index`` を見ると状態は ``ACTIVE`` で、Shadowの内容だけがまだ載っていなかった。reportedを1回更新(今回はdesiredの再設定)すると、次の検索から ``sion908-zerow`` が見つかった。

検索できるようになれば、 ``NOT shadow.reported.appVersion:v6`` のように「古い版の機器だけ」を取り出せる。台数が増えたら、これをJobsの対象にする使い方が現実的だと思う。1台しか持っていないので、そこまでは試せていない。


ergoに書かせた範囲
------------------

ShadowとCommandsのGoコードも、 ``amazon-ergo`` に書かせた。 ``shadow.go`` と ``commands.go`` に、既存のJobsの実装に合わせて、通信と入出力を差し替えられる形で書いてもらい、テストも付けさせた。

指示には、範囲外や型不正の扱い、 ``action`` の許可リスト、シェルを呼ばないこと、実行IDを英数字とハイフンに限ることを書いた。 ``go test -race`` は通り、実機でもShadowの4ケースとCommandsの2つがPASSした。reportedの更新が古い値で上書きされないよう直列化する処理は、指示に入れていなかった部分だ。実装を読んで気づき、意図に合っていると判断した。

配備はSSHなしで済ませた。vol.2のJobsで ``v5-shadow`` として配り、Job作成から約30秒で ``SUCCEEDED`` になっている。


料金
----

Shadowとレジストリの操作は100万回あたり1.50 USDだ。Fleet Indexingの更新と検索も、今回の規模ではほぼ0だった。Cost Explorerには、 ``RegistryAndShadowOperations`` が2件で0.000003 USDと出ている。

Commandsの実行料金は、記事を書いている時点のCost Explorerにまだ出ていない。料金ページには「コマンド実行とMQTTメッセージが課金対象」と書かれているだけで、実行あたりの単価は確認できなかった。数日後に請求が反映されたら、このシリーズの最後の回で追記する。


次回に向けて
------------

次は、ここまでの検証をまとめて、AWS IoTでPi Zero Wを運用するのは割に合うのかを評価する。メモリとCPU、通信量、料金、障害のときの挙動を、実測した値で並べる。

参考にした資料:

- `AWS IoT Device Shadow サービス <https://docs.aws.amazon.com/iot/latest/developerguide/iot-device-shadows.html>`_
- `AWS IoT Commands の実行と監視 <https://docs.aws.amazon.com/iot/latest/developerguide/iot-remote-command-execution-start-monitor.html>`_
- `AWS IoT Fleet Indexing <https://docs.aws.amazon.com/iot/latest/developerguide/iot-indexing.html>`_
- `AWS IoT Device Management の料金 <https://aws.amazon.com/iot-device-management/pricing/>`_

Raspberry Pi Zero WをAWS IoT Jobsで自己更新する
===============================================

.. subtitle:: vol.2 ロールバック編

.. post:: 2026-12-09
   :tags: AWS, IoT, 個人開発, 運用
   :author: sion908
   :language: ja
   :location: blog/2026

.. meta::
   :description: AWS IoT Jobsで、armv6のRaspberry Pi Zero WにGo製エージェントを遠隔更新した。更新成功、ハッシュ不一致、起動しないバイナリのロールバック、オフライン復帰を実機で確かめた結果と料金を記録する。

Raspberry Pi Zero Wで動かしているGo製のエージェントを、SSHせずに更新したい。更新したバイナリが起動しなかったら、自動で前の版に戻ってほしい。AWS IoT Jobsでこれができるかを、実機で確かめた。

結論から書くと、更新は約27秒で終わった。起動しないバイナリを配っても、約50秒で前の版に戻り、Jobは失敗として記録された。電源を切っていた間に作ったJobと、Wi-Fiを切っていた間に作ったJobも、復帰後に実行された。更新の最中に電源を抜く試験はまだやっていない。

:doc:`vol.1 </blog/2026/1205_iot-zerow-secure-tunneling>` に続く第2回で、Pi Zero Wは同じ機体を使っている。


Jobsがやってくれること、やってくれないこと
------------------------------------------

JobsはAWS側にジョブ文書(JSON)を置き、対象のデバイスに配る仕組みだ。デバイスは実行の状態を ``IN_PROGRESS`` 、 ``SUCCEEDED`` 、 ``FAILED`` のどれかでAWSに返す。配布の制御や状態の記録はAWSがやる。

ただし、ファイルをダウンロードして差し替え、再起動するところはデバイス側の仕事で、AWSは何も提供しない。公式のIoT Device Clientはarmv6に対応していないので、この部分もvol.1と同じくGoで自作した。つまりJobsの記事というより、Jobsのプロトコルに乗るエージェントを書く記事になる。


更新の流れ
----------

更新は次の順で進む。

1. 手元で ``make release VERSION=v2`` を実行し、armv6向けの静的バイナリを作る。
2. バイナリをS3に置き、sha256を付けたジョブ文書でJobを作る。
3. エージェントがJobを受け取り、署名付きURLからバイナリをダウンロードする。
4. sha256を照合し、一致したら現行のバイナリを ``.prev`` に退避して差し替える。
5. 状態ファイルを書いてプロセスを終了する。systemdの ``Restart=always`` が新しいバイナリを起動する。
6. 新しいバイナリが接続を済ませたら、Jobを ``SUCCEEDED`` として報告する。

ジョブ文書はこの形にした。

.. code-block:: json

   {
     "operation": "update-agent",
     "version": "v2",
     "url": "${aws:iot:s3-presigned-url:https://<バケット名>.s3.ap-northeast-1.amazonaws.com/releases/zerow-v2-arm6}",
     "sha256": "1418f2a8f6c9f276171fb22785f8482cd040c5831bd19ceb94c12ebc4765ee6e",
     "healthCheckSeconds": 30
   }

``url`` の ``${aws:iot:s3-presigned-url:...}`` は、AWS IoTがJob配布時に署名付きURLへ置き換えてくれる記法だ。S3バケットは公開せず、IoTに引き受けさせるIAMロールには ``releases/*`` への ``s3:GetObject`` だけを許可した。Job作成時に ``--presigned-url-config`` でこのロールと有効期限(600秒)を渡す。


自己更新でいちばん怖いところ
----------------------------

エージェント自身を更新する場合、新しいバイナリが起動しなかったら、更新したエージェントは失敗を報告できない。報告するプロセスがいなくなるからだ。

そこで、systemdの ``ExecStart`` に小さなシェルスクリプト ``launch.sh`` を挟んだ。Goの本体が壊れていても、シェルなら動く。

.. code-block:: sh

   # update-state.json があれば起動回数を1増やす
   # 3回を超えたら zerow.prev を zerow に戻してから起動する
   if [ -f "$state" ]; then
       boot_attempts=$((boot_attempts + 1))
       write_boot_attempts "$boot_attempts"
       if [ "$boot_attempts" -gt "$max_boot_attempts" ]; then
           cp "$exe.prev" "$rollback_tmp" && chmod 755 "$rollback_tmp" && mv -f "$rollback_tmp" "$exe"
       fi
   fi
   exec "$exe"

更新を始めるときにGo側が ``update-state.json`` を書く。新しいバイナリが無事に起動してJobを報告したら、このファイルを消す。消えないまま起動が3回失敗すると、4回目の起動で ``launch.sh`` が ``.prev`` に戻す。戻したあとも状態ファイルは残してあるので、古い版のエージェントが起動したときに「更新に失敗して戻った」とJobを ``FAILED`` で報告できる。

Piには ``jq`` が入っていない。そこで状態ファイルは1行のJSONにして、起動回数の読み書きは ``sed`` と ``grep`` で済ませた。


ergoに実装を任せた
------------------

エージェント側のGoコード(ダウンロード、ハッシュ照合、状態ファイル、Jobの状態報告)と ``launch.sh`` は、Kiro CLIの ``amazon-ergo`` モデルに書かせた。vol.1でトンネルの通知ハンドラを書かせたのと同じ進め方だ。

ファイル操作とHTTPを差し替え可能にして、ユニットテストで成功、ハッシュ不一致、不正なジョブ文書、同じバージョンへの更新、二重通知などを確認させている。署名付きURLにはアクセス用の署名が含まれるので、ログにも失敗理由にも出さないよう指示に入れた。実装を読んで、そのとおりになっていることを確認した。

``go vet`` 、 ``go test -race`` 、 ``launch.sh`` のシェルテストはすべて通った。ただ、これが通っても実機で動く保証にはならない。以下の試験は、実機のPi Zero Wで行った。


実機で試した4パターン
---------------------

試験は ``tests/zerow-test.sh`` というシェルスクリプトにまとめた。コマンドごとにPASSかFAILを出す。

.. list-table::
   :header-rows: 1
   :widths: 24 46 30

   * - パターン
     - 結果
     - 時間
   * - v1からv2への更新
     - ``SUCCEEDED`` 。稼働中のバイナリのsha256が配布したものと一致した
     - 約27秒(Job作成から完了)
   * - sha256が一致しない
     - 適用せず ``FAILED`` (``sha256 mismatch`` 、 ``step: verify`` )。バイナリは変わらない
     - 数秒
   * - 起動しないバイナリ(``exit 1`` するだけのスクリプト)
     - ``launch.sh`` が ``.prev`` に戻し、 ``FAILED`` ( ``rolled back, health check failed`` )。サービスは復旧した
     - 約50秒
   * - エージェント停止中にJobを作る
     - ``QUEUED`` のまま残り、起動後に実行されて ``SUCCEEDED``
     - 起動後すぐ

起動しないバイナリは、 ``#!/bin/sh`` の1行目に ``exit 1`` を書いただけのファイルだ。sha256は正しく計算して配ったので、ダウンロードも照合も通り、起動だけが失敗する。ロールバックの試験としてはこれで足りた。

1つ目の更新の間、エージェントのピークメモリ(VmHWM)は約7.7MBだった。Pi Zero Wのメモリは426MiBなので、更新のためにメモリが足りなくなる心配はない。


オフラインの試験は2通りやった
-----------------------------

ここまでの「エージェント停止」は、オフラインの模擬にすぎない。ネットワークや電源が実際に落ちたときの挙動は別だと思い、2つ追加した。

1つ目は、Piの電源を切った状態でJobを作り、あとから電源を入れた。QUEUEDになったJobは約4分間そのまま残り、Piが起動して接続すると、実行を始めて26秒ほどで ``SUCCEEDED`` になった。

2つ目は、電源を入れたままPiが繋がっているWi-Fiを切った。接続状態はFleet Indexingで見ている(後述)。切断を検知した約10秒後にJobを作り、約3分後にWi-Fiを戻すと、MQTTは自動で再接続した。再接続の約1秒後に ``SUCCEEDED`` になった。

.. code-block:: text

   08:30:29 切断を検知
   08:30:58 切断中のJob状態: QUEUED
   08:33:23 再接続を検知(MQTT自動再接続)
   08:33:24 復帰後のJob状態: SUCCEEDED

エージェントは、MQTTに接続するたびに ``$aws/things/<thing名>/jobs/start-next`` を送って次のJobを取りにいく設計にしてある。再接続の直後にJobが動いたのは、この設計のおかげだと思う。通知を受けるだけの作りだと、切断中に作られたJobを取りこぼす可能性がある。


試験でいちばん役に立ったもの
----------------------------

切断を検知してJobを自動で作る監視スクリプトを書いたのが、いちばん役に立った。Wi-Fiを切る、戻す、の操作だけ自分がやればよく、判定は全部スクリプトに任せられたからだ。

接続状態の取得には、Fleet Indexingの接続状態インデックスを有効にして、 ``search-index`` で ``connectivity.connected`` を見た。Piに入れない状況でも、AWS側だけで切断と復帰が分かる。

.. code-block:: sh

   aws iot update-indexing-configuration \
     --thing-indexing-configuration \
     thingIndexingMode=REGISTRY,thingConnectivityIndexingMode=STATUS

   aws iot search-index --query-string "thingName:sion908-zerow" \
     --query 'things[0].connectivity.connected'

有効にした直後は ``IndexNotReadyException`` が返るので、少し待つ必要がある。


料金
----

AWSの請求(Cost Explorer)で確認した。Jobsの実行は19回で、費用は0 USDだった。月50回までは無料枠があり、超えた分は1回0.003 USDらしい。

今回の検証では、IoT Coreのメッセージ(11,358件)が約0.014 USD、S3が約0.0004 USDだった。つまりJobsを使うこと自体の費用は、ほぼ無視できる。

一方で、vol.1のSecure Tunnelingは東京リージョンで1本1.20 USDだった。vol.1では「1USD」と書いていたが、実測で訂正する。4本で4.80 USD、税込みでこの週の請求額の大部分を占めた。


まだ確かめていないこと
----------------------

更新の途中で電源を抜いた場合は、試していない。ダウンロード中、バイナリの差し替え直後、再起動直後の3か所で試したいと考えている。状態ファイルはfsyncとrenameで書く作りにしたが、実測はまだだ。SDカードを壊すかもしれないので、手が空いたときに慎重にやる。

台数は1台だけだ。段階展開や失敗率による中止といったJobsの機能は、試す意味が薄いので触れていない。


次回に向けて
------------

次は、Device ShadowとCommandsを使い、設定の変更と即時の操作を試す。Jobsが「配って更新する」仕組みだとすると、Commandsは「1台に今すぐ聞く」仕組みで、約1秒で結果が返った。この差を、同じPiで続けて見る。

参考にした資料:

- `AWS IoT Jobs <https://docs.aws.amazon.com/iot/latest/developerguide/iot-jobs.html>`_
- `ジョブ文書での署名付きURL <https://docs.aws.amazon.com/iot/latest/developerguide/create-manage-jobs.html>`_
- `AWS IoT Device Management の料金 <https://aws.amazon.com/iot-device-management/pricing/>`_

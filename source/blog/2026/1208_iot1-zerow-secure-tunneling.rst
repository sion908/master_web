Raspberry Pi Zero WにAWS IoT Secure Tunnelingで入る
===================================================

.. subtitle:: vol.1 armv6のlocalproxyビルド編

.. post:: 2026-12-08
   :tags: AWS, IoT, 個人開発, 運用
   :author: sion908
   :language: ja
   :location: blog/2026

.. meta::
   :description: ARMv6のRaspberry Pi Zero Wで、AWS IoT Secure Tunnelingのlocalproxyが動くかを検証した。Raspbian trixieのコンテナでビルドし、ポート開放なしでSSHできた。つまずいた2点も記録する。

自宅のRaspberry Pi Zero Wに、ルーターのポートを開けずに外から入りたい。AWS IoT Secure Tunnelingを使えば入れるはずだが、手元の機体はARMv6(armv6l)で、公式のIoT Device Clientが対応するアーキテクチャに含まれない。Secure Tunnelingの接続側は ``localproxy`` というC++製のプログラムだ。これが動かなければ、この機能は使えない。

結論から書くと、 ``localproxy`` v3.3.1はRaspbian trixieのコンテナでビルドでき、Pi Zero W上で動いた。トンネルを開いてSSHし、 ``hostname`` と ``uname -m`` の結果を受け取るところまで確認した。ビルドでは、OpenSSLの静的リンクとRaspbianミラーの不整合で2回止まった。

このシリーズは、同じPi Zero WをAWS IoTで遠隔運用する試みで、今回が第1回になる。実機の検証はまだ途中で、続きの回は結果が出てから書く。


検証した機体
------------

.. code-block:: text

   $ cat /proc/device-tree/model
   Raspberry Pi Zero W Rev 1.1
   $ uname -m
   armv6l
   $ getconf LONG_BIT
   32
   $ cat /etc/os-release | head -1
   PRETTY_NAME="Raspbian GNU/Linux 13 (trixie)"

CPUは1コアで最大1GHz、メモリは426MiBだ。Raspberry Pi Zero 2 Wなら64bitのCortex-A53なので、同じ手順は使えないかもしれない。AWSのドキュメントを調べた限り、IoT Device Clientが公式に挙げているアーキテクチャは ``x86_64`` 、 ``aarch64`` 、 ``armv7l`` などで、 ``armv6`` は入っていない。Secure Tunnelingそのものは別物で、ローカルプロキシのソースがGitHubで公開されている。そのためソースからビルドできるかを確かめることにした。


全体の構成
----------

Secure Tunnelingは、通信の両端でそれぞれ ``localproxy`` を動かす。

- source側: 手元のMacで動かす。ローカルのポートで待ち受け、SSHクライアントがそこへ接続する。
- destination側: Pi Zero Wで動かす。受け取った通信を ``localhost:22`` へ渡す。

トンネルを開くと、AWSがsource用とdestination用の二つのアクセストークンを返す。destinationのトークンは、MQTTで ``$aws/things/<thing名>/tunnels/notify`` に通知される。Pi側はこのトピックを購読しておき、通知を受けたらトークン付きで ``localproxy`` を起動する。

公式にはIoT Device Clientがこの購読を担当するが、armv6では使えない。そこで、通知を受けて ``localproxy`` を起動する小さなGo製のエージェントを自作した。


armv6向けのビルド環境
---------------------

Debianのarmhf版はARMv7命令を使う。Pi Zero Wでは動かない可能性が高いので、今回は試さなかった。RaspbianのarmhfはARMv6を基準にしているため、Raspbian trixieのrootfsをDockerの中に作り、そこでビルドした。

Apple SiliconのMacで ``linux/arm/v7`` のコンテナを動かすと、QEMUで実行される。ベースにしたDebian trixieのコンテナの中で ``debootstrap`` を実行し、Raspbianのミラーからrootfsを作った。

.. code-block:: dockerfile

   FROM --platform=linux/arm/v7 debian:trixie
   RUN apt-get update && apt-get install -y debootstrap ca-certificates curl gnupg
   RUN curl -fsSL http://raspbian.raspberrypi.com/raspbian.public.key \
       | gpg --dearmor > /usr/share/keyrings/raspbian.gpg
   RUN debootstrap --arch=armhf --variant=minbase \
       --keyring=/usr/share/keyrings/raspbian.gpg \
       trixie /rootfs http://raspbian.raspberrypi.com/raspbian/

できたrootfsをタール経由で ``docker import`` し、 ``raspbian-trixie:armv6`` というイメージにした。このイメージの中で ``cat /etc/os-release`` がRaspbian GNU/Linux 13を返すことを確認している。


localproxyをビルドする
----------------------

ソースは ``aws-samples/aws-iot-securetunneling-localproxy`` で、CMakeとBoost、OpenSSL、Protocol Buffersに依存する。ビルドは、このイメージの中で次のスクリプトを実行する形にした。QEMU上のため ``make -j1`` で、1時間ほどかかった。失敗してやり直した時間も含む。

.. code-block:: sh

   cmake .. -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF -DLINK_STATIC_OPENSSL=OFF
   make -j1

``-DLINK_STATIC_OPENSSL=OFF`` が、一つ目のつまずきの対処だ。


つまずき1: OpenSSLの静的リンクでzstdのシンボルが見つからない
------------------------------------------------------------

最初はCMakeの既定のまま、OpenSSLを静的リンクしていた。コンパイルは終わったが、リンクの段階で次のエラーが大量に出た。

.. code-block:: text

   undefined reference to `ZSTD_compress'
   undefined reference to `ZSTD_isError'
   ...
   collect2: error: ld returned 1 exit status

静的版の ``libcrypto.a`` がzstdのシンボルを参照していて、リンク対象に ``libzstd`` が入っていないことが原因のようだ。 ``libzstd-dev`` を足す方法もあったが、Pi側にも ``libssl3t64`` は入っているので、動的リンクにした。

``-DLINK_STATIC_OPENSSL=OFF`` を付けてビルドし直したところ、 ``CMakeCache.txt`` に前回の静的ライブラリのパスが残っていた。キャッシュファイルだけを消して再実行すると、コンパイル済みのオブジェクトを使い回してリンクだけがやり直された。


つまずき2: Raspbianミラーの索引と実体が食い違う
-----------------------------------------------

もう一つは、 ``apt-get install`` が404で止まったことだ。

.. code-block:: text

   E: Failed to fetch http://raspbian.raspberrypi.com/raspbian/pool/main/o/openssl/libssl-dev_3.5.9-1~deb13u1_armhf.deb  404  Not Found

パッケージの索引が3.5.9を指しているのに、プールには3.5.10しかなかった。コンテナのapt設定に、複数のミラー(JAIST経由のものなど)が混ざっていたことが原因だと考えている。 ``sources.list`` を ``raspbian.raspberrypi.com`` だけにして、 ``signed-by`` で鍵を指定すると通った。途中で ``/tmp`` の権限がなく ``apt-get update`` が失敗する問題も出たので、 ``chmod 1777 /tmp`` を追加している。

Pi側のlibssl3t64は3.5.9で、ビルド時のlibssl-devは3.5.10になった。同じ3.5系なのでABIの問題は出ず、そのまま動いた。


Pi上で動かす
------------

ビルドしたバイナリは約7.4MBだった。Piへコピーして、 ``--version`` を実行する。

.. code-block:: text

   $ ./localproxy --version
   Running AWS IoT Secure Tunneling Local Proxy version: v3.3.1+5e599ca

``ldd`` で未解決のライブラリがないことも確認した。Boostは静的にビルドされるので、Pi側に追加で入れたパッケージはない。


通知を受けてlocalproxyを起動するエージェント
--------------------------------------------

Goで書いたエージェントは、ClientIDをThing名にしてAWS IoT CoreへMQTT over TLS(8883番)で接続する。購読するのは通知トピックだけで、次のJSONを受け取る。

.. code-block:: json

   {"clientAccessToken": "...", "clientMode": "destination",
    "region": "ap-northeast-1", "services": ["SSH"]}

``clientMode`` が ``destination`` 、 ``services`` に ``SSH`` を含み、リージョンが想定どおりのときだけ、次の形で ``localproxy`` を起動する。

.. code-block:: sh

   AWSIOT_TUNNEL_ACCESS_TOKEN=<token> localproxy -r ap-northeast-1 -d SSH=22 -m dst

アクセストークンは ``-t`` の引数ではなく環境変数で渡した。引数に置くとプロセス一覧に見えてしまうためだ。エージェントのログにもトークンは出していない。同時に動かす ``localproxy`` は一つに絞り、12時間で強制終了する。

PiのIoTポリシーは、接続するクライアントIDと、使うトピックだけに絞った。

.. code-block:: json

   {
     "Version": "2012-10-17",
     "Statement": [
       {"Effect": "Allow", "Action": "iot:Connect",
        "Resource": "arn:aws:iot:ap-northeast-1:<アカウントID>:client/${iot:Connection.Thing.ThingName}"},
       {"Effect": "Allow", "Action": ["iot:Publish", "iot:Receive"],
        "Resource": [
          "arn:aws:iot:ap-northeast-1:<アカウントID>:topic/zerow/${iot:Connection.Thing.ThingName}/*",
          "arn:aws:iot:ap-northeast-1:<アカウントID>:topic/$aws/things/${iot:Connection.Thing.ThingName}/tunnels/notify"]},
       {"Effect": "Allow", "Action": "iot:Subscribe",
        "Resource": [
          "arn:aws:iot:ap-northeast-1:<アカウントID>:topicfilter/zerow/${iot:Connection.Thing.ThingName}/*",
          "arn:aws:iot:ap-northeast-1:<アカウントID>:topicfilter/$aws/things/${iot:Connection.Thing.ThingName}/tunnels/notify"]}
     ]
   }

エージェントはsystemdのユーザーサービスとして常駐させた。rootは使わず、 ``loginctl enable-linger`` で再起動後も自動で起動する。


手元から入る
------------

Mac側では、AWS CLIでトンネルを開き、source側の ``localproxy`` をコンテナで動かす。トークンはここでも環境変数だけで渡している。

.. code-block:: sh

   aws iotsecuretunneling open-tunnel \
     --destination-config thingName=sion908-zerow,services=SSH \
     --timeout-config maxLifetimeTimeoutMinutes=30

   docker run -d --rm -e AWSIOT_TUNNEL_ACCESS_TOKEN \
     -p 127.0.0.1:5555:5555 zerow-localproxy-source \
     -r ap-northeast-1 -s 5555 -b 0.0.0.0 -m src

   ssh -p 5555 yuko@localhost 'hostname; uname -m'

この手順をシェルスクリプトにまとめて、実行すると次のように返った。

.. code-block:: text

   tunnel opened: d79fa219-... (最大 30 分)
   Sion908ZeroRasp
   armv6l
   via-tunnel
   tunnel closed: d79fa219-...

Pi側のエージェントのログには、同じ時刻に ``localproxy started`` と ``localproxy exited`` が残っていた。ルーターの設定は何も変えていない。

source側のコンテナは、macOSでlocalproxyをネイティブにビルドする代わりに選んだ。Apple SiliconのDockerならlinux/arm64で動くため、ビルドは ``-j4`` で、Pi向けよりずっと短く済んだ。


エージェントの常駐コスト
------------------------

エージェントを約85秒動かした時点の実測値を残しておく。

.. list-table::
   :header-rows: 1

   * - 項目
     - 値
   * - メモリ(VmRSS)
     - 約7.1MB
   * - スレッド数
     - 6
   * - CPU時間
     - 約0.3秒(85秒間)

Pi全体の負荷(load average)は約0.4だった。これはエージェント単体ではなく機体全体の値で、ほかのプロセスも含む。メモリ426MiBのうち7MBなので、常駐させても支障は出ていない。計測が短いので、長時間の傾向はまだ分からない。


料金と運用の注意
----------------

AWSの料金ページの例では、Secure Tunnelingは1トンネルあたり1USDだ。ただし東京リージョンの実測は1.20 USDだった(請求額はvol.4に載せている)。検証では最終的に4本のトンネルを作った。失敗した試行でも新しいトンネルを作れば計測される前提で、予算を見ておくほうがよい。Commandsなど他の機能の単価は、この回では確認していない。

トンネルの最大寿命は1分から720分で、既定は12時間だ。閉じたトンネルは再オープンできない。日常的なリモートシェルというより、障害対応のときに開いて使う機能だと感じた。


実装の一部をergoに任せた
------------------------

エージェントのGoコードとテストは、Kiro CLIで使える ``amazon-ergo`` モデルに書かせた。依頼は二つで、MQTTクライアントと通知ハンドラだ。テストとarmv6ビルドは通り、実機でも動いた。ただ、この2件だけで他のモデルとの優劣は言えない。比較はこれからやる。レビューは自分でして、実機での動作確認も自分で行っている。


次回に向けて
------------

armv6でもlocalproxyが動くことは確認できた。次はIoT Jobsを使い、Goで作ったアプリを遠隔で更新する仕組みを試す。更新に失敗したときのロールバックや、オフラインから復帰したときの挙動が論点になる。

参考にした資料:

- `AWS IoT Secure Tunneling <https://docs.aws.amazon.com/iot/latest/developerguide/secure-tunneling.html>`_
- `aws-iot-securetunneling-localproxy <https://github.com/aws-samples/aws-iot-securetunneling-localproxy>`_
- `AWS IoT Device Management の料金 <https://aws.amazon.com/iot-device-management/pricing/>`_

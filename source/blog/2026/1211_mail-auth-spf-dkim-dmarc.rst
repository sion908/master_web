SPF・DKIM・DMARCを自分のドメインで確認する
==========================================

.. post:: 2026-12-12
   :tags: DNS, メール, セキュリティ, ShellScript, ツール
   :author: sion908
   :language: ja
   :location: blog/2026

.. meta::
   :description: SPF、DKIM、DMARCの役割と違いを整理し、dig で自分のドメインの設定を確認するシェルスクリプトを作った。メールを送らないドメインにも必要な設定と、DMARCを入れる理由をまとめる。

SPF、DKIM、DMARCは、どれもDNSのTXTレコードで設定する送信ドメイン認証だ。自分のドメインを調べたところ、DMARCが ``p=none`` のままで、実質的に何も止めていなかった。この記事では3つの役割を整理し、``dig`` で設定を確認するシェルスクリプトを紹介する。

SPFとDKIMを入れていても、DMARCがなければ、他人が自分のドメインを名乗ったメールは受信側で止まらない。DMARCは自分のためというより、メールを受け取る相手と、自分のドメインを信用してくれる相手のための設定だと理解している。IT事業者として顧客のドメインを預かるなら、特に外せない。

また、メールを一切使わないドメインにも設定が要る。使っていないからこそ、なりすましに使われても気づきにくい。

最近は、AIで偽メールの文面を自然な日本語で量産できるようになった。攻撃者が使うドメインを選ぶ手間も減っているのではないかと、自分は見ている。これは調べて裏を取った話ではなく、自分の推測だ。ただ、そうだとすると、メールを使っていないドメインも、なりすましの踏み台として選ばれる側になる。使うか使わないかに関係なく、持っているドメインすべてに最低限の設定を入れておく、という方向で考えている。


3つの違い
---------

それぞれが見ているものが違う。

.. list-table::
   :header-rows: 1
   :widths: 14 40 46

   * - 名前
     - 確認すること
     - DNSの場所
   * - SPF
     - 送信元のIPアドレスが、そのドメインの許可リストに入っているか
     - ドメイン直下のTXT(``v=spf1`` で始まる)
   * - DKIM
     - メールに付いた電子署名を、DNSの公開鍵で検証できるか
     - ``<selector>._domainkey.<ドメイン>`` のTXT
   * - DMARC
     - SPFかDKIMが通り、かつ From のドメインと一致するか。失敗時の扱いも指定する
     - ``_dmarc.<ドメイン>`` のTXT

SPFが見る送信元は、SMTPの封筒(Return-Path)のドメインだ。受信者の画面に出る From とは別物で、SPFだけでは From の偽装を防げない。DKIMも署名したドメイン( ``d=`` )が From と同じとは限らない。この差を埋めるのがDMARCで、SPFかDKIMのどちらかが通り、そのドメインが From と一致(アライメント)していることを要求する。

DMARCには、失敗したメールをどう扱うかを送信側が宣言する役割もある。 ``p=none`` は監視だけ、 ``quarantine`` は隔離、 ``reject`` は拒否だ。宣言がなければ、受信側は自分の判断で扱いを決めるしかない。


DMARCを入れる理由
-----------------

なりすましメールで被害を受けるのは、主に受信した側だ。自分のドメインから来たように見える偽の請求書や、パスワードの再設定を装ったメールを、取引先や顧客が開いてしまう。自分のサーバーは何も侵害されていなくても、ドメインの信用は落ちる。

DMARCを ``p=reject`` にしておくと、対応している受信側は、なりすましメールを拒否できる。顧客のドメインを預かる立場なら、これは提供する側の責任に近いと思う。

もう1つは、受信側の要件だ。Googleは2024年2月から、個人のGmailアカウント宛に1日5,000通以上を送る送信者に、SPF、DKIM、DMARCをすべて設定するよう求めている。DMARCのポリシーは ``none`` でもよい(`Google 送信者のガイドライン <https://support.google.com/a/answer/81126>`_)。送る量にかかわらず、Gmail宛に送るなら、SPFかDKIMのどちらかは必要になる。要件は変わりうるので、運用の前には公式を確認したほうがよい。

最初から ``reject`` にするのは危ない。自分では把握していない送信元(メルマガ配信サービス、問い合わせフォーム、請求システムなど)があると、正規のメールまで届かなくなる。次の順で進めるのが定石らしい。

#. ``p=none`` と ``rua`` を設定し、集計レポートを集める
#. レポートで正規の送信元をすべて洗い出し、SPFとDKIMを整える
#. ``p=quarantine`` にして様子を見る
#. 問題がなければ ``p=reject`` にする


DKIMのセレクタ
--------------

DKIMの公開鍵は ``<selector>._domainkey.<ドメイン>`` というDNS名に置く。この ``<selector>`` がセレクタで、鍵につける名前のことだ。

1つのドメインで複数の鍵を使い分けるために、この仕組みがある。たとえば、自社のメールサーバー用に ``default`` 、Google Workspace用に ``google`` 、メルマガ配信サービス用に ``mail1`` といった具合だ。鍵を更新するときも、新しいセレクタで鍵を追加してから古いほうを消せば、切り替え中に署名の検証が失敗しない。

送信側はメールに署名するとき、ヘッダの ``DKIM-Signature`` に ``d=`` (署名したドメイン)と ``s=`` (セレクタ)を書く。受信側はそれをもとに ``s._domainkey.d`` のTXTを引いて、公開鍵を取得する。セレクタの名前はサービスごとに違い、DNSに一覧を取る標準的な方法がないため、外からは推測で引くしかない。


DMARCレポートのruaとruf
-----------------------

DMARCには、検証結果をドメインの持ち主に送り返す仕組みがある。送り先を指定するのが ``rua`` と ``ruf`` だ。

.. list-table::
   :header-rows: 1
   :widths: 12 30 58

   * - タグ
     - 名前
     - 内容
   * - ``rua``
     - 集計レポート(Aggregate)
     - 受信側が、一定期間(通常は1日)ごとにまとめて送る。送信元IP別の件数と、SPF・DKIM・DMARCの結果が入る。XMLを圧縮した添付ファイルで届く
   * - ``ruf``
     - 失敗レポート(Failure)
     - 認証に失敗したメール1通ごとに送られる。ヘッダなどの一部が入ることがある

``p=none`` の段階で見るのは ``rua`` だ。自分が把握していない送信元が、どこから何通送っているかがわかる。

``ruf`` は、メールの一部を含みうる。Gmailは ``ruf`` に対応しておらず、Googleの公式ドキュメントにも非対応と書かれている。届かないのが普通と考えたほうがよい。 ``fo=1`` は、SPFとDKIMのどちらか一方でもアライメントの取れた成功にならなければ、失敗レポートを求める指定だ。 ``ruf`` がなければ無視される。

宛先は ``mailto:`` で書く。毎日XMLが届くので、Googleは自分のアドレスを使わず、専用のメールボックスやグループ、集計を専門にするサービスを使うよう勧めている。


メールを送らないドメイン
------------------------

取得したまま使っていないドメインや、Webサイト専用のドメインでも、メールの送信元として名乗られることはある。メールを送らないと決めたドメインには、次の3つを置く。

.. code-block:: text

   example.com.             MX    0 .
   example.com.             TXT   "v=spf1 -all"
   _dmarc.example.com.      TXT   "v=DMARC1; p=reject; adkim=s; aspf=s"

``MX 0 .`` はnull MXと呼ばれ、このドメインがメールを受け取らないことを示す(RFC 7505)。SPFの ``-all`` は、許可する送信元が1つもないことを意味する。DMARCは最初から ``reject`` でよい。送るメールがないので、巻き込まれる正規のメールがないからだ。

DKIMについては、過去に使っていた鍵が残っていれば削除する。空の公開鍵( ``p=`` だけ)を置いて、鍵を失効させる方法もある。

``example.com`` は、実際にこの構成になっている。

.. code-block:: text

   $ dig +short MX example.com
   0 .
   $ dig +short TXT example.com
   "v=spf1 -all"
   $ dig +short TXT _dmarc.example.com
   "v=DMARC1;p=reject;sp=reject;adkim=s;aspf=s"

サブドメインも忘れやすい。DMARCの ``sp=`` はサブドメインへの方針で、省略すると ``p=`` と同じになる。使っていないサブドメインを名乗られる事態は、これで防げる。


確認用のスクリプト
------------------

ドメインを渡すと、MX、SPF、DMARC、DKIMを ``dig`` で順に引くシェルスクリプトを作った。

.. code-block:: bash

   #!/bin/bash

   domain="$1"

   echo "Domain: $domain"
   echo "--- MX ---"
   dig "$domain" MX +short
   echo "--- SPF / TXT ---"
   dig "$domain" TXT +short
   echo "--- DMARC ---"
   dig "_dmarc.$domain" TXT +short
   selectors=("${@:2}")
   [ ${#selectors[@]} -eq 0 ] && selectors=(default google selector1 selector2)
   for sel in "${selectors[@]}"; do
     echo "--- DKIM ($sel) ---"
     dig "$sel._domainkey.$domain" TXT +short
   done

第1引数にドメイン、第2引数以降にセレクタを渡して実行する。セレクタを省略すると、よく使われる4つを試す。

DKIMはセレクタ名がわからないと引けないので、スクリプトにもセレクタが要る。省略時に試す ``default`` 、 ``google`` 、 ``selector1`` 、 ``selector2`` は、あくまで当て推量だ。ここで何も出なくても、DKIMが未設定とは言い切れない。メールのヘッダにある ``DKIM-Signature`` の ``s=`` を見れば実際のセレクタがわかるので、それを第2引数に渡せば確実に引ける。

このコードは記事用に短くしたものだ。ドメインが空のときの入力待ちなどは省いている。

また、 ``dig TXT`` はドメイン直下の全TXTを返すので、SPFの行がほかの検証用レコードに埋もれることがある。


実際に引いてみる
----------------

大規模に運用されている例として、 ``github.com`` を引いた。

.. code-block:: text

   --- MX ---
   0 github-com.mail.protection.outlook.com.
   --- DMARC ---
   "v=DMARC1; p=quarantine; sp=reject; pct=100; rua=mailto:dmarc@github.com; ..."
   --- DKIM (google) ---
   "v=DKIM1; k=rsa; p=MIIBIjANBg..."
   --- DKIM (selector1) ---
   selector1-github-com._domainkey.microsoft.onmicrosoft.com.

メールの受信はMicrosoft 365、DKIMのselector1はCNAMEでMicrosoft側の鍵を指している。SPFは外部サービスの ``include`` がいくつも並んでいた。送信元が増えると、SPFの設定は膨らむ。SPFにはDNS参照を10回までとする上限があり(RFC 7208)、 ``include`` を足し続けると超えてしまう。

次に、自分のドメイン ``sion908.tech`` を引いた。最初に引いた結果は次のとおりだ。

.. code-block:: text

   --- SPF / TXT ---
   "v=spf1 include:_spf.onamae.ne.jp ~all"
   --- DMARC ---
   "v=DMARC1; p=none; rua=mailto:info@sion908.tech; ruf=mailto:info@sion908.tech; fo=1"
   --- DKIM (default) ---
   "v=DKIM1; k=rsa; p=MIIBIjANBg..."

SPFもDKIMもあり、DMARCも設定されていた。ただし、足りない点が見つかった。

- DMARCが ``p=none`` なので、なりすましを止めていない
- ドメイン直下に ``p=MIGf...`` から始まるTXTが単独で置かれていた。DKIMの鍵の設定を間違えて貼った跡に見える
- ``rua`` と ``ruf`` の宛先が ``info@sion908.tech`` で、レポートが普段の受信箱に混ざる
- SPFが ``~all`` (ソフトフェイル)で、許可外の送信元を厳密には拒否していない

このうち、不要なTXTを削除し、DMARCを ``p=quarantine`` に変えた。 ``ruf`` の宛先も ``dmarc@sion908.tech`` に分けた。変更後に同じスクリプトで引き直すと、次の結果になった。

.. code-block:: text

   --- DMARC ---
   "v=DMARC1; p=quarantine; rua=mailto:info@sion908.tech; ruf=mailto:dmarc@sion908.tech; fo=1"

``p=none`` から直接 ``quarantine`` にしたので、先に述べた段階的な手順の2番目を飛ばしている。正規の送信元は、お名前.comのメールと、自分が使っているサービスに限られると見ているが、確認できているわけではない。しばらくは隔離されたメールがないか見ていく。残りは、 ``rua`` の宛先の分離、SPFの ``-all`` への変更、問題がなければ ``reject`` への移行だ。


まとめ
------

- SPFは送信元IP、DKIMは署名、DMARCはその結果と From の一致を見て、失敗時の扱いを宣言する
- DMARCは、自分のドメインを信用する相手を守るための設定だ。 ``p=none`` で止めず、 ``reject`` まで進める
- メールを使わないドメインにも、null MX、 ``v=spf1 -all`` 、 ``p=reject`` のDMARCを置く
- ``dig`` を並べたスクリプトで現状を確認できる。DKIMはセレクタ次第なので、ヘッダで確かめる

参考
----

- `RFC 7208: SPF <https://www.rfc-editor.org/rfc/rfc7208>`_
- `RFC 6376: DKIM Signatures <https://www.rfc-editor.org/rfc/rfc6376>`_
- `RFC 7489: DMARC <https://www.rfc-editor.org/rfc/rfc7489>`_
- `RFC 7505: A "Null MX" No Service Resource Record <https://www.rfc-editor.org/rfc/rfc7505>`_
- `Google 送信者のガイドライン <https://support.google.com/a/answer/81126>`_

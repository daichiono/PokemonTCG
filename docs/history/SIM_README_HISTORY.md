<!-- Historical record; current instructions are in root AGENTS.md / HANDOVER.md. Relative links rebased. -->

# 最新：S14-M2-B準備

[上限の実装・費用・残ゲート](../../PokeTCGSim/docs/S14_M2_B_PREPARATION.md)。月10戦/6000要求、原本6GiB/backup8GiB、時間30k秒/private download8GiB月を追加。新control/入口はdisabled既定、未配備です。全体438/438・Node31/31・型/Lint成功、旧180DB/AI94/認証/recipe不変。CF Free/0円本人申告込み通常203〜334円のモデル、実費/Free binding資格は未確認。資源・課金・OS・本番変更なし、学習0。以下は履歴。

# 最新：S14-M2-A2配備前検証

[結果・残ゲート](../../PokeTCGSim/docs/S14_M2_A2_VALIDATION.md)と[未実行配備計画](../../PokeTCGSim/docs/S14_M2_B_DEPLOYMENT_PLAN.md)。gzip/旧JSON読取、backup/復元plan、205ファイルbyte保持context、Linux43wheel/digest固定Dockerfileを追加。全体425/425・Dashboard25/25・型/Lint成功。Linux/実クラウド/全体1,000円は未証明でM2-Bは別承認待ち。AI/既存認証/recipe不変、学習0。以下は履歴。

# 最新：S14-M2-A最小API

[認証・合法1手・永続保存・再取得](../../PokeTCGSim/docs/S14_M2_A_MINIMAL_API.md)を実装。専用12件と別プロセスの実HTTP停止再起動を確認しました。Cloud Run本命、Firestore/GCSアダプターはfake検証まで。実クラウド/Linux/スマホGUI/exportは未完、資源作成・課金・OS変更は別承認待ちです。既存AI/認証/recipe/データは維持、学習は0回。以下は履歴。

# 最新：Cloud Run東京追加調査

[費用・認証・教師互換性](../../PokeTCGSim/docs/S14_CLOUD_RUN_TOKYO.md)。東京公式地域単価から総費用を再計算し、Cloud Runを本命、VPSをfallbackへ。Windows合成120境界の形式検証を実施、実クラウド/Linux/認証連携は未検証。調査設計のみ、M2/API/契約/課金/本番変更/学習なし。以下は履歴。

# 最新：S14-M1B低コスト調査

[実現性](../../PokeTCGSim/docs/S14_M1B_LOW_COST_FEASIBILITY.md)・[費用/容量](../../PokeTCGSim/docs/S14_M1B_COST_COMPARISON.md)・[工程](../../PokeTCGSim/docs/S14_M1B_REVISED_IMPLEMENTATION_PLAN.md)。1対戦向けの単一1/2GBを再評価し、2GB月額上限770円を条件付き推薦。WindowsのQtなし120合成境界×A/Cで資源測定、Linux/API未実測。今回も調査のみ、学習/契約/本番変更なし、M2以降は別承認待ち。以下は履歴。

# 最新：教師収集支援GUI・スマホ対戦調査

Qt「収集状況・不足条件」で収集実績/学習用途許可済み件数・5デッキ不足・既存ゲートを表示。対戦終了時は教師原本とリプレイの別保存を案内します。[操作・検証](../../PokeTCGSim/docs/S14_COLLECTION_SUPPORT.md)。全体403/403、Dashboard25/25、型/Lint成功、旧180DB/AI94照合。学習・正式AI変更・認証変更なし。スマホ対戦は[S14-M1調査](../../PokeTCGSim/docs/S14_M1_CLOUD_MOBILE_FEASIBILITY.md)のみ、M2以降は別承認待ちです。以下は過去の記録です。

# 最新：S14-C基盤（教師データ待ち）

確認範囲の人間教師原本0件のため、学習は行わず監査/分割/未学習独立候補の計画まで実装しました。CLI imitation-inventory/audit/plan。既存Cの特徴抽出のみで、学習済みパラメーターや有効な補正AIはありません。全体395/395（217.358秒、専用23件を含む）、Dashboard25/25、型/Lint成功。旧180DB/AI94ファイル・S14-A/B収集/Coaching/UIソースと形式は不変。次は「人間の判断記録」でCoachingを見ずにプレイを蓄積します。[手順・学習同意・初期ゲート](../../PokeTCGSim/docs/S14_C_IMITATION.md)。S14-D以降は未実装です。

# 最新：S14-B AI Coaching（行動後）

手動対戦/練習で自分の操作を完了後、「AI Coaching（行動後）」から本人の操作と参照A/Cを選びます。選択時点の許可観測だけで理由・合法な代替・不確実性を示し、手を変更しません。支援要求後は同じ対戦の未支援教師収集を停止/拒否します。教師原本/Simulation/実カード成績へ書き込まず、明示保存は私的な.ptcgcoach.jsonへ分離。全体372/372（209.421秒、Coaching20件・教師20件を含む）、Dashboard25/25、型/Lint成功。旧180DB/AI94ファイルとS14-A収集ソース/形式を維持。[操作・CLI・限界](../../PokeTCGSim/docs/S14_B_COACHING.md)。学習・補正・S14-C以降は未実装です。以下のS14-B未着手は過去の履歴です。

# 最新：S14-A 人間の判断記録

手動対戦/人間対AI練習の「人間の判断記録」で対象本人の同意を選び、専用ローカルファイルへ収集できます。開始後の選択のみ、停止・再開・検証・公開要約/明示許可観測出力に対応。原本は非公開情報を含みGit/ネットワークへ送りません。全体352/352（208.536秒、教師専用20件を含む）、Dashboard25/25、型/Lint成功。旧180DB/AI94ファイル不変。初回CLI文字コード1件はUTF-8環境統一後の全体再実行で解消。[操作・CLI・限界](../../PokeTCGSim/docs/S14_A_HUMAN_RECORDS.md)。実カード欠測手入力は隔離し、学習・Coaching・正式AI変更は行いません。S13-Cは公開承認済み、以下の未公開/未着手は当時の履歴です。

# 最新：S13-C Dashboardへの明示移送

比較結果の「保存結果を分析」→「Dashboard用JSON」で安全な公開集計を保存し、DashboardのSimulation専用ページへ取り込めます。CLIは `comparison-dashboard-export PATH OUTPUT`。ネットワーク送信・構築変更・新しいAI対戦は行いません。[利用手順・互換性](../../PokeTCGSim/docs/S13_C_DASHBOARD.md)。

旧A/B結果も読み取り可能、未収集指標はnullを維持。通常のS13-B分析JSONは従来形式のまま、Dashboard専用形式とは区別します。正式AI/式/重み/レシピ/revision5不変、332/332回帰と旧180DB/AI94ファイルの不変・B実行指紋一致を確認。公開反映/S14以降は行っていません。

# 最新：S13-B 対応差・区間・戦術指標

「デッキ版比較」→「保存結果を分析」、または `comparison-analyze PATH [--output analysis.json]` で保存済み比較を読み取り分析できます。新−旧の勝率/得点率差、対応seedの区間、欠測の保守幅、AI感度差、相手/先後/配置/seedの内訳を追加しました。[定義と操作](../../PokeTCGSim/docs/S13_B_ANALYSIS.md)。

新規条件ではマリガン/進化/攻撃操作/直接ダメージ攻撃を公開集計し、未成立/未収集/未処理/途中停止を分けます。旧A結果はそのまま読み取れますが、新しい実行指紋で旧条件を継続せず、保持したa30b417コードを使います。正式AI・式・重み・レシピ/revision5は不変。全体328/328、S13-Cは次指示待ちです。

# 最新：S13-A 保存版比較の実行

Simulatorの「デッキ版比較」で、同じデッキの2保存版・比較AI・共通の相手版/AI・対応seed・先後/配置・停止上限を選び、SQLiteへ条件を固定して実行できます。停止後は未処理IDだけ再開。CLIの `comparison-list/create/run/status/export` 相当の各 `comparison-*` コマンドにも接続しました。[操作例と検証](../../PokeTCGSim/docs/S13_A_VERSION_COMPARISON.md)。

専用入力は登録8版の読取カタログ、Dashboard履歴バックアップ1.2、従来snapshot/交換JSON。履歴バックアップは版比較画面/コマンドだけの対応で、従来の確率解析入力契約は変更しません。実カード記録や所持情報を取り込まず、既存AI/式/重み/レシピは不変。Cの条件付き推薦は維持。S13-B/Cは別指示待ちです。

全体312/312・最終専用19/19、旧172DB整合/hash維持。S12追加研究0戦。以下は過去の記録です。

# PokeTCGSim — 確率分析・ローカル対戦・探索AI

現行の目的は人間が構築したデッキのAI対戦評価です。自動構築・枚数最適化は対象外。S11研究は停止し、S12品質・戦術監査と凍結スクリーニングを完了しました。96ケース検証、3,840予約戦は完走3,837・Baselineの上限到達3、全体278テスト成功。[結果・速度・限界](../../PokeTCGSim/docs/S12_SCREENING.md)。有力候補C/Fの独立評価・Champion選定は未実施。正式AI・旧候補・固定レシピ・ルールrevision4を維持。[計画](../../PokeTCGSim/docs/S12_CHAMPION_PLAN.md)、[S13要件](../../PokeTCGSim/docs/S13_SIMULATION_REQUIREMENTS.md)。以下は履歴です。

S11-Hは承認済み、S11-I1は分析完了・レビュー待ち。[S11_ABLATION.md](../../PokeTCGSim/docs/S11_ABLATION.md) に9項目の倍率・グループ/個別比較・感度・独立確認18,960戦を記録しました。倍率設定はHと別のs11i版で、0〜150%・固定安全処理・指紋付き。既存Hの式とID、正式AI、S9重み、ルール・レシピを維持します。I2のGA・I3の探索再評価は未着手。[初期集団と範囲の提案](../../PokeTCGSim/docs/S11_I2_OPTIMIZATION_PLAN.md) を参照してください。以下のHレビュー待ちは当時の履歴です。

S11-Gまでレビュー承認済み。S11-Hではレックウザの行動後の色・加速枚数・移動費用・攻撃準備を優先し、別版の戦術候補を追加しました。GUIの「S11-H 戦術候補」またはCLIの候補版指定から利用できます。[docs/S11_TACTICAL.md](../../PokeTCGSim/docs/S11_TACTICAL.md) に内容・操作・限界を記録しています。Hはレビュー待ち、80戦の機能確認では改善未確認。正式AI `s6-heuristic-2`、ルール・レシピ・既存重みを維持し、重み再最適化はS11-Iまで行いません。

Hの根拠となる既存17,280戦・73問題局面の分析は [docs/S11_DIAGNOSIS.md](../../PokeTCGSim/docs/S11_DIAGNOSIS.md)。

既存の世代学習・AI League・資源制限・停止/再開の操作は [docs/S11_SELF_PLAY.md](../../PokeTCGSim/docs/S11_SELF_PLAY.md)。保存済み学習を今回再開しません。

S11-Eで集団進化・一様/ブロック交叉・エリート/多様性・保存版再利用とGUI設定を追加。旧方式を残し、同予算A/B/C比較37,440戦を完了しました。Cで交叉由来の作業親更新を確認しましたが、独立最終で優位は未確認。詳細は [docs/S11_CROSSOVER.md](../../PokeTCGSim/docs/S11_CROSSOVER.md)。先行する突然変異のみの追加実験は [docs/S11_EXTENDED.md](../../PokeTCGSim/docs/S11_EXTENDED.md)。

Python 3.12以上のローカルCLI。Sharedの確定済み60枚レシピを使い、初手7枚とサイド6枚の確率を解析値とMonte Carloで計算します。正式仕様v3.0の第14・15節に準拠します。

S10は2026-12-21にレビュー承認済み。Beam Search・ISMCTS・HybridとLevel 1〜5、GUIの探索予算設定、CLI・バッチ・判断ログ・リプレイへの接続を実装しています。操作・予算・非公開情報の境界と比較結果は [docs/S10_SEARCH.md](../../PokeTCGSim/docs/S10_SEARCH.md)。正式AIは `s6-heuristic-2` です。

## 起動方法（PowerShell、プロジェクトルート）

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -e ./PokeTCGSim
    .\.venv\Scripts\python.exe -m poketcgsim.cli list
    .\.venv\Scripts\python.exe -m poketcgsim.cli list --deck rayquaza
    .\.venv\Scripts\python.exe -m poketcgsim.cli analyze --deck rayquaza --card-name シアノ --trials 30000 --seed 81
    .\.venv\Scripts\python.exe -m poketcgsim.cli report --category energy --trials 30000 --seed 81
    .\.venv\Scripts\python.exe -m poketcgsim.cli --snapshot ./export.json report --json
    .\.venv\Scripts\python.exe -m unittest discover -s PokeTCGSim/tests -v

標準の入力は Shared/seed/dashboard.json。Dashboardの交換JSON v1.0.0（fixture）、v1.1.0（現行版を含むデータエクスポート）も読み取り可能です。全履歴バックアップ v1.2.0 は未対応。リポジトリ内でeditable installを利用してください。別のスキーマディレクトリは --schemas で指定できます。

- カード選択は --card-name、--card-id（反復可）、--category のいずれか。
- --basic-id を反復指定すると、明示された全たねポケモンのうち1枚以上を引くまでマリガンした条件付き確率を計算します。未指定時は単純な無条件抽選で、マリガン率は不明（JSON null）。
- JSONには入力とレシピのハッシュ、カードIDと枚数、版、試行数、seed、初手・サイド枚数分布、解析値の正確な分数、MC実測値、Wilson 95%区間、絶対差を保持します。
- 試行数は1〜1,000,000。既定10,000。固定seedで再現できます。

サイドは初手から残り53枚の中で6枚を抽選します。たね分類は未確認のため自動推定しません。エネルギーの初手アクセスは単純な枚数確率です。サーチ、効果、進化成立、攻撃ターン、勝率の検証は以降のPhaseで実装します。

[設計文書](../../PokeTCGSim/docs/DESIGN.md) / [Shared契約](../SHARED_CONTRACT.md)

## Phase S2（基本ルール基盤）

S1はレビュー承認済み。S2のヘッドレス検証は次のコマンドで実行します。

    .\.venv\Scripts\python.exe -m poketcgsim.cli demo --seed 42 --steps 100
    .\.venv\Scripts\python.exe -m unittest discover -s PokeTCGSim/tests -v

demoはS2専用架空カードのデッキで、各合法手の実行前に状態をJSONへ保存し、復元後の結果・イベントと一致することを検証します。最大ステップ数に達した場合はその時点の状態を報告します。

実装済み範囲：60枚の個体IDと所有者、初手・マリガン・任意の追加ドロー、初期配置・サイド、ターンドロー、ベンチ、エネルギー手貼り、通常進化、にげる、単純なテスト用攻撃・コイン、きぜつ・サイドの選択・バトル場補充、サイド取り切り・場のポケモンなし・山札切れによる勝敗。初手・サイドのS1 CLIは従来どおり使用できます。

状態のJSON保存は全非公開情報を含むローカル検証用です。実カードの対戦、弱点・抵抗力、特殊状態の処理、同時きぜつ、トレーナーズ・特性・個別効果、カード合法性の完全検証は今後の範囲です。Sharedの未確認レシピをS2用カード定義に変換しません。

## Phase S3（進行中）

共通トレーナーズ11種類と、カースドボムの架空カード裁定シナリオを実装しました。S3の全5デッキ対戦対応は未完了です。

    .\.venv\Scripts\python.exe -m poketcgsim.cli coverage
    .\.venv\Scripts\python.exe -m unittest discover -s PokeTCGSim/tests -v

coverage はSharedの現行6レシピごとに、実装した効果と公式参照候補、未実装を出力します。実カードの印刷版は未確認のため、公式参照候補と実レシピの同一性は確定していません。完全対戦への変換は未対応カードを含むため拒否します。

S3の保存状態は s3-state-1、ルール定義版2。旧S2の保存状態は互換性がないため読み込み時に拒否します。公式参照の詳細と残課題は [S3公式確認・実装台帳](../../PokeTCGSim/docs/S3_EFFECTS.md)。

現行5デッキの全対面開始条件確認：

    .\.venv\Scripts\python.exe -m poketcgsim.cli matchup-readiness

未確認情報・未対応効果を列挙します。未達の場合は終了コード2。実対戦の成功判定には実カードの確定と全効果の実装が必要です。

現在のS3対戦検証対象は、公式コードを確認した5デッキ・10対面です。

現行の対面スモークテスト（先後各1回）：

    .\.venv\Scripts\python.exe -m poketcgsim.cli matchup-smoke

固定seedの合法手選択で状態保存・復元を検証し、開始できる対面のみ実行します。未実装カードがある対面はblocked、全10対面が成功するまでは終了コード2です。現時点はイルカマン・ルカリオ・ドラパルト間の3対面、先後各1戦の限定スモーク成功。

S3受入の限定通し動作テストは10/10対面成功（20戦）。S3レビュー承認済み。詳細は [公式確認・実装台帳](../../PokeTCGSim/docs/S3_EFFECTS.md)。

## Phase S4 — Windows手動対戦

プロジェクトルートの [PokeTCGSim-Start.cmd](../../PokeTCGSim-Start.cmd) をダブルクリックすれば、導入済みPython・Qtで起動します。環境を作り直す場合：

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -e "./PokeTCGSim[gui]"
    .\.venv\Scripts\python.exe -m poketcgsim.cli play

1. P1/P2のデッキ、先攻、seedを選び、対戦開始。
2. 手番引き継ぎ画面で、そのプレイヤー自身が「手番を引き継ぐ」を押す。
3. 右側の合法手を選択して実行（ダブルクリックでも実行）。手札・場/特性・ワザ/にげる・その他の分類や検索欄で絞り込み可能。「番を終わる」は独立したボタンでも実行できる。
4. カードをクリックすると関連する合法手、HP、にげるコスト、ワザ、付属、進化元、特性、公式カード詳細へのリンクを確認できる。既存ローカル公式参照キャッシュがあればカード効果文も表示する。山札検索の候補選択時もカード詳細を表示する。「カード選択を解除」で全候補に戻る。
5. 手番が移ると盤面・手札・候補を消去し、引き継ぎ画面を表示する。

### 複数選択

こんじきのほのおは使用ポケモンと対象を行動一覧から選び、炎エネルギーを1～2枚チェックして「まとめて確定」を押します。ハイパーボールの手札2枚、複数エネルギーを必要とするにげる操作も同じ画面で選択できます。なかよしポフィン、シアノ、暗号マニアの解読などの複数枚サーチ、ジプソ・メイのはげましのトラッシュ回収、ヨマワルの復帰、複数対象へのダメージ処理では「複数選択を開く」から同じ操作ができます。

候補のチェック欄または追加ボタンで選択し、右の選択済みリストで順番を確認します。選択の取消、全解除、キャンセルが可能です。カード名検索とカード詳細・画像を利用できます。必要枚数・対象・順序はルールエンジンで再検証し、確定するまで対戦状態は変更しません。

暗号マニアの解読は、選択済みリストの「山札の一番上（最初）」「上から2枚目（次）」の順に置きます。「山札の順番を入れ替える」で確定前に2枚の順序を交換できます。

各ポケモンの下に付属エネルギーの総枚数とカードの小画像を表示します。5枚以上の場合は追加枚数を表示し、総枚数または追加枚数のボタンで全カードの画像を確認できます。

カースドボムで相手側のサイド取得などが必要な場合は一時的な引き継ぎを表示する。処理後は元の番を継続する（勝敗が確定した場合を除く）。

### 画像

個人利用のローカル対戦では、現行5デッキの公式カード検索ID（81種類）に対応する公式画像を表示する。通常起動時は表示対象のカード画像を公式サイトから直接読み込み、アプリの終了までメモリに保持する。公式画像ファイルの同梱・恒久保存・公開は行わない。通信不可の場合はカード名・タイプ・HP等で代替する。公式サイトの[利用条件](https://www.pokemon-card.com/policy.html)を参照。

利用可能なユーザー提供・許諾済み画像を PokeTCGSim/assets/card-images に置く（または画面の「画像フォルダ」で指定）と優先して表示する。ファイル名は公式カード検索ID、例 50396.png / 50396.jpg。伝説の溶岩洞は 50411-left.png / 50411-right.png。png/jpg/jpeg/webp対応。カード詳細から画像を拡大可能。画像ディレクトリはGit対象外。

手動対戦は同一PC上の二人交替操作。S4はユーザーレビュー承認済み。

## Phase S5 — リプレイ・巻き戻し・分岐

対戦画面の下部に履歴操作を追加しました。通常の手動対戦で確定した行動は、選択待ちを含めて1ステップずつ記録されます。

1. 「戻る」「進む」、前/次Turn、スライダー、右の公開行動ログを使って任意の記録済みステップへ移動します。
2. 「再生」「停止」で既存の対戦履歴を自動再生できます。速度は0.25～16倍。リプレイ中はSpaceと左右キーも利用できます。
3. リプレイ中は両者の非公開情報を隠します。「ここから対戦」を押し、手番を引き継ぐとその判断境界から合法手を選択できます。過去の位置で異なる行動を確定すると自動で子分岐を作成します。
4. 「分岐を作成」で現在位置から明示的に分岐を作ることもできます。分岐選択欄で本線と各分岐を切り替えます。削除は確認付きで、子分岐を持つ分岐は子から順に削除します。
5. 「リプレイ保存」「リプレイ読込」で全分岐・位置・状態をローカルの `.ptcgreplay.json` へ保存し、再起動後も復元できます。保存・検証はバックグラウンドで実行し、キャンセルできます。

保存ファイルには両者の山札順、手札、サイド、乱数などの非公開情報が含まれます。個人利用のローカル保存用であり、共有時には注意してください。版不一致時は再実行を拒否し、読み取れる公開イベントを表示します。

CLIから全分岐を再検証するには、導入済みのPython環境で以下を実行してください。

    python -m poketcgsim.cli replay-check path/to/match.ptcgreplay.json

実行済みリプレイのステップ再生はS5。S5はユーザーレビュー承認済み。

## Phase S6 — デッキ専用AI・観戦・練習

対戦画面上部で「AI対AI（観戦）」、デッキ専用AI、現行デッキ2つ、先攻、seedを選んで「対戦開始」を押すと自動対戦を開始します。下部の再生/停止・1手進む・次Turn・0.25～16倍で進行を操作できます。過去のステップに移動し、リプレイを再開・保存できます。

AI戦術は「デッキ専用AI」のほか、共通AI・ランダム（検証用）を選択可能です。「人間 P1 vs AI」「AI vs 人間 P2」では、AIの番を自動進行し、人間の合法手選択を待ちます。

観戦は公開情報のみが初期表示です。「全情報表示（学習用）」を明示的に選ぶと両者の手札・山札順・サイドを閲覧できます。この操作をした試合には全情報閲覧済みの記録が残ります。練習モードでは相手の非公開情報やAIの詳細評価は閲覧できません。

全情報表示中の「AI判断ログ（候補・評価内訳）」には採用手、全候補、優先度スコア、加減点の内訳を表示します。スコアは戦術上の優先度です。カードの公式効果・勝敗判定には既存ルールエンジンを使います。

CLIでAI対戦の再現・検証を行う例：

    python -m poketcgsim.cli ai-match --deck-a rayquaza --deck-b dragapult --first 0 --seed 42 --replay match.ptcgreplay.json
    python -m poketcgsim.cli ai-validation --seed 42
    python -m poketcgsim.cli replay-check match.ptcgreplay.json

ゲーム用seedとAI用seedは分離して記録します（既定値はゲームseed+1000003）。ステップ上限・異常終了は未完了として扱います。リプレイにはAI版、戦術、採用手、候補評価を保存し、再読込時に再評価とエンジンの状態遷移を検証します。S5形式の手動リプレイは互換版として読込可能です。

AIへの途中介入・AI復帰、詳細な分岐比較、探索AI・大量試行と勝率推定は後続Phaseです。

S6レビュー修正では公開行動ログにワザ名・使用ポケモン・ダメージ対象を表示します。過去ステップでも確認できます。伝説の溶岩洞は左右別画像、付属どうぐは金色枠のサムネイルで表示し、エネルギー移動は移動元・移動先・エネルギー名を表示します。

## v4.0 初回Baseline

承認済みAIを agents/baselines/s6_heuristic_1 に保存しました。詳細な調査・各Phase計画は [docs/AI_V4_IMPLEMENTATION_PLAN.md](../../PokeTCGSim/docs/AI_V4_IMPLEMENTATION_PLAN.md) を参照してください。

プロジェクトルートでPython環境にPokeTCGSim/srcを含め、以下を実行するとBaselineの60戦と対象24戦を再測定できます。

    python PokeTCGSim/benchmarks/s6_baseline.py --output PokeTCGSim/test-results/baseline-recheck.json

初回測定の正本は [benchmarks/s6-baseline-results.json](../../PokeTCGSim/benchmarks/s6-baseline-results.json) です。学習や正式Champion変更は後続Phaseで実施します。

## v4 S6-A/B

デッキ専用AIは候補版 s6-heuristic-2。GUIまたは CLI の --policy baseline で旧AIに切替可能です。現在・次の自分の番のワザ制限はポケモンの下に表示されます。

    python PokeTCGSim/benchmarks/s6_compare.py --evaluation --output PokeTCGSim/test-results/s6-compare-recheck.json

比較結果は benchmarks/s6-comparison-evaluation.json。詳細は docs/AI_V4_IMPLEMENTATION_PLAN.md。

## Phase S7 — AI対戦分析

AI観戦で全情報表示を有効にすると『AI対戦分析・問題候補』を開けます。候補から判断ステップへ移動し代替手を比較・保存、直前から学習用の人間介入、AIへの復帰が可能です。分岐比較は記録済みのサイド・攻撃Turn・勝敗を比較します。既定の問題局面保存先は PokeTCGSim/data/problem_scenarios です。

    python -m poketcgsim.cli ai-analyze path/to/match.ptcgreplay.json
    python -m poketcgsim.cli ai-analyze path/to/match.ptcgreplay.json --position 45 --alternative 8 --samples 8 --scenario problem.ptcgscenario.json
    python -m poketcgsim.cli scenario-check problem.ptcgscenario.json --recompare

位置と代替indexは検出結果又は判断ログを参照してください。比較は仮説・推定値で、完走・引分・未完了と不確実性を表示します。分析結果は [benchmarks/s7-analysis-results.json](../../PokeTCGSim/benchmarks/s7-analysis-results.json)。

## Phase S8 — 高速並列自動対戦

対戦画面上部の『高速自動対戦』を開き、対戦数・CPUプロセス数・AI版・デッキを選択して新規開始します。バッチ画面を開いたまま通常の対戦を操作できます。保存済み条件では一時停止・停止後に再開できます。SQLiteチェックポイントは PokeTCGSim/data/batch_runs に保存。

CLIの例（プロジェクトルート、既存Python環境）

    python -m poketcgsim.cli headless-match --deck-a rayquaza --deck-b dragapult --seed 42
    python -m poketcgsim.cli batch-run PokeTCGSim/data/batch_runs/example.ptcgbatch.sqlite3 --all-matchups --count 10000 --workers 8 --seed 42
    python -m poketcgsim.cli batch-run PokeTCGSim/data/batch_runs/example.ptcgbatch.sqlite3 --resume --workers 4
    python -m poketcgsim.cli batch-status PokeTCGSim/data/batch_runs/example.ptcgbatch.sqlite3
    python -m poketcgsim.cli batch-export PokeTCGSim/data/batch_runs/example.ptcgbatch.sqlite3 PokeTCGSim/data/batch_runs/example.json

途中処理の上限は --run-limit、公開行動ログは --log-actions、1戦の時間/行動上限は --timeout / --step-limit です。計測結果は [benchmarks/s8-performance-results.json](../../PokeTCGSim/benchmarks/s8-performance-results.json)。

## S9 評価最適化

候補版をGUIのAI版選択およびCLIの版指定で使用できます。正式AIは s6-heuristic-2 のままです。ルートから既存Python環境で実行します。

    python -m poketcgsim.cli ai-optimize PokeTCGSim/data/training_runs/s9-initial --resume --workers 8
    python -m poketcgsim.cli ai-compose PokeTCGSim/data/training_runs/s9-initial PokeTCGSim/data/training_runs/s9-per-deck --workers 8

実測集計は benchmarks/s9-optimization-results.json と benchmarks/s9-per-deck-results.json。ローカル学習DBはGit対象外です。全体の進捗・次フェーズは [HANDOVER.md](../../HANDOVER.md) を参照してください。

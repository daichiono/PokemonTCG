# PokeTCGSim — Phase S1

Python 3.12以上のローカルCLI。Sharedの確定済み60枚レシピを使い、初手7枚とサイド6枚の確率を解析値とMonte Carloで計算します。正式仕様v3.0の第14・15節に準拠します。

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

[設計文書](docs/DESIGN.md) / [Shared契約](../docs/SHARED_CONTRACT.md)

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

S3の保存状態は s3-state-1、ルール定義版2。旧S2の保存状態は互換性がないため読み込み時に拒否します。公式参照の詳細と残課題は [S3公式確認・実装台帳](docs/S3_EFFECTS.md)。

現行5デッキの全対面開始条件確認：

    .\.venv\Scripts\python.exe -m poketcgsim.cli matchup-readiness

未確認情報・未対応効果を列挙します。未達の場合は終了コード2。実対戦の成功判定には実カードの確定と全効果の実装が必要です。

現在のS3対戦検証対象は、公式コードを確認した5デッキ・10対面です。

現行の対面スモークテスト（先後各1回）：

    .\.venv\Scripts\python.exe -m poketcgsim.cli matchup-smoke

固定seedの合法手選択で状態保存・復元を検証し、開始できる対面のみ実行します。未実装カードがある対面はblocked、全10対面が成功するまでは終了コード2です。現時点はイルカマン・ルカリオ・ドラパルト間の3対面、先後各1戦の限定スモーク成功。

S3受入の限定通し動作テストは10/10対面成功（20戦）。S3レビュー待ち。詳細は [公式確認・実装台帳](docs/S3_EFFECTS.md)。

## Phase S4 — Windows手動対戦

プロジェクトルートの [PokeTCGSim-Start.cmd](../PokeTCGSim-Start.cmd) をダブルクリックすれば、導入済みPython・Qtで起動します。環境を作り直す場合：

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -e "./PokeTCGSim[gui]"
    .\.venv\Scripts\python.exe -m poketcgsim.cli play

1. P1/P2のデッキ、先攻、seedを選び、対戦開始。
2. 手番引き継ぎ画面で、そのプレイヤー自身が「手番を引き継ぐ」を押す。
3. 右側の合法手を選択して実行（ダブルクリックでも実行）。検索欄で絞り込み可能。
4. カードをクリックするとHP、ワザ、付属、進化元、特性名、公式カード詳細へのリンクを確認できる。
5. 手番が移ると盤面・手札・候補を消去し、引き継ぎ画面を表示する。

### 画像

利用可能なユーザー提供・許諾済み画像を PokeTCGSim/assets/card-images に置く（または画面の「画像フォルダ」で指定）。ファイル名は公式カード検索ID、例 50396.png / 50396.jpg。伝説の溶岩洞は 50411-left.png / 50411-right.png。png/jpg/jpeg/webp対応。登録画像は拡大可能。未登録時はカード名・タイプ・HP等で代替。公式画像の取得と同梱は、公式サイトの[利用条件](https://www.pokemon-card.com/policy.html)を踏まえ実施しない。画像ディレクトリはGit対象外。

手動対戦は同一PC上の二人交替操作。AI・リプレイ操作・巻き戻しは後続Phase。S4はユーザーレビュー待ち。

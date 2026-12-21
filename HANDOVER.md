# Pokémon TCG Lab — 新規セッション引継ぎ（S10承認済み）

## 再開手順

1. C:\GAMEDEV\PokemonTCG を開き、AGENTS.md、PokemonTCG_Codex_Design_v3.md、PokemonTCG_AI_Design_v4.md、PokeTCGSim/docs/AI_V4_IMPLEMENTATION_PLAN.md を読む。
2. git status、git log -5、git tag を確認する。S9は2026-12-21にレビュー承認済み。S10は2026-12-21にレビュー承認済み。最新承認版は codex/s10-search / s10-complete。S11は未着手で、次セッションの開始指示に従う。
3. 正式AIは s6-heuristic-2。S9候補を正式設定に採用しない。Cloudflareへの変更は今回実施しない。

## 進捗

| フェーズ | 状態・成果 |
|---|---|
| 0、D1〜D4 | 承認済み。Shared契約、Dashboard実データ・記録・集計・デッキ版管理、認証・PWA。正式URL https://poketcg-lab.ameotoko.workers.dev （Access許可1名、リモートD1） |
| S1 | 承認済み。初手・サイド確率、解析値/Monte Carlo |
| S2 | 承認済み。共通ルール・合法手・決定論的状態/RNG |
| S3 | 承認済み。公式効果・裁定、現行5デッキ10対面、未実装効果拒否 |
| S4 | 承認済み。PySide6手動対戦、公式画像URL、検索/複数選択、順序、エネルギー・どうぐ表示、観測制御 |
| S5 | 承認済み。ステップ、保存、復元、巻き戻し、分岐 |
| S6およびv4 S6-A/B/C | 承認済み。共通・デッキ別戦術、版固定、Baseline比較、観戦・練習・判断内訳、ワザ制限表示 |
| S7 | 承認済み。問題検出・未知情報サンプル・反実仮想・問題局面保存・介入/AI復帰 |
| S8 | 承認済み。Headless・並列バッチ・チェックポイント・性能測定・GUI |
| S9 | 承認済み。評価関数の重み設定、版管理、探索、独立評価、採用条件 |
| S10 | Beam Search・ISMCTS・Hybrid、Level 1〜5、GUI/CLI予算設定・判断記録・リプレイ再検証を実装。検証完了・レビュー承認済み |
| S11 | 未着手。今回の指示はpush・引継ぎまで。次セッションで開始指示後に実装 |
| S12以降 | S11レビュー承認まで未着手 |

実戦記録40戦はShared/Dashboardで管理する。旧水（スターミー）の過去戦績と新水（イルカマン）の現行レシピを分離。現行デッキコードはイルカマン ac8cGa-oKBhmV-x8Dx88、ヤドキング gnn96L-3NwPg9-gn9LHQ、ルカリオ pyyyR3-6XqIL3-Ep2pyM、レックウザ 8ca8YY-nLuXen-cKxG8x、ドラパルト ppMMMp-vOIMNk-yyMy3R。版・カード効果の正本はShared。

## 実装と設計判断

- Sharedはデータ契約・seed・fixtureの正本。Dashboard D1は稼働データの正本。ルール・裁定・レシピ・不明データを推測しない。
- Simulatorの rules/engine.py と effects/ をGUI/Headless/探索で共有する。観測を通して合法手を選び、相手の非公開手札・山札順・未来の乱数は渡さない。仮想局面は公開情報と既知情報からサンプリングする。画像は公式URLのみ保持する。
- agents/baselines/s6_heuristic_1/ は固定。agents/{policy,common_strategy,deck_strategy,profiles,strategies,observation,evaluation,versions,optimize,sampling,counterfactual,analysis} がAI。共通戦術・カード役割・デッキ固有戦術・重み・探索を分離する。
- 現行5デッキから最大10〜15デッキへ拡張。未知効果は報告・学習停止。専用戦術追加可、既存学習結果の再利用を優先する。任意デッキ完全自動化は必須でない。
- S8 simulation/{headless,batch,metrics} は一意の対戦IDとseed、先後、ルール/AI/レシピ指紋、SQLite再開を使用する。S9評価器は設定・ソース指紋で候補版を識別し、GUI・CLI・リプレイで版を維持する。
- 実戦と学習の集計を混ぜない。学習/検証/最終評価seedを独立させ、引分・未完了は区別。正式採用はレビューと独立評価の結果による。

## 検証・ベンチマーク

- S6-A/B 独立480戦、285勝195敗。S7 40戦完走、318局面・411候補、6局面×8ペア、96仮想戦完走。
- S8 200戦の1/2/4/8/16プロセス結果一致。16プロセス4.13倍。1,000戦13.975秒、10,000戦125.986秒（79.37戦/秒）、引分71、異常0。100,000戦設定の部分実行・再開を検証、全件計測は未実施。
- S9 初回6候補6,240戦、追加のデッキ別構成3,120戦。計9,360戦。最終評価は各候補と現行各960戦。

| 最終評価 | 現行対照 | 候補 | 差 | 対現行 | 対Baseline |
|---|---:|---:|---:|---:|---:|
| s9-ec5af415efab1f5a | 524/960 | 527/960 | +0.31pt | 237/480 | 290/480 |
| s9-1ee49c637963e822 | 536/960 | 521/960 | -1.56pt | 229/480 | 292/480 |

95%ペアseed bootstrap区間は順に -3.23〜+4.06、-4.27〜+0.42pt。候補とも採用せず。最終seedは34000〜34007、35000〜35007。初回学習14000〜14002、検証24000〜24004、追加検証25000〜25004。将来の最終評価には未使用seedを割り当てる。

Simulator単体109/109、Dashboard単体16/16、型検査・Lint・ビルド成功。S8既存DBの再開成功。結果JSONは PokeTCGSim/benchmarks/ に保存。過去S8ではPC/スマホE2E4/4成功。今回S9のE2E再実行結果は別途CHANGELOGを確認。

## ローカル実行・データ

- 起動は PokeTCGSim-Start.cmd。既存Python環境で PYTHONPATH に PokeTCGSim/src と .python-deps を設定。単体は python -m unittest discover -s PokeTCGSim/tests。
- python -m poketcgsim.cli ai-optimize PokeTCGSim/data/training_runs/s9-initial --resume --workers 8
- python -m poketcgsim.cli ai-compose PokeTCGSim/data/training_runs/s9-initial PokeTCGSim/data/training_runs/s9-per-deck --workers 8
- データディレクトリ PokeTCGSim/data/{ai_versions,training_runs,batch_runs,problem_scenarios} はローカル限定。既存セッションで作った候補設定・DB・リプレイを維持する。Gitから新規cloneした場合これらの生データは存在しない。集計・候補パラメータは追跡済みbenchmark JSONを参照。
- 画像・依存実体・SQLite・秘密情報・リプレイ・大量ログ・テスト生成物はGit除外。実戦データと学習データは分離。

## 未解決事項と次フェーズ

- S9の探索規模は限定的で、正式AIを上回る改善は未確認。手札価値・後続・エネルギー配分など局面別評価とデッキ別退行を調べる。実戦の最適戦術と断定しない。
- S10の操作・アルゴリズム・既知情報・時間制限・再現性・比較条件は `PokeTCGSim/docs/S10_SEARCH.md`。既定幅4・深さ4・3サンプル・24試行・256遷移・展開24Step。未知結果の観測分岐ではBeamを止めて再計画、ISMCTSは各主体の観測でUCTを共有。Hybridは局面に応じて方式を切り替える。暗号マニアの解読の選択途中も既知トップ情報を継承する。
- S11以降は正式v4ロードマップに従う。新規デッキ登録・未対応効果検出・既存AI固定相手・学習版再利用・品質ベンチマークを段階的に整備する。
- 各フェーズの実装・テスト終了時にコミット、ユーザー承認後タグ・既存GitHubへpush、進捗文書を更新。強制push・履歴書換は禁止。S10承認とpushは2026-12-21にユーザーが明示指示済み。

## Git

ルート単一リポジトリ、既存 origin https://github.com/daichiono/PokemonTCG.git。S9境界は a27b4b3 / s9-complete。S10実装は d927ff1。S10承認・引継ぎ記録を含むHEADを、ブランチ codex/s10-search と注釈付きタグ s10-complete としてoriginへpushし、両refの一致を照合してからセッションを終了する。強制push・既存タグ移動・履歴変更は行わない。

mainはS9境界を保持する。S10の続きは codex/s10-search または s10-complete を基点にする。新規cloneの場合は `git fetch origin` → `git switch --track origin/codex/s10-search`。同じPCの次セッションでは現在の作業ブランチ・ローカルデータを維持し、まず `git status -sb` を確認する。

照合コマンド：`git rev-parse HEAD`、`git rev-parse 's10-complete^{}'`、`git ls-remote origin refs/heads/codex/s10-search refs/tags/s10-complete 'refs/tags/s10-complete^{}'`。タグの直接参照は注釈オブジェクトであり、`^{}` の解決先がHEADおよびリモートブランチと一致する。

## S10の再実行

- 単体：`python -m unittest discover -s PokeTCGSim/tests`。既存環境は `.wrangler/sim-python.local` にPython実体、`PYTHONPATH=PokeTCGSim/src;.python-deps`。
- 設定発行：`python -m poketcgsim.cli ai-search-config --mode beam --width 4 --depth 4 --steps 256`。GUIでは「探索AIの予算設定」。発行された s10-… 版はCLI・GUI・バッチ・リプレイで共通。
- 比較：`python PokeTCGSim/benchmarks/s10_search.py` と `python PokeTCGSim/benchmarks/s10_search.py --validation`。8プロセス・1件単位、既存SQLiteの未処理分のみ再開。保存済みS9候補 s9-ec5af415efab1f5a が必要。
- seed46100は全15組×先後×両配置×固定相手3種×Level 1〜5＝900戦、seed46101は全10対面×先後×両配置×探索3方式＝120戦。探索設定は比較を見て調整しない。開発用46000/46109とS9の最終seedは独立比較に流用しない。
- 生DBは `data/batch_runs/s10-evaluation*`、設定は `data/ai_versions/`。集計は `benchmarks/s10-search-results.json` と `s10-search-validation.json`。初期開発版のDBもローカルに残るが、最終集計は現在のソース指紋の版だけを対象にする。
- 時計なしはseedと回数予算で再現。時計ありの新規対戦は処理速度に依存するが、保存リプレイは記録された実際の探索予算で検証する。版や指紋が違う場合は再実行しない。
- 必須Web検証はnodeでローカルCLIを直接起動できる。制限環境ではEdgeが起動しないため通常実行を使用。Wranglerのログ・registryは `.wrangler/` 配下へ指定。通常のE2Eは8788固定Originを使用し、375px・1440pxで4/4通過。別ポートでD2を実行すると固定Originにより403となるので使用しない。


### S10 検証完了・レビュー承認済み

比較1,020戦（seed46100/46101）、完了1,018・引分9・BaselineのStep上限2・異常/時間上限0。探索3方式の660戦はすべて完了。固定3相手各180戦では現行99勝、Beam84勝、ISMCTS74勝、Hybrid96勝。別seedの現行戦各40戦はBeam13勝27敗、ISMCTS10勝30敗、Hybrid21勝18敗1分。明確な改善は未確認、正式AI s6-heuristic-2 を維持。詳細な対面・先後・コスト・不確実性は `PokeTCGSim/docs/S10_SEARCH.md` とbenchmarksの集計JSONを参照。

Simulator単体123/123、Dashboard単体16/16、型検査・Lint・ビルド、375px/1440pxのE2E4/4成功。Simulatorの1280×720・1440×900、探索設定画面、Qtワーカーでの計算・停止/巻き戻し時の結果破棄を確認。S10はレビュー承認済み。S11は次セッションの開始指示に従う。

Gitの改行自動変換による版の変化を防ぐため、43個のAI・ルール関連ファイルの改行属性を固定。既存の混在改行7ファイルは実体どおりに追跡し、チェックアウト後の全43ファイルのバイト一致、計測済みルール/AI指紋、保存済みS9候補の一致を確認した。

## 次セッションの開始用プロンプト

C:\GAMEDEV\PokemonTCG の HANDOVER.md、AGENTS.md、正式設計書v3/v4、AI_V4_IMPLEMENTATION_PLAN.mdを確認してください。S10はレビュー承認済みです。codex/s10-search / s10-completeを基点に、Phase S11の実装を開始してください。正式AI s6-heuristic-2 と固定Baselineを維持し、学習・検証・最終評価seedを分離してください。

S11では既存S7分析・S8バッチ・S9最適化・S10探索を統合し、明示的な更新アルゴリズム、固定相手のAI League、学習の資源/予算・停止/再開・チェックポイント・候補採否を実装する。正式仕様v4 S11-A/B/Cを優先し、S12の正式Champion採用・S13の構築最適化は先行実装しない。既使用seed34000〜34007、35000〜35007、46100、46101などを新しい最終評価に流用しない。

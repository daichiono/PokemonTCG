# Pokémon TCG Lab — 新規セッション引継ぎ（S9完了時点）

## 再開手順

1. C:\GAMEDEV\PokemonTCG を開き、AGENTS.md、PokemonTCG_Codex_Design_v3.md、PokemonTCG_AI_Design_v4.md、PokeTCGSim/docs/AI_V4_IMPLEMENTATION_PLAN.md を読む。
2. git status、git log -5、git tag を確認する。S9は実装・検証完了、レビュー待ち。S10はユーザー承認後に開始する。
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
| S9 | 実装・検証済み、レビュー待ち。評価関数の重み設定、版管理、探索、独立評価、採用条件 |
| S10以降 | 未着手 |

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
- S10ではBeam Searchによる同一番内の行動列探索、幅/深さ/時間/step予算、S7の未知情報サンプルを利用するISMCTS、Hybridを実装する。合法手と共通遷移、セットアップ/選択待ち/番終了、情報集合、決定論・プライバシー・元状態不変をテスト。探索のCPU・時間コストと固定AI/候補との独立比較を測定し、強さを検証する。
- S11以降は正式v4ロードマップに従う。新規デッキ登録・未対応効果検出・既存AI固定相手・学習版再利用・品質ベンチマークを段階的に整備する。
- 各フェーズの実装・テスト終了時にコミット、ユーザー承認後タグ・既存GitHubへpush、進捗文書を更新。強制push・履歴書換は禁止。S9のみ明示指示により完了タグを作成・pushする。

## Git

ルート単一リポジトリ、main、既存 origin https://github.com/daichiono/PokemonTCG.git。整理開始時のHEADは 7e1a19c（first commit）。S9完了までの変更を今回コミットし、完了タグ s9-complete を作成する。コミットIDとpush先の実際の状態は git log -1、git show-ref --tags、git ls-remote origin refs/heads/main refs/tags/s9-complete で照合できる。S9完了タグは実装完了の境界を示し、レビュー承認は別途必要。

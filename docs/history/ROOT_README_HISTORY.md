<!-- Historical record; current instructions are in root AGENTS.md / HANDOVER.md. Relative links rebased. -->

[S14-M2-Bの準備](../../PokeTCGSim/docs/S14_M2_B_PREPARATION.md)として、10戦/月・6000要求、原本6GiB/backup8GiBの予約制限を実装しました。全体438/438・Node31/31が成功。申告のCloudflare Free/0円込みで通常月203〜334円の試算ですが、Free用binding資格と実費は未確認です。資源作成・課金・OS変更・実配備は行っていません。以下は履歴です。

[S14-M2-A2の配備前検証](../../PokeTCGSim/docs/S14_M2_A2_VALIDATION.md)を実施しました。保存・復旧の追加検証とLinux向けコンテナ/固定依存を準備し、全体425/425が成功しています。Linux実行・実クラウド・料金上限の強制は未確認です。[M2-B配備計画](../../PokeTCGSim/docs/S14_M2_B_DEPLOYMENT_PLAN.md)は未実行、別承認待ちです。旧費用モデルは現APIの累積保存量を反映する計算へ更新しました。以下は履歴です。

[S14-M2-Aの最小API](../../PokeTCGSim/docs/S14_M2_A_MINIMAL_API.md)を追加しました。署名JWT認証、合法な1手、専用領域への永続保存、停止・再起動後の再取得をローカルHTTPで検証しています。スマホGUI・実クラウド接続は未完で、資源作成・課金・OS変更は別承認待ちです。正式AI・既存認証・レシピ・データ分離を維持し、学習は実行していません。以下は履歴です。

[Cloud Run東京の追加調査](../../PokeTCGSim/docs/S14_CLOUD_RUN_TOKYO.md)を作成しました。東京実単価による総費用、既存Access＋Googleサービス認証、教師原本の互換性を整理し、本命候補をCloud Runへ更新しました。今回も調査のみで、API実装・契約・クラウド資源作成は行っていません。以下は過去の記録です。

S14-M1合格後の[低コスト追加調査S14-M1B](../../PokeTCGSim/docs/S14_M1B_LOW_COST_FEASIBILITY.md)をまとめました。単一2GB VPSを第一候補とし、無料案・サーバーレス・保存容量・通常更新費を比較しています。M2以降/API/クラウド契約は未着手、調査設計のみです。以下は過去の記録です。

教師データ収集支援GUIを追加しました。「収集状況・不足条件」で保存件数・不足デッキ・学習準備を確認でき、対戦終了時に保存案内を表示します。[操作手順](../../PokeTCGSim/docs/S14_COLLECTION_SUPPORT.md)。学習は実行していません。スマホ対戦は[S14-M1調査・設計](../../PokeTCGSim/docs/S14_M1_CLOUD_MOBILE_FEASIBILITY.md)までで、API/VPSは未実装です。以下は過去の記録です。

S14-Cは教師データ不足のため基盤まで実装しました。確認範囲の人間教師原本は0件で、学習・補正推論は実行していません。S14-Aで本人の未支援プレイを蓄積し、監査・用途同意・対戦単位分割を経る流れです。[状態・収集手順](../../PokeTCGSim/docs/S14_C_IMITATION.md)。正式AI/式/重み/レシピ/認証は維持しています。

S14-Bの「AI Coaching（行動後）」を実装しました。本人の完了した操作を、選択時点の許可観測だけで振り返れます。既存AIの理由・代替候補・不確実性を表示し、手は変更しません。[手順・分離・検証](../../PokeTCGSim/docs/S14_B_COACHING.md)。正式AI/評価式/重み/レシピ/認証は維持し、S14-C以降は未実装です。

S14-Aのローカル人間判断収集を実装しました。手動対戦/練習の「人間の判断記録」から、本人同意後に開始できます。AI・レシピ・既存成績・認証は維持し、公開Dashboardへ自動送信しません。[操作・検証・限界](../../PokeTCGSim/docs/S14_A_HUMAN_RECORDS.md)。S14-B以降は未実装です。

S13-Cはユーザー承認後、バックアップ・復元照合と0014 migrationを経て[公開反映済み](https://poketcg-lab.ameotoko.workers.dev/simulation)です。実カード54戦/8版・既存認証を保持し、Simulation専用領域を分離。[公開検証](../../PokeTCGSim/docs/S13_C_DEPLOYMENT.md)。以下の未公開・レビュー待ちは公開前の記録です。

# Pokémon TCG Lab：S13-C DashboardのSimulation統合

S13-B承認後、DashboardにSimulation専用ページを追加しました。ローカル結果を明示JSON出力し、プレビュー後に取り込み、AI/相手/先後/配置/seed別の差・区間・欠測・戦術指標を確認できます。実カード成績・履歴・所持と保存/集計を分離します。[操作・契約・検証](../../PokeTCGSim/docs/S13_C_DASHBOARD.md)。

正式AI・式・重み・レシピ/revision5は不変。Simulator332/332、Dashboard25/25、型/Lint/build、E2E8/8（375/1440）成功。既存180DB/AI94ファイルを維持し、Cの条件付き推薦を継続。追加の強さ比較は行っていません。ローカル受入済みで、リモートDB migration・公開反映は未実施、S13-Cレビュー待ちです。

## 以下は過去の記録（最新は上記）

# Pokémon TCG Lab：S13-B 保存結果の比較分析

承認済みS13-Aに続き、版間の勝率/得点率差・対応seedの95%区間・未完了の保守幅・戦術指標を実装しました。「保存結果を分析」でAI/相手/先後/配置/seedを切り替え、追加対戦なしで確認できます。[操作・定義・互換性](../../PokeTCGSim/docs/S13_B_ANALYSIS.md)。

正式AI・式・重み・レシピ・revision5は不変、Cの条件付き推薦を維持。全体328/328（202.810秒）、Dashboard18/18、型/Lint/build/E2E4/4成功。旧172BatchとS13-Aの6DBは整合/byte不変。旧Aの未収集指標は復元せず、再開には保持コードを使います。S13-C Dashboardはレビュー後の指示を待ちます。

## 以下は過去の記録（最新は上記）

# Pokémon TCG Lab：S13-A デッキ版比較Simulation

承認済みS12を引き継ぎ、ローカルSimulatorの「デッキ版比較」へ保存版選択・複数AI/固定相手・条件凍結・停止再開・Simulation専用JSON出力を追加しました。水1.0/1.1、ルカリオ2.1/2.2を含む登録8版を読み取り、実行可能性を別表示します。[操作・検証・限界](../../PokeTCGSim/docs/S13_A_VERSION_COMPARISON.md)。

正式AI・評価式・重み・レシピ・revision5は不変、Cの条件付き推薦を維持します。全体312/312、最終専用19/19、Dashboard18/18、型/Lint/build/E2E4/4成功。既存172DBの整合性・hashを維持。S13-Bの詳細分析とS13-CのDashboard統合は次の指示を待ちます。

## 以下は過去の記録（最新は上記）

# Pokémon TCG Lab：S12実在版比較まで完了

マキシマムベルトとギリーを公式確認してrevision5へ実装し、C/F・未使用24seedの実在版比較6,912戦を全件完走しました。ルカリオ2.2の得点率差はC +5.99pt [0.26,12.14]、F +6.15pt [0.10,12.71]。水1.1はC +4.43pt [-2.34,10.94]、F +4.79pt [-2.08,11.46]で方向未確定です（いずれも未調整95%seed区間）。[版比較報告](../../PokeTCGSim/docs/S12_VERSION_COMPARISON.md)・[公式根拠とカード検証](../../PokeTCGSim/docs/S12_VERSION_CARD_SUPPORT.md)。

C/Fの構築感度差は両方の区間が0を含み、承認済みCの条件付き推薦を維持します。正式AI・評価式・重み・レシピを変更せず、構築の自動採否はしません。回帰291/291＋追加集計2/2、Dashboard18/18、型/Lint/build/E2E4/4成功。S12累積82.59/120分、旧164DB byte不変。S13以降は要件のみで、レビュー待ちです。

## 以下は過去の記録（最新は上記）

# Pokémon TCG Lab

S12後半の独立11,520戦を全件完走し、Simulation/ValidationともCを対応済みレシピに限定して推薦しました。Fの得点率差は+0.21pt（95%区間+0.10〜+0.33）、平均判断時間はCの約5.9倍。正式AIは変更せず、ユーザーレビューを待ちます。[最終報告](../../PokeTCGSim/docs/S12_CHAMPION.md)・[限界](../../PokeTCGSim/docs/S12_AI_LIMITATIONS.md)。

実在新版ルカリオ2.2のマキシマムベルト、水1.1のギリーは未対応のため、構築変更比較は保留です。S12全体を無条件の完了とはしていません。progress置換の限定再試行をbenchmark側だけへ追加し、Simulator282/282、Dashboard18/18、型/Lint/build/E2E4/4を確認。累積59.41/120分、旧100DBはbyte不変です。

現行ロードマップはS13版比較Simulation・Dashboard → S14-A教師記録 → B Coaching → C模倣補正 → D独立評価 → E実カード比較 → S15運用統合。[S13要件](../../PokeTCGSim/docs/S13_SIMULATION_REQUIREMENTS.md)・[S14要件](../../PokeTCGSim/docs/S14_DATA_COACHING_REQUIREMENTS.md)への反映のみで、実装には進んでいません。

## 以下は過去の記録（最新は上記）

# Pokémon TCG Lab

最新方針：**人間が構築したデッキをAIの大量対戦で評価し、構築変更による勝率・相性・安定性の変化を分析する**。デッキ生成・採用枚数の自動最適化は対象外です。S11-J4基盤は承認済み、正式昇格なし・研究出発点Fを維持し追加研究を停止します。

S12の品質・戦術監査と候補スクリーニングを完了しました。96ケースを検証し、凍結4seedの3,840戦は完走3,837・Baselineの上限到達3件。高速CとFが有力候補ですが、独立評価・Champion選定は未実施です。[監査・結果・限界](../../PokeTCGSim/docs/S12_SCREENING.md)・[凍結計画](../../PokeTCGSim/docs/S12_CHAMPION_PLAN.md)。全体278テスト成功、正式AI・固定レシピ・ルールrevision4は維持しています。

現行ロードマップ：S12選定・品質検証 → S13-Aデッキ版比較 → S13-B差・信頼区間・戦術分析 → S13-C Dashboard統合 → S14実カード比較。今回はS13の[要件整理](../../PokeTCGSim/docs/S13_SIMULATION_REQUIREMENTS.md)まで。以下の旧ロードマップ・レビュー待ちは履歴です。

J3-Cは承認済み。Fを出発点にS10 Beam/ISMCTS/Hybridの提案と相手応答込みの比較ゲートを接続したJ4を実装・検証し、レビュー待ちです。独立80戦はF/Iとも24勝15敗1分、追加上書き0で改善未確認、平均判断時間6.71→10.21msでした。正式AI・重み・ルール・固定レシピを維持し、研究の出発点はFのままを提案します。[結果・限界・再現手順](../../PokeTCGSim/docs/S11_INTEGRATED.md)。以下は各時点の履歴です。

J3-Bは承認済み。D1の探索処理を改善したJ3-Cを実装・検証しレビュー待ちです。同条件160戦では勝敗を維持し、判断平均8.58→6.26ms（約27%減）、P95 37.73→22.91msを確認しました。正式AI・重み・ルール・固定レシピは維持。[結果・限界・再現手順](../../PokeTCGSim/docs/S11_EFFICIENT.md)。

J3-Bはユーザー承認済み。D1をベースに探索の起動と処理速度を見直すJ3-Cを実装・検証中です。正式AI・重み・ルール・固定レシピは維持。[事前範囲](../../PokeTCGSim/docs/S11_EFFICIENT_PLAN.md)。

J3-Aは承認済み。相手応答を共有エンジンで実行するJ3-Bを独立研究候補として実装・検証し、レビュー待ちです。独立160戦ではD1と同じ43勝37敗、改善未確認で判断時間が増加しました。正式AI・旧重み・ルール・Simulator固定レシピを維持。[実装・結果・限界](../../PokeTCGSim/docs/S11_MULTITURN.md)。

J3-Aはユーザー承認済み。次工程J3-Bとして相手応答を共有ルールエンジンで実行する複数ターン計画を実装・検証中です。[事前範囲・固定条件](../../PokeTCGSim/docs/S11_MULTITURN_PLAN.md)。正式AI・旧重み・ルール・Simulator固定レシピを維持します。以下は過去の進捗です。

J2は承認済み。J3-Aの条件付きサイド計画・観測後再計画・GUI/リプレイ分析をShadow機能として実装しレビュー待ちです。採用手・旧AI・重み・ルール・Simulator固定レシピは維持。J3全体の実行可能な複数ターン探索は未完了。[範囲・結果・限界](../../PokeTCGSim/docs/S11_STRATEGIC_PLANNER.md)。

J2は2026-12-23にユーザーレビュー承認済み。次工程J3を開始する。以下のJ2レビュー待ち・承認前禁止は当時の履歴として読む。J2の性能改善は未確認のまま保持する。

DashboardのルカリオZ Ver2.2（2026-12-23）を本番登録・デプロイ済み。60枚・追加5/削除5・ベルトのみACE SPEC。旧版/実戦成績を保持し、現在版0勝0敗と所持・不足表示、プレイガイドを更新。[登録・検証結果](../LUCARIO_V22.md)。Simulatorの固定レシピは維持。

S11-J1Bは承認済みです。D1を出発点にS11-J2の5デッキ固有計画を実装・検証し、レビュー待ちです。[J2報告](../../PokeTCGSim/docs/S11_DECK_TACTICAL_PLANNER.md)・[経路例](../../PokeTCGSim/docs/S11_DECK_TACTICAL_CASES.md)・[HANDOVER](../../HANDOVER.md)。正式AI・旧候補・ルール・固定レシピは維持。GA/I3とJ3以降は保留です。以下は過去の記録です。

S11-I1はユーザー承認済み。S11-I2は集団6・子6・3世代、共通9倍率のみのGAを完了しレビュー待ち。47,520戦、世代内生成18体＋初期補充1体、作業親更新0回。学習後親は開始親s11i-2a1e18957f71dfaf（real_followup25%、他100%）のままで、追加学習による改善は確認できない。独立24seedでは0%対照比+1.67pt、H100%比+0.37pt（後者の95%区間は0を含む）。正式AI・Baseline・H式/安全処理/旧ID・S9重み・ルール・固定レシピは不変。I3/S12・正式昇格・タグ・mainマージは未実施。

正式仕様：[v3](../../PokemonTCG_Codex_Design_v3.md)・[AI v4](../../PokemonTCG_AI_Design_v4.md)。[I2結果](../../PokeTCGSim/docs/S11_MULTIPLIER_GA.md)・[I1分析](../../PokeTCGSim/docs/S11_ABLATION.md)・[HANDOVER.md](../../HANDOVER.md)から結果と再開条件を確認できます。

S11-Eの集団進化・一様/ブロック交叉・GUI設定を実装しました。同予算A/B/C比較37,440戦では明確な方式間優位は未確認で、正式AIを維持しています。[S11_CROSSOVER.md](../../PokeTCGSim/docs/S11_CROSSOVER.md) に結果・親子関係・多様性・課題をまとめています。先行する突然変異のみの51,840戦は [S11_EXTENDED.md](../../PokeTCGSim/docs/S11_EXTENDED.md) を参照してください。

S11-Fは10世代103,680戦を完了。独立最終では正式AI比+2.71pt、開始親比+1.30pt（後者の95%区間は0を含む）でした。最終作業親は保存候補の突然変異個体で、交叉の独立した寄与は未確認です。中規模GA実験は [S11_EXTENDED_GA.md](../../PokeTCGSim/docs/S11_EXTENDED_GA.md) を参照してください。既存の方式Cと固定レシピを使用し、正式AIは維持します。

## 構成

```text
PokemonTCG/
  PokemonTCG_Codex_Design_v3.md  正式仕様（原本を維持）
  AGENTS.md / README.md
  docs/                        設計・変更履歴・検証結果・スクリーンショット
  Shared/
    schemas/                   JSON Schema 2020-12
    seed/                      確認済み6レシピ・実戦データ
    fixtures/                  JS / Python交換互換性テスト
    rules/                     ルールの未確認状態と出典方針
  PokeTCGDashboard/             React / TypeScript / Vite / Tailwind / Recharts
  PokeTCGSim/                   確率CLI・共通ルール・GUI対戦・AI・探索・バッチ
  scripts/                     seed・契約の再生成
  tests/                       データ検証 / Playwright
  package.json / pnpm-lock.yaml ツールと依存をルートで一元管理
```

## ローカル起動

Node.js 24、pnpm 11.25.0を使用。通常の開発環境ではルートで以下を実行します。

```powershell
cd C:\GAMEDEV\PokemonTCG
pnpm install --frozen-lockfile
pnpm db:seed
pnpm auth:setup
pnpm build
pnpm dev
```

ブラウザで http://127.0.0.1:8787 を開き、ローカルメンバー1または2でログインします。初回起動時に生成されるアクセスキーは .wrangler/auth/credentials.local で確認できます。終了はCtrl+C。`pnpm` がない通常のNode環境では `npm install -g pnpm@11.25.0` で用意できます。lockfileを維持するため、依存インストールにはpnpmを使用してください。

本作業環境はnpmがPATHになく、Codex同梱pnpmを使用しました。同じ環境の場合：

```powershell
$nodeRoot = Split-Path (Split-Path (Get-Command node).Source)
node "$nodeRoot/node_modules/pnpm/bin/pnpm.cjs" --store-dir .pnpm-store --node-linker hoisted --config.enable-global-virtual-store=false install --frozen-lockfile
node node_modules/wrangler/bin/wrangler.js d1 migrations apply poketcg-local --local --persist-to .wrangler/d2-final
node node_modules/vite/bin/vite.js build PokeTCGDashboard
node scripts/dev-local.mjs
```

ローカル専用で127.0.0.1にバインドします。スマートフォン表示は375pxのブラウザエミュレーションで検証済みです。実機Safari/iOSでの確認は残課題です。ローカル起動では外部サービス・Cloudflareアカウントは不要です。認証用のローカルファイルは自動生成され、Gitの対象外です。

## 検証

```powershell
pnpm typecheck
pnpm lint
pnpm test
pnpm build
pnpm test:e2e
pnpm test:d3
pnpm test:d4
```

E2Eはインストール済みMicrosoft Edgeを使用します。別環境では `playwright.config.ts` のchannelを変更し対応ブラウザを用意してください。pnpmがない場合は `node node_modules/typescript/bin/tsc --noEmit`、`node node_modules/eslint/bin/eslint.js .`、`node --test tests/*.test.mjs`、`node node_modules/vite/bin/vite.js build PokeTCGDashboard`、`node node_modules/playwright/cli.js test` が対応します。

Python側の契約検証（Simulator実装ではありません）：

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r Shared/fixtures/requirements.txt
.venv/Scripts/python Shared/fixtures/verify.py
```

結果と画像は [docs/VALIDATION.md](../VALIDATION.md) を参照。

## データと実装範囲

- ホーム：40戦、現役5デッキの成績、スターミーを含む相性表、勝率グラフ、#36〜40、次回候補。
- デッキ一覧・詳細：6レシピ各60枚、カテゴリ枚数、提供された方針・検証課題、デッキ全体の対面成績。
- 対戦記録：35戦分の集計＋確認済み個別5戦（#36〜40）。
- 第36〜38戦の版・日付・先後は不明。第39〜40戦は日付と版を確認済み、先後は不明。
- イルカマン未対戦、スターミー履歴を分離。カード効果・番号・印刷版・所持数は未確認。
- D2でD1永続化・読取API・カードマスター／所持管理・交換JSONを追加。D3で対戦・デッキ登録、版管理、分析、ガイド、購入管理を追加。D4で2名限定認証とPWAを追加しました。

## バックアップ・復元

D2では所持情報を書込みます。交換JSONを保存してバックアップし、カード・デッキ・対戦の内容が一致するローカルDBに復元できます。サーバー停止中に .wrangler/d2-final を別の保存先へフォルダごとコピーして完全バックアップできます。復元時はサーバーを停止し、現在のフォルダを別名で保存した上でバックアップフォルダを .wrangler/d2-final としてコピーし、pnpm db:seed → pnpm dev で起動して記録を確認します。D3の対戦画面から全データJSON・対戦CSV・履歴集計CSVも保存できます。全データJSONは監査・アーカイブ用で、画面の交換JSON復元は所持情報専用です。正式仕様・`Shared/`・ソース・lockfile・docsをフォルダコピーまたはGitで保存してください。復元後 `pnpm install --frozen-lockfile` → `pnpm test` → `pnpm build`。依存実体は再取得します。リモートD1のバックアップは後続Phaseです。

Gitはルートに初期化済み。コミット・remote・push・CIデプロイ設定は未実施。Cloudflare公開済み（https://poketcg-lab.ameotoko.workers.dev）。指定1名のAccessとWorker側JWT検証を設定し、ユーザーがログイン成功を確認済みです。公開後レビュー承認済みです。詳細は [D4設計と検証](../D4_REVIEW.md)。

## Simulator Phase S1
初手・サイド落ちの解析確率とMonte Carlo検証を実装しました。[起動方法と仕様](../../PokeTCGSim/README.md)。PC・スマートフォンの新URLログインとPWAの移行確認はユーザー承認済み。S1レビュー承認済み。

## Simulator Phase S2
基本ルールの状態遷移、合法手判定、非公開情報を分離した観測、状態・乱数の保存復元を実装しました。テスト用架空カードでCLIから検証できます。[起動方法と仕様](../../PokeTCGSim/README.md)。S2レビュー承認済み。

## Simulator Phase S3（進行中）
公式カード効果の参照と共通トレーナーズ11種類、カースドボムの裁定シナリオを実装しました。全5デッキの個別効果対応は未完了。[S3実装台帳](../../PokeTCGSim/docs/S3_EFFECTS.md)。

S3の当面の対象は、公式デッキコードを確認済みの4デッキ・6対面に更新しました。カード詳細68種類の公式属性を収集し、個別効果の実装・対戦検証を継続しています。

## Simulator Phase S3レビュー
公式現行5デッキで全10対面、先攻後攻各1戦の通し動作確認が完了しました。[S3実装台帳](../../PokeTCGSim/docs/S3_EFFECTS.md)。S3レビュー承認済み。

## Simulator Phase S4
Windows手動対戦画面を実装しました。プロジェクトルートの [PokeTCGSim-Start.cmd](../../PokeTCGSim-Start.cmd) で起動。公式画像は同梱せず、ユーザー提供・利用許諾済みの画像を指定できます。[操作方法](../../PokeTCGSim/README.md)。S4レビュー承認済み。

レビュー指摘を反映し、カード選択による合法手絞り込み、行動分類、詳細表示、にげるコスト、山札検索プレビュー、番終了操作とカースドボム処理を改善しました。修正版はレビュー承認済みです。

現行5デッキ81種類の公式画像を個人利用の対戦画面で直接表示する機能を追加しました。画像ファイルはアプリ終了までメモリ内に保持されます。

複数枚のエネルギー・山札サーチ・トラッシュ回収・複数対象処理に一括選択ダイアログを追加しました。選択済みの対象を確認し、まとめて確定できます。

暗号マニアの解読の山札順表示・順番入替と、盤面の付属エネルギー画像・総枚数表示を追加しました。

## Simulator Phase S5

ステップ/Turn移動、公開履歴の自動再生、巻き戻し、手動対戦再開・分岐、ローカルリプレイ保存復元を実装しました。[操作方法](../../PokeTCGSim/README.md)。S5レビュー承認済み。

## Simulator Phase S6

現行5デッキの専用AI、AI対AI観戦・人間対AI練習、速度調整、AI判断ログ、AIリプレイ保存・再検証を実装しました。[操作方法](../../PokeTCGSim/README.md)。S6レビュー待ち。

S6レビュー修正版では公開行動ログのワザ名・対象、溶岩洞左右画像、付属どうぐ画像、エネルギー移動元・移動先を確認できます。

## AI自動強化 v4.0

追加仕様は [PokemonTCG_AI_Design_v4.md](../../PokemonTCG_AI_Design_v4.md)、初回調査・実装計画は [AI_V4_IMPLEMENTATION_PLAN.md](../../PokeTCGSim/docs/AI_V4_IMPLEMENTATION_PLAN.md)。承認済みS6のAIをBaselineとして保存し、独立した測定と問題候補分析を開始しました。

S6-A/Bでは共通戦術・独立デッキ戦術・AI版比較を実装し、ワザ使用後の制限を盤面・詳細・リプレイに表示する。v4.0追加方針として将来10〜15デッキの対応と新規デッキ学習Wizardの設計を反映した。

S7ではAI判断インスペクター、問題候補検出、未知情報サンプル比較、ローカル問題局面DB、学習用人間介入・AI復帰・分岐比較を追加しました。詳細は PokeTCGSim/docs/AI_V4_IMPLEMENTATION_PLAN.md。

S8では高速並列自動対戦を追加しました。通常の対戦画面から別ウィンドウで操作し、SQLiteチェックポイント・JSON出力を使用できます。性能計測は PokeTCGSim/benchmarks/s8-performance-results.json。

S9は評価重みの自動最適化と独立検証を実装済み（レビュー待ち）。正式AIは s6-heuristic-2 のまま。新規セッションでは [HANDOVER.md](../../HANDOVER.md) を参照してください。

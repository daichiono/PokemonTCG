<!-- Historical record; current instructions are in root AGENTS.md / HANDOVER.md. Relative links rebased. -->

# 最新引継ぎ：S14-M2-Bの未配備準備

[準備・上限・費用・残ゲート](../../PokeTCGSim/docs/S14_M2_B_PREPARATION.md)。初期10戦/月6000要求を実装。専用D1 edge gate＋Firestore APIの二重予約、時間30k秒/原本6GiB/backup8GiB/private download8GiB月、失敗/孤立の予約保持。新D1 SQL/control/入口はdisabled既定、既存認証・DB・AI不変。438/438（222.782秒）、Node31/31・型/Lint、旧180DB/AI94、byte context206/旧40境界契約が成功。

ユーザーがCF Free/現状0円と回答。総額試算203〜334円/月、保守resource計画931円（保証なし）。Free binding資格/実費は未確認、Paid必要なら1159円で停止。資源作成・課金・OS・本番/実配備は別承認待ち、学習/新強さ研究/実人間記録0。機能6044742は独立へ流用しない。通常commit/pushだけ、main/タグなし。以下は履歴。

# 最新引継ぎ：S14-M2-A2配備前検証

[検証・残ゲート](../../PokeTCGSim/docs/S14_M2_A2_VALIDATION.md) / [M2-B未実行配備計画](../../PokeTCGSim/docs/S14_M2_B_DEPLOYMENT_PLAN.md)。Cloud保存gzip/旧JSON互換・backup graph/新namespace復元plan・孤立hold、43wheel lock、digest固定Dockerfile、205ファイルbyte保持contextを準備。Windows隔離5deck×8境界一致、全体425/425（217.703秒）、Dashboard25/25・型/Lint・旧180DB/AI94照合。Linux/実IAM/サービス復旧/quota強制/スマホは未完。

容量実測により旧157円/90戦モデルを現APIへ適用しないと訂正。初期10戦/月・追加203〜328円を条件付き推薦、既存CF費用C0不明で総1,000円は未証明。30戦567〜864円/90戦上限外、詳細は機械COST。要求/byte枠は設計だけ、人間公開前必須。クラウド資源/課金/OS/本番/認証/AI/recipe/学習/強さ研究変更0、M2-Bは別承認待ち。seed6044642/6044650〜6044654は機能専用。通常commit/push後レビュー、main/タグなし。以下は履歴。

# 最新引継ぎ：S14-M2-A最初のローカルAPI

[実装・API契約・再現・残ゲート](../../PokeTCGSim/docs/S14_M2_A_MINIMAL_API.md)。認証→合法1手→永続保存→再取得を実装。元Access署名JWT/owner照合、revision/要求ID、AI1境界、教師イベント同時commitと収集停止。専用12件と実HTTP強制終了後の再起動・再送を確認。全体/互換指紋はS14_M2_A_VALIDATION/ACCEPTANCE.json。旧180DB/AI94と既存runtime/認証/recipe不変、学習/実人間記録/新強さ比較0。

Cloud Run用Firestore/GCS公開アダプターはローカルfake検証のみ。実IAM/サービス接続/Linux/backup/スマホGUI/exportは残る。クラウド資源作成・課金・OS・本番設定変更は別承認待ち。機能6044542/6044543は新独立に流用しない。通常commit/pushだけ、main/タグ/正式昇格なし。以下は履歴。

# 最新引継ぎ：Cloud Run東京を本命に追加調査

[東京費用・認証・教師互換](../../PokeTCGSim/docs/S14_CLOUD_RUN_TOKYO.md)。公式公開地域表から東京単価を抽出し、PITR/7backup/私的GCSコピー/通信/registry込み標準3戦日20MBは追加約157円/月の条件付き推定。実JPY請求/usageは未確認。ユーザー希望に沿いCloud Runを本命、M1Bの2GB VPSをfallbackとする。公式CF GCP federated bindingのtarget_url→Google ID token＋元Access本人JWTを別検証、長期SA鍵なしの案。

隔離Windows5family×24境界のJSON→互換SQLite/既存verify/S14-C読取を確認。cloud保存同意は旧local同意と別、web thinking時間は未測定。Linux生byte互換/実IAM/Firestore-GCS公開commit/競合・再起動/実機/実費は未確認。機能6044442〜6044446は新独立へ再利用しない。今回も調査のみでM2未着手、無料資源作成/契約/本番CF/学習/AI式重み効果recipe/既存データ変更なし。通常commit/push後レビュー待ち。以下は履歴。

# 最新引継ぎ：S14-M1B低コスト追加調査

M1合格後、利用2名/原則1対戦/1〜5戦日の低コスト構成を追加調査。第一推薦はKAGOYA NVMe2GB/200GBの日額・月上限770円（新domain更新費込み参考月916円）、VPC betaでdomainを省く案と公開Tunnelの代替を比較。0円Python DO/OCIは互換・idle回収等の条件付き。ConoHa前回試算は維持調整費込みPDF3,969円を使う補足訂正をM1Bへ記録。Windows単一プロセスA/C各120合成境界、Qtなし、peak対戦約65MiB/検証圧縮約116〜130MiB。Linux/API/connector未測定、1/2GBは試験推薦で実証済みとしない。機能seed6044342/6044343を独立評価へ流用しない。

[実現性](../../PokeTCGSim/docs/S14_M1B_LOW_COST_FEASIBILITY.md)・[総費用/容量](../../PokeTCGSim/docs/S14_M1B_COST_COMPARISON.md)・[改訂工程](../../PokeTCGSim/docs/S14_M1B_REVISED_IMPLEMENTATION_PLAN.md)。単一プロセス/1境界AI進行で56〜84hへ再見積もり、認証/冪等/永続outbox/互換/backupは維持。今回調査と隔離合成probeだけ、既存コード/DB/教師/AI/認証/OS/本番不変、学習/新規強さ0。403/403は前回GUI回帰の保持値。M2以降/契約/無料リソース作成も別承認待ち。通常commit/pushのみ。以下は過去の履歴。

# 最新引継ぎ：収集支援GUI・S14-M1調査

S14-C基盤承認後、教師データの収集件数/学習用途許可済み件数、5family不足、既存準備ゲート、対戦終了時の原本/リプレイ保存案内をQtに実装。学習実行なし。原本0件、全体403/403（234.056秒、専用8件）、Dashboard25/25、型/Lint成功。旧180DB/AI94と旧S14-A/B/C証跡を照合、正式AI/式/重み/ルール/レシピ/認証/本番・成績分離を維持。追加研究0戦、S12累積4955.549秒不変。[操作・限界](../../PokeTCGSim/docs/S14_COLLECTION_SUPPORT.md)。

S14-M1は調査設計のみ。既存Dashboard→Worker→Tunnel→Python VPSの案、API/所有者認可/原子的永続化/差分同期/375px UI/費用/復旧を4書へ整理。Qt import禁止のWindows24合成境界でcore再利用を確認したがLinux未実行。API/モバイル/VPS契約・課金/デプロイ/本番Access変更なし。M2-A以降は明示承認待ち。教師生データやSecretをcommitしない。[調査](../../PokeTCGSim/docs/S14_M1_CLOUD_MOBILE_FEASIBILITY.md)・[構成](../../PokeTCGSim/docs/S14_M1_ARCHITECTURE.md)・[VPS比較](../../PokeTCGSim/docs/S14_M1_VPS_COMPARISON.md)・[工程](../../PokeTCGSim/docs/S14_M1_IMPLEMENTATION_PLAN.md)。通常commit/push可、main/タグなし。

以下は過去の記録。

# 最新引継ぎ：S14-C基盤、教師データ不足で学習保留

S14-B承認後、作業フォルダー内の教師原本0件を確認。学習は実行せず、read-only snapshot監査・人間由来/学習同意manifest・対戦/分岐/時期を分離する分割・未学習独立候補の計画を実装。CLI imitation-inventory/audit/plan、基準Cの特徴抽出のみ。候補はparameters=null、推論/AI登録/対戦利用なし。全体395/395（217.358秒、専用23件を含む）、Dashboard25/25、型/Lint成功。旧180DB/AI94ファイル・S14-A/B収集/Coaching/UIソースと形式は不変。正式AI/式/重み/レシピ/認証/実カード-Simulation-教師分離を維持。追加研究0戦/S14-C学習0回。次はS14-Aで人間の未支援プレイを蓄積し、本人の学習用途同意を別に確認する。学習本体/S14-D以降は未着手。[状態・収集・ゲート](../../PokeTCGSim/docs/S14_C_IMITATION.md)。

以下は過去の記録。

# 最新引継ぎ：S14-B AI Coaching、レビュー待ち

S14-A承認後、Qt「AI Coaching（行動後）」とCLI coaching-reviewを実装。本人の選択時点の許可観測だけで既存A/Cの優先度・理由・代替・不確実性を示し、実行手を変更しない。全体372/372（209.421秒、Coaching20件・教師20件を含む）、Dashboard25/25、型/Lint成功。旧180DB/AI94ファイルとS14-A収集ソース/形式を維持。助言前に教師収集を停止し、別のローカル支援履歴で同じ対戦の支援後収集を拒否する。既存教師原本/Replay形式は不変。公開リプレイ/全情報/AI操作は対象外。Dashboard/認証/本番DB・正式AI/式/重み/レシピは維持。新規強さ比較0戦、ユーザーデータ収集0件。S14-C以降は未着手。[手順・限界](../../PokeTCGSim/docs/S14_B_COACHING.md)。

以下は過去の記録。

# 最新引継ぎ：S14-A ローカル人間判断収集、レビュー待ち

S13-C公開ユーザー承認後、人間操作のオプトイン記録・保存・再実行検証・明示出力・追記レビュー/訂正・同意撤回/削除・同じ対戦の収集再開を実装。UI「人間の判断記録」、CLI teaching-*。全体352/352（208.536秒、教師専用20件を含む）、Dashboard25/25、型/Lint成功。旧180DB/AI94ファイル不変。初回CLI文字コード1件はUTF-8環境統一後の全体再実行で解消。正式AI/式/重み/レシピ/revision5、実カード/Simulation分離、認証と公開Workerは維持。追加強さ比較0戦、実ユーザーの教師データ収集0件（合成検証のみ）。原本は両者の非公開情報を含むローカルファイルでGit/ネットワークへ送らない。実カードの完全再現入力は未提供、欠測手入力は別sourceで隔離。S14-B以降は着手しない。[手順・限界](../../PokeTCGSim/docs/S14_A_HUMAN_RECORDS.md)。

以下は過去の記録。

# 最新引継ぎ：S13-C承認・本番公開済み

完全SQLバックアップの隔離復元17表照合後、0014だけを本番適用し、承認済みdcb3ba9を公開。Worker d825a2c0-0c00-43e3-93d8-b0b8a3d7be65、配信100%。既存16表/実カード54戦/8版不変、Simulation専用4表は空。Secret名/type6件・DB/ASSETS・runtime維持、keep-vars、Accessポリシー変更なし。未認証10経路とブラウザーログイン壁を確認。認証済み本番操作は未確認。Dashboard25/25・型/Lint/build/dry-run成功。バックアップ/生行は.wrangler/s13c-releaseに非公開保持。詳細[PokeTCGSim/docs/S13_C_DEPLOYMENT.md](../../PokeTCGSim/docs/S13_C_DEPLOYMENT.md)。正式AI/式/重み/レシピ/S12累積/C条件付き推薦は維持。S14以降/main/タグ/正式昇格は行わない。

以下は公開前の記録。

# 最新引継ぎ：S13-C Dashboard統合、ローカル受入・レビュー待ち

S13-Bユーザー承認後、Simulation専用ページ/API/4表・0014 migrationを実装。明示JSON出力→preview→確認import→不変report、各保存時点は合算しない。実カード表/履歴/所持/購入/レシピ/旧交換1.1/backup1.2は不変。違うnamespaceで保存し、未登録版やレシピ差を自動補正しない。semantic hashで重複、条件IDと凍結条件の矛盾をSQLトリガー＋atomic batchで拒否。

差/区間/保守幅/戦術欠測、AI/相手/先後/配置/seed・未完了ID・指紋/所持印刷版未確認を表示。Shared厳密schema、UTF-8 payload hash、公開数値再集計、Unicode安全な分割保存。20,000視点/8MiB payload、16MiB body、一覧30件。CIはローカル算出値としてseed coverage/範囲を検査、bootstrap自体やAI実行の真正性はWorkerで認証しない。

Simulator332/332（235.522秒）、専用4/4再確認、Dashboard25/25（専用7）、型/Lint/build、D4＋S13-C E2E6/6（18.1秒）/D3管理2/2（15.7秒）、375/1440成功。旧172Batch+A6+B2の180DB整合/hash、AI94ファイル不変とB実行指紋一致。専用新規強さ比較0戦。容量試験は10,000合成条件であり対戦成績ではない。S12累積4955.549秒、C条件付き推薦維持。

通常commit/push後レビュー待ち。公開D1/通常ローカル永続DBへのmigration・デプロイ・有料設定変更は未実施、0014は隔離ローカルDBで検証。通常起動時は既存db:seed/build/dev手順で追加migrationを反映する。S14以降/main/タグ/正式昇格/AI式重みレシピ変更/追加研究は禁止。旧完了--run/凍結auditは再実行せず、s13c_acceptance.pyで追加0戦照合。旧data junctionの再帰削除禁止を維持。報告S13_C_DASHBOARD.md、契約Shared/schemas/simulation-report.md、機械S13_C_ACCEPTANCE/VALIDATION.json。

## 以下は過去の記録（最新は上記）

# 最新引継ぎ：S13-B分析、レビュー待ち

S13-Aはユーザー承認済み。「次へ」によりS13-Bだけを実装。comparison-analyze CLI/Qt「保存結果を分析」、新旧対応差・完全seed百分位bootstrap95%（2000回/91217）・全予定条件の保守幅・未完了ID、相手版/AI/組/先後/配置/seed、AI感度差と方向反転を保存。CIは完全seed2未満null、対応完走点と完全seed点を分離。構築自動採否なし。

新比較は既存Headless callbackでマリガン/初進化/通常攻撃/正の直接damage（コピー/対象選択後を含みdamage_countersを除外）を収集。グローバルturnと自分の番番号、未収集/未成立/未処理/途中停止を分離。旧Aの未収集値を復元せず読取/分析/出力。旧A再開は新指紋では拒否し、保持a30b417コードを使う。181ファイルの生byte zip/manifest、両承認manifestとの一致・隔離コード照合を追加0戦で確認。中間4DBは完了済み読取資料。

全体328/328（202.810秒）、Dashboard18/18、型/Lint/build/E2E4/4、日本語375/1440成功。初回回帰の確率CLI2件はimport名前衝突を修正、全体再実行成功。旧172Batch/旧A6DB byte不変、旧r164再開拒否/r5の8identity一致、AI94ファイル不変。C/F×水/ルカリオ・2seed/各16戦・P1のみ先後均等・2/4workerの機能32戦、正本data/comparison_runs/s13-b-acceptanceは完了。4144200〜4144205は機能専用、新独立へ流用しない。S12追加研究0戦/累積4955.549秒を維持し、C条件付き推薦も維持。

通常commit/push後レビュー待ち。S13-C Dashboard/以降、main/タグ/正式昇格、AI式重みレシピ変更/追加研究は行わない。追加0戦はs13b_acceptance.py、完了済み--runを再実行しない。詳細S13_B_ANALYSIS.md/PLAN、S13_B_ACCEPTANCE.json/FUNCTIONAL.json/VALIDATION.json。旧S12のガード緩和/凍結成果上書きを禁止し、既存worktree data junctionは再帰削除しない。

## 以下は過去の記録（最新は上記）

# 最新引継ぎ：S13-A 版比較実行、レビュー待ち

S12追加カード/版比較をユーザー承認。S13-Aとして保存版の比較実行を実装。ローカル「デッキ版比較」とcomparison-* CLI、登録8版カタログ（7版実行可）、レシピ限定のDashboardバックアップ1.2/交換/従来snapshot取込、固定相手/複数AI/対応seed/先後/配置を事前凍結する。SQLite comparison_meta/resultsは旧Batchと別、完了/未完了IDは上書きしない。既存AI94ファイル・正式A/式/重み/ルールrevision5・ID/枚数/hashを維持。

最大4worker/4096MiB/Below Normal、累積予算/50分連続上限/10分冷却、停止再開・OS終了後の10秒不確実時間計上。進捗JSONは2秒限定再試行、失敗時もSQLiteの保存済み結果を保持。新版同型でも相手を旧指定版に維持。実戦数/評価視点と未完了/引分を分離し、非公開ゾーンや実カード記録を専用JSONへ含めない。

全体312/312（201.549秒）、最終専用19/19、Dashboard18/18、型/Lint/build/E2E4/4、日本語375/1440確認。172DB整合/hash不変、旧revision164再開拒否、r5の8DB identity一致。s12_version_verify.py --archiveも追加0戦成功。C/F×2組の最終機能28実戦/32視点、4044207/4044208、CLI保存→Qt QThread→出力・2/4workerを確認。正本data/comparison_runs/s13-acceptance-finalは完了、追加実行しない。s13_acceptance.pyは既定で追加0戦照合。指紋/出力整合の補強前の56機能戦は別s13-acceptanceとs13-acceptance-v2に保持し最終成果へ合算しない。4044200〜4044208は全て機能用で新独立へ流用禁止。

S12累積4955.549/7200秒は不変。C条件付き推薦維持。S13-A成果は通常commit/push、main/タグ/正式昇格は行わずレビュー待ち。S13-Bの詳細差/区間/戦術分析、S13-C Dashboard、S14以降は別指示を待つ。詳細S13_A_VERSION_COMPARISON.md、機械結果S13_A_ACCEPTANCE.json/S13_A_FUNCTIONAL.json。旧S12の凍結runnerはUI/CLI変更でソース照合が止まるため、緩和せず保持zipの隔離コードまたは--archiveで照合する。過去worktreeのdata junctionを再帰削除しない。

## 以下は過去の記録（最新は上記）

# 最新引継ぎ：S12登録版比較完了

ユーザーはS12後半とC条件付き推薦を承認し、2カード対応と2組比較を追加承認。公式確認したベルト/ギリーをルールrevision5へ実装。AI94 Pythonファイル/式/重み/正式AI A・登録ID/数量/hashは不変。水1.1は公式コード60枚一致、ルカリオ新仮IDは同効果例で所持印刷版未確認。研究用Headlessの版→family対応だけを追加し、共有Headlessは不変。

独立24seed1014100〜1014123、C/F・共通C/F相手・旧5相手版・先後/配置均等。6912戦完走/分102/未完了・対戦エラー0。ルカリオ新−旧 C+5.99 [0.26,12.14]pt、F+6.15 [0.10,12.71]。水C+4.43 [-2.34,10.94]、F+4.79 [-2.08,11.46]。未調整区間、ΔF−ΔCは双方0を含み追加価値未確認。Cの条件付き推薦を維持し、構築採否はユーザー判断。[報告](../../PokeTCGSim/docs/S12_VERSION_COMPARISON.md)。

正本data/batch_runs/s12-versionsは8DB finished、operations.active=false。pilot3544000、比較1014100〜1014123、機能3644200/3644201は使用済み・新独立へ再利用禁止。完了済み--run/旧凍結auditは実行しない。追加0戦はs12_version_report.py→verify.py→document.py（verify/documentもs12_version_接頭辞）、公開のみはs12_version_verify.py --archive。173ファイルのbyte同一ソースzip/manifestを保存する。復元は隔離checkoutのみ。

回帰291/291＋集計2/2、Dashboard18/18、型/Lint/build/E2E4/4。旧164DB hash不変/現版再開拒否、保持した9a96abaのr4コードで98DB条件照合。隔離worktree .wrangler/s12-retained-9a96aba/PokeTCGSim/dataは正本dataへのjunctionなので再帰削除しない。旧r4の勝率へ新r5結果を合算しない。

S12累積3564.689＋機能600＋session790.860＝4955.549/7200秒、残り37.41分。最大4worker/4096MiB Job/Below Normal、温度未取得。ユーザー承認の今回範囲完了、正式AI/昇格基準/main/タグ/S13以降は変更せずレビュー待ち。

## 以下は過去の記録（最新は上記）

# 最新引継ぎ：S12独立評価・用途別推薦まで

ユーザー承認の後半を実施。独立11,520戦完走、未完了/対戦エラー0。C/F共通得点率52.56/52.77%、F−C+0.21pt [0.10,0.33]、直接F713勝709敗18分。平均/P95判断C1.034/2.575ms、F6.102/21.469ms。Simulation/ValidationともCを対応済み固定5版に限定推薦、正式AIはA。構築差への追加価値は未確認。

残ゲート：本番ルカリオ2.2のMax Belt、水1.1のギリー50406が未実装、両新版の公式参照もない。構築変更比較は0戦、S12全体の無条件完了ではない。ルール/レシピ変更禁止を維持し、別途レビュー指示を待つ。実カード54戦中4戦を条件付き参考表示、校正や構築効果の結論なし。

正本 `PokeTCGSim/data/batch_runs/s12-final` は64DB finished、operations.active=false。独立1014000〜1014023と速度3344000使用済み、新独立へ再利用禁止。1014024〜1014999は今回未使用。完了済み--runは実行しない。追加0戦で `s12_final_report.py` → `s12_final_supplement.py` → `s12_final_verify.py --local` → `s12_champion_document.py`。公開のみならverify --archiveを使う。既存の混在改行を保つ157ファイルの凍結ソースzipとmanifestを保存、再実行用の展開は隔離checkoutだけとする。旧凍結auditやscreening reportで最新masterを上書きしない。

S12累積1946.157＋機能600＋今回session1018.532＝3564.689/7200秒。最大4worker/4096MiB Job/Below Normal、連続50分未満、温度未取得。282/282、Dashboard18/18、型/Lint/build/E2E4/4、149source/旧100DB/新64DB照合。benchmark専用progress限定再試行、AI/ルール/保存互換性は不変。S13/S14/S15は要件反映のみ。正式変更/main/タグ/後続実装はレビュー待ち。

## 以下は過去の記録（最新は上記）

# Pokémon TCG Lab — S12品質・戦術監査とスクリーニング完了

## 最新：S12監査・候補スクリーニング完了、レビュー待ち

ユーザーが残り品質監査・デッキ固有戦術テストと、問題がなければ条件/seed/件数を凍結してスクリーニングまで継続することを承認。今回の範囲は完了。独立最終評価・構築変更検証・Champion選定・S13へは進んでいない。正式AI、旧AIの方策/式/重み/ID、固定5レシピ、ルールrevision4は変更なし。残した未確認範囲も含む報告は `PokeTCGSim/docs/S12_SCREENING.md` と `S12_QUALITY_TACTICAL.md`。

監査16局面×6候補＝96ケース全件で合法性/入力不変/許可観測と記録予算行動の一致。既知勝利6ケースはA5件・他6件。旧4,164DBのseed使用範囲を照合後、pilot3044000（2worker60戦13.422秒）の時間だけからscreening3144000〜3144003・4seedを事前凍結。全15対面・先後/AI配置均等、候補Baseline/A/B/C/D/F、共通相手Baseline/A/C/F。32実配置DBで3,840の一意条件を保存し、同条件の再利用を明示した延べ評価5,760件を取得。

完走3,837・引分20・step上限3・対戦エラー0。Baseline同士ヤドキング3戦がアカデミー/番終了を反復し1000step上限に達した。機能再現1回でhash一致・全遷移合法を確認し、未完了を勝敗化せず保持して未処理IDのみ再開。別に表示progress.jsonのWindows置換失敗が3回あり、DB整合/既存行不変を確認後に同じ凍結runnerを再開。条件・seed・本数・上限・AIを変更せず、処理済みIDは再試行しなかった。仕掛り再計算最大18件の不確定分は件数へ合算せず、session時間へ全計上。

共通4相手得点率A47.81/B53.59/C56.98/D・F57.76%。C−A+9.17pt、F−A+9.95pt、F−C+0.78pt。4seed・多重比較未調整で確認的結論にしない。F/C直接は122勝118敗。D/Fの勝敗集計は同じ、終局hash956/960。平均判断/P95はC0.921/2.219ms、D7.730/32.558、F5.630/20.550。高速CとFを有力候補、Bを高速対照として整理し、Championは選んでいない。全候補のヤドキングの弱さ等を限界へ記載。

全体278/278（181.207秒、今回集計検査4件含む）、Dashboard18/18、型/Lint/build、375/1440 E2E4/4（17.9秒）成功。Lintは生成済み旧worktree内の設定を拾ったため `PokeTCGSim/test-results/**` だけを既存除外へ追加して再確認。旧66DBは旧コード照合・hash不変、新34DBは整合/全ID/条件/指紋を照合。今回 `PokeTCGSim/src` とSharedの変更0。

正本 `PokeTCGSim/data/batch_runs/s12-screening`。全34DBの予約IDは記録済みfinished、operations.active=false。ただしcompleted=falseを3件含む。pilot＋screening346.157秒、継承1200＋機能枠400込み累積1946.157秒/7200秒（32.44分）。最大4worker/pilot2・4096MiB Job・Below Normal、観測Jobピーク174.32MiB、温度未取得。pilot3044000/screen3144000〜3144003は新独立へ再利用しない。独立予約1014000〜1014999は未使用維持。

追加0戦の照合/再集計は既存Pythonと `PYTHONPATH=PokeTCGSim/src;.python-deps` で `PokeTCGSim/benchmarks/s12_screening_report.py`。完了した--run/resumeは再実行しない。s12_tactical_audit.pyも凍結根拠JSONを上書きしない。凍結 `s12-screening-plan.json` / `s12-screening-scope.json`、結果 `S12_SCREENING_RESULTS.json` / `S12_CHAMPION_RESULTS.json`、回帰 `S12_SCREENING_VALIDATION.json`、診断/再開証拠を保存。DB・生trace・私的リプレイ・キャッシュはGit除外。機械結果の対戦コード/終局hashは秘匿領域を含まない集計用記録。

次はユーザーレビュー後、独立評価条件の凍結と実時間再現性、実在する構築版差の評価へ進む。今回は停止。main/タグ/正式昇格/S13実装なし。以下は履歴。

## 最新訂正：こんじきのほのおは基本炎限定、ふしぎなアメのマヒ回復を修正

ユーザー指摘後、公式画像048543_P_HIBIKINOHOUOUEX.jpgをブラウザで確認。「基本〔炎アイコン〕エネルギー」が正しく、抽出テキストのアイコン脱落を見落としたA-002は誤指摘として撤回。既存の炎限定処理は変更しない。レックウザの雷加速過小評価という前回の推測も撤回。過去の誤判定はS12_FOLLOWUP_BEFORE_CORRECTION.json/旧e2d88a0に保存し、最新結果はretracted_false_positive。

ふしぎなアメ進化でマヒが回復するユーザーの確認に合わせ、trainers.pyの進化処理でparalysis_until=0へ修正。ルールrevision4、旧revision2/3の保存状態はそのまま再開しない。A-001/003修正済み。AIの方策/重み/ID・固定レシピは不変。S12全監査・Champion比較は未完了。以下のA-002重大ゲート・追加承認待ちは訂正前の履歴であり、今後の判断根拠にしない。詳細PokeTCGSim/docs/S12_RULE_FIX.md。

訂正後は専用7/7、全体274/274（182.216秒）成功。Dashboard/型/Lint/ビルド/E2Eはコード不変の直前成功結果を保持。旧66DBを旧コードで照合しrevision4での再開拒否も確認。前回900＋今回機能予約300＝1200/7200秒、新規強さ評価0戦/独立seed未消費。最新監査はs12_followup_audit.py、誤判定履歴はS12_FOLLOWUP_BEFORE_CORRECTION.json、旧回帰はS12_RULE_FIX_VALIDATION_REV3.jsonへ分離。

## 訂正前履歴：バブル水修正済み・A-002/003で比較保留

ユーザーがA-001修正、J4/監査push、回帰成功後S12継続を明示承認。e4cd38fまで通常push成功。水ポケモンへのバブル水付属でparalysis_untilも解除しルールrevision2→3。AI方策/重み/ID・レシピは不変。専用5/5・全体272/272（181.949秒）、Dashboard18/18、型検査/Lint/ビルド/E2E4/4成功。初回回帰の旧版期待値5失敗は旧証拠を保持しテストだけ版遷移へ適応。旧66DBは旧コードで照合成功、前後byte hash一致、新ルールでの再開拒否を確認。

継続監査でA-002：こんじきのほのおが基本炎しか選べず基本雷不可（公式は基本エネルギー）、A-003：ふしぎなアメ進化後もマヒ期限残存を再現。後者は固定対戦での到達/頻度未確認。未承認の効果変更をせずA-002を重大ゲートとして比較前でレビュー待ち。詳細 `PokeTCGSim/docs/S12_RULE_FIX.md`。新規強さ比較0戦・独立seed未消費。前回400＋今回500＝900/7200秒を機能確認として保守計上、温度未取得。S12完了/Champion推薦なし。

最新結果 `S12_CHAMPION_RESULTS.json`、初回証拠 `S12_INITIAL_AUDIT.json`、追加監査 `S12_FOLLOWUP_AUDIT.json`、回帰 `S12_RULE_FIX_VALIDATION.json`、保存物照合 `S12_RETAINED_VERIFICATION.json`。再現は `PYTHONPATH=PokeTCGSim/src;.python-deps;PokeTCGSim/tests` で `s12_followup_audit.py`、専用は `-m unittest test_s12_quality`。旧 `s12_quality_audit.py` はe4cd38f専用。旧照合用detached worktreeを `PokeTCGSim/test-results/s12-legacy-e4cd38f` に保持、data junctionから既存ローカルDBを読取参照。旧worktreeから--runしない。junctionを再帰削除しない。

## 履歴：S12-A-001による初回選定保留

ユーザー添付依頼を `PokeTCGSim/docs/S12_CHAMPION_REQUEST.md` に保存。J4基盤承認と通常commit/push、S12開始と成果commit/pushの指示あり。J4は正式昇格せず研究Fを維持し追加研究を停止。自動構築・枚数最適化は対象外。S13-A版比較/B差と指標/C Dashboard、S14実カード比較へ方針を変更（今回は要件まで）。

品質監査でバブル水をつけても `paralysis_until` が残り攻撃できない事象を再現。ルール・AI・レシピは変更しない。重大不具合時レビューという依頼第7節に従いChampion比較を停止。正式AIはs6-heuristic-2。詳細 `PokeTCGSim/docs/S12_CHAMPION.md`、再開計画/AI限界/S13要件/機械結果あり。6主要候補は実設定ストアで解決成功。新規強さ評価0戦・独立seed未消費。S12完了とは扱わない。

再現：`.wrangler/sim-python.local` のPython、`PYTHONPATH=PokeTCGSim/src;.python-deps` で `PokeTCGSim/benchmarks/s12_quality_audit.py`。合成fixtureのseed42は強さ評価用ではない。旧J4の--runを再実行しない。`s11_integrated_verify.py` は109保護ファイル・旧60新6DB・84保存戦を追加0戦で照合成功。

Simulator267/267（186.081秒）、Dashboard18/18、型検査/Lint/ビルド、375px/1440px E2E4/4成功。S12機能確認は400秒を保守予約（新規強さ評価0秒）/7200秒。温度未取得。Git pushは新指示を示しても自動承認レビューが旧J4禁止を理由に拒否し、未実施。回避せず最終報告でユーザーへ明示確認を依頼する。既存DB・非公開リプレイ・キャッシュはcommit対象外。

## 最新：J4探索統合（レビュー待ち）

ユーザーがJ3-Cを承認し、Fを次の研究出発点としてJ4探索統合を指示。旧F/S10/J3-Bを変更せず新規agents/integrated/へ追加。Fの既知勝利/上書きを保護し、baseline_incomparable時だけS10提案→同じS7の2サンプル×相手2方策の合法な本人→相手→本人比較→厳格ゲート。先頭1手実行、実観測後再計画、Shadow/無効化、GUI/CLI/Batch/保存/再検証へ接続。

F＝s11jc-5e38542aa9f6edd0、I＝s11j4-ed23d111af007e19、Shadow＝s11j4-c7a4f493ca19f52e。正式AI s6-heuristic-2、旧ID/式/重み/ルール/Simulator固定レシピは不変。追加128遷移/64ms、Fを含む384遷移/200msの協調停止。途中停止の部分経路は棄却し、保存時はFとノード上限/非上書きだけを再検証する。部分経路自体の再実行認証は行わない。

全体267/267（186.122秒）/専用11/11、Dashboard18/18、型検査/Lint/ビルド、375px/1440px E2E4/4、GUI1280×720/1440×900成功。既存7機能局面×3方式、保護109ファイル/旧60新6DBの照合成功。4158DBのseed監査後に設定/ソースを凍結。試運転の時間だけで独立1seedを固定。試運転4＋独立80＝84戦、引分2・未完了/異常0。F/I各40戦24勝15敗1分、得点差0.00pt、全40組の最終hash一致。平均6.71→10.21ms/P95 27.44→59.26ms、追加上書き0。起動91/時間停止64/提案一致27、保持された完了比較条件0。強化・統計的非劣性・全履歴一致は未確認。Fを研究出発点として維持する提案。再調整/追加対戦なし。

新対戦19.25秒、継承3159.11＋機能350予約＝累積3528.36秒（58.81分）/3600秒。最大4worker/pilot2、4096MiB Job、Below Normal、CPU取得1点30.42%、Jobピーク150.30MiB、温度未取得。使用済み機能2544200/2544201、pilot2644000、独立2744000は新独立へ流用しない。2744001は今回未使用、S12予約と過去の使用済みseedも維持。

正本data/batch_runs/s11-j4-integratedは全6DB finished/operations.active=false。完走済み--runを再実行しない。復元s11_integrated_restore.py、追加対戦0の照合verify.py→report.py、既存局面diagnose.py。報告docs/S11_INTEGRATED.md、事前計画S11_INTEGRATED_PLAN.md、機械結果/設定benchmarks/S11_INTEGRATED_*.json、s11-j4-plan.json/independent-scope.json。将来旧報告を再生成する場合は当該成果commitを使用する。

承認済みJ3-C e4f81e8は既存originへ通常push済み。J4は完了時ローカルcommitのみ、レビュー前pushなし。GA/I3/S12以降・main/タグ/正式昇格は保留。次はJ4レビューを待ち、無断で対戦/次工程を開始しない。以下のレビュー待ちやJ4禁止は各時点の履歴。

## 最新：J3-C D1探索効率改善を実装・検証完了（レビュー待ち）

J3-B承認後、D1のT1/T5・厳格ゲート・予算を維持して不要な代替探索と重複処理を省いた。新規agents/efficient/へ分離し旧ソース/重み/IDは維持。F s11jc-5e38542aa9f6edd0、Shadow s11jc-482394eddc647ed6。PはD1 s11jb-77eeb97c720bfdb4、補助B s11i-2a1e18957f71dfaf。B既知継続勝利の後は代替不起動、Route内の許可観測/情報キー/終端再利用、手札shuffle3種の未知境界事前棄却、前計画照合の全合法手JSON化省略を追加。

既存D1 55,592判断と6局面を再利用。全体256/256（179.099秒）/専用11/11、Dashboard18/18、型検査/Lint/ビルド、375px/1440px E2E4/4、GUI1280×720/1440×900成功後に設定/実行ソースを凍結。試運転4＋独立160＝164戦、引分/未完了/異常0。P/F各80戦47勝33敗、各デッキ・両seedも同じ勝敗で差0.00pt、80組中79組は最終hash一致。平均8.58→6.26ms（27.08%減）、P95 37.73→22.91ms、時間停止82→26、上書き5→6。全履歴一致や統計的非劣性の証明ではない。Fを次の研究出発点候補として提案するが、正式AIは維持。

旧104ファイル/旧54新6DBの整合性・全マスク・条件・レシピ/AI/ソース/ノードを照合。新対戦29.609秒、継承2729.50＋機能確認400予約＝3159.11秒（52.65分）/3600秒。最大4worker/pilot2、4096MiB Job、Below Normal、CPU平均29.25%/最大29.72%、Jobピーク153.36MiB、温度未取得。pilot2344000、独立2444000〜2444001、機能2244200/2244201は新独立へ再利用しない。既存4152DBのseed範囲を確認。

正本data/batch_runs/s11-j3c-efficientの全6DB finished/operations.active=false。完走済み--runは再実行しない。cloneはs11_efficient_restore.py、追加対戦0の閲覧/再集計はverify.py→report.py、既存6局面の再確認はdiagnose.py。報告docs/S11_EFFICIENT.md、機械結果benchmarks/S11_EFFICIENT_RESULTS.json/DIAGNOSIS.json/VERIFICATION.json、凍結plan/scope保存。キャッシュ件数は途中時間停止を除く。旧J3-B報告再生成は元commit7b9c9adを使用し、旧DB照合は新verifyを使う。J3-B承認分7b9c9adだけをpush済み。J3-Cの計画も含むpushは自動レビューで拒否されたため実行せず、承認済み旧commitの固定指定pushだけに限定した。J3-Cは完了時ローカルcommitのみ。J4/GA/I3/S12以降・main/タグ/正式昇格は未実施。

## 最新：J3-B承認済み、J3-C D1探索効率を実装・検証中

ユーザーがJ3-Bを承認し、D1をベースに起動条件と処理速度の改善を指示。事前計画PokeTCGSim/docs/S11_EFFICIENT_PLAN.md。旧D1/J3-B/J3-AのID・式/重み・ルール・固定レシピは維持し、新規agents/efficientへ分離。根のT1/T5と256遷移/200ms等を維持してB継続の既知勝利後に代替探索を開始しない、Routeの許可観測/キー/終端の再利用、手札shuffle3行動の未知境界事前棄却を追加。全体回帰を独立比較の前に実施し、設定凍結後に試運転と比較を行う。継承2729.50秒＋機能400秒＋新対戦最大400秒、累積3600秒以内。以下はJ3-B完了時の記録。

## 最新：J3-B実装・検証完了（レビュー待ち）

J3-A承認後、相手応答を含む本人→相手→本人の共有エンジン合法実行、同じS7サンプルの根手2つ×相手2方策×2サンプル比較、保守ゲート、先頭1手実行と実観測再計画を追加。研究R s11j3-964360f5dec17bac、Shadow S s11j3-35a5cbdba6bf4705。Pは旧D1 s11jb-77eeb97c720bfdb4、補助/本人継続Bはs11i-2a1e18957f71dfaf。正式AI・旧式/重み/安全処理/ルール・Simulator固定レシピとJ3-Aの指紋を維持。有限サンプルのモデル比較であり勝利保証ではない。

試運転4＋独立160＝164戦、引分/未完了/異常0。P/R各80戦は43勝37敗、差0.00pt、両seed別も0、実上書き1回で改善未確認。R判断平均61.31ms/P95 303.73ms（P11.63/76.37）で費用対効果は未確認。起動990/4956、時間停止900、全4条件完了90。結果を見た調整や追加seedなし。研究出発点はD1維持を提案。

最終全体245/245（299.390秒）・専用14/14、Dashboard18/18、型検査/Lint/ビルド、375px/1440px E2E4/4、GUI1280×720/1440×900成功。初回242件の旧S10互換1件を非AIの既知指紋処理だけで修正し、比較時batchソースをbenchmarks/reproductionへ保存。旧99ファイルと旧48/新6DBを整合性/マスク/配置/seed/AI/レシピ/ソース/遷移上限で照合。RのID・設定・seed・結果は不変。

新対戦114.328秒、継承2015.17秒＋機能再確認600秒で保守計上し計2729.50秒（45.49分）/3600秒。機能予約400秒から実費の見落としを避けるため600秒で最終計上（対戦予算/設定は不変）。最大4worker/pilot2、4096MiB Job、Below Normal、CPU平均38.54%/最大49.94%、Jobピーク169.79MiB、温度未取得。

正本data/batch_runs/s11-j3b-multiturnの全6DB finished、operations.active=false。pilot2044000、独立2144000〜2144001、機能1944200/1944201は新独立に再利用しない。旧seed・S12予約未流用。完走済み--runを再実行しない。旧互換修正により元studyの--prepare/--runは凍結検査で拒否する。復元s11_multiturn_restore.py、読取再集計report.py、verify.py、合成例cases.pyを使う。報告docs/S11_MULTITURN.md、機械結果benchmarks/S11_MULTITURN_RESULTS.json/VERIFICATION.json、plan/scope/infrastructure-transition/validationを保存。生DB/私的リプレイ/設定実体はGit除外。J3-A承認分はcedd628までpush済み、J3-Bはローカルcommitのみ。J4/GA/I3/S12以降・main/タグ/正式昇格は未実施。

## 最新：J3-A承認済み、J3-B実行可能な複数ターン計画を進行中

ユーザーがJ3-Aを承認し、相手応答を含む実行可能な複数ターン計画の実装を明示指示。正式AI・旧候補・重み・ルール・固定レシピとJ3-Aの既存ソースを維持する。事前計画PokeTCGSim/docs/S11_MULTITURN_PLAN.md、凍結計画benchmarks/s11-j3b-plan.json。新規agents/multiturn、dispatch/replay/GUI/バッチ接続を追加し機能検証中。継承2015.17秒＋機能予約400秒＋新規対戦最大900秒、合計3600秒以内。独立はpilot速度からseed数を凍結してから開始する。以下はJ3-A完了当時の履歴。

## 最新：J2承認済み・J3-A Shadow基盤を実装（レビュー待ち）

J2の承認と継続指示に基づき、サイド取得・複数ターン計画を条件付きの読取専用分析として追加した。既存D1等の行動選択は維持。最大2攻撃機会/12案、公開の返しのサイド交換、実観測の変化による継続/失効/再計画を扱う。GUI全情報観戦の判断ログ、保存リプレイ再分析、版指紋付き独立保存へ接続。J3全体の実行可能な複数ターン探索・相手応答の証明・採用ゲートは未実装。詳細PokeTCGSim/docs/S11_STRATEGIC_PLANNER.md、事前範囲S11_STRATEGIC_PLANNER_PLAN.md、機械結果S11_STRATEGIC_RESULTS.json/VERIFICATION.json。

Simulator全体229/229（251.689秒）＋後追加を含む専用12/12（ユニーク231）、Dashboard18/18、型検査/Lint/ビルド、375px/1440px E2E4/4、GUI1280×720/1440×900成功。旧96ファイルと既存48DBを照合し旧J2 IDを維持。5既存局面の分析50回、平均0.263ms/P95 0.660ms（局面限定）。水・レックウザの準備局面は候補0で、変身/加速後の将来打点を未展開。新規強さ評価0戦、改善未測定。継承1715.17秒＋機能確認予約300秒＝2015.17秒/3600秒（33.59分）を保守計上。新規seed予約なし。

再集計はs11_strategy_analyze.py、旧版照合はs11_strategy_verify.py（追加対戦なし）。私的リプレイは--replayと--acknowledge-private-dataで分析し、出力をdata/strategy_analysis以下に限定。旧AI/リプレイ/DBは更新しない。正式AI・重み・ルール・Simulator固定レシピを維持。J4/GA/I3/S12以降・タグ/main/正式昇格は未実施。J2承認分とDashboard更新は8e7faffまで通常push済み。J3-Aはローカルcommitしレビュー前にpushしない。

J2は2026-12-23にユーザーレビュー承認済み。次工程J3を開始する。以下のJ2レビュー待ち・承認前禁止は当時の履歴として読む。J2の性能改善は未確認のまま保持する。

## Dashboard最新更新：ルカリオZ Ver2.2（2026-12-23）

ユーザー明示指示で本番登録・デプロイ済み。0013、登録入力Shared/seed/lucario-v2.2.json、再現/照合スクリプトを追加。60枚、追加5/削除5、ACE SPECはベルト1枚。既存50戦（35集計＋15個別）と全旧版/所持/購入/他デッキを維持。ルカリオ通算12勝13敗、旧2.1は3勝2敗、新2.2は0勝0敗。所持不足表示・ガイド更新。単体18件、型検査/Lint/ビルド、375px/1440px E2E4件成功。公開デプロイ1636ef8a-1b5f-4d93-a83e-0a26892282a0。詳細docs/LUCARIO_V22.md。Simulator固定レシピ不変。J2は引き続きレビュー待ち。

## 最新状況（以下の履歴より優先）

ユーザーがJ1Bを承認し次工程を指示したため、D1を出発点に5デッキ固有計画を実装・検証した。J2は未承認でレビュー待ち。J2 1,920戦（Shadow120/pilot360/独立1,440）、引分19、未完了/異常0。正式A相手のE−凍結D1差+0.21pt（95% seed区間+0.00〜+0.62）。平均Headless 17.88ms/P95 184.36ms。 改善は1seedの引分→勝利1戦のみで未確認。速度目標未達のため大量対戦用の研究出発点は旧D1を提案し、J3へ進まずレビューを待つ。

J1B継承999.624秒と機能確認予約60秒込み累積1715.17秒（28.59分）/3600秒、最大4worker・4096MiB Job・Below Normal。温度未取得。 全体217/217＋後追加を含むJ2専用14/14（ユニーク219件）、Dashboard16/16、型検査/Lint/ビルド、375px/1440px E2E4/4。GUI1280×720/1440×900、前提/条件付き前半列/基準途中列、公開抑制、保存/replay/batchを確認。

E `s11j2-ecfcecae0526fc2f`、Shadow `s11j2-1281b55d67b80e7c`、plugins無効 `s11j2-47a3cb7085a45e6a`。比較親Pは凍結D1 `s11jb-77eeb97c720bfdb4`、補助Bはs11i-2a1e18957f71dfaf。正式A s6-heuristic-2、旧C s11j-cf6cd838ac571baaと旧D1/D2を維持。旧agents/selective/を変更せず、agents/deck_planner/plans/に5モジュールを分離。上書きは確定勝利/即時敗北回避だけ、B主導/先頭1手/観測後再計画を維持する。J3以降・GA/I3・main/タグ/正式昇格は行わない。

情報境界：未知ドロー/相手の選択では止める。盲サイド取得カードは候補/価値から除外し、取得前の既知資源だけで続きを検証する。合法的に見えたチェンジ選択のシャッフル後は未知順序を使わない場/手札操作だけを継続。アカデミーで置いた既知の本人カードの再公開は未知とは扱わない。5局面の全列合法性/実勝利、サイド内容変更/RNG等の不変性、plugins無効のD1同一5デッキhashを確認。

報告PokeTCGSim/docs/S11_DECK_TACTICAL_PLANNER.md、例S11_DECK_TACTICAL_CASES.md、事前計画S11_DECK_PLANNER_PLAN.md、機械結果benchmarks/S11_DECK_TACTICAL_RESULTS.json、凍結計画benchmarks/s11-j2-plan.json。旧48ソース/34DBとJ2全14DBのmask/条件/SQLite/指紋/ノードを照合した。

正本data/batch_runs/s11-j2-deck-plansはfinished、operations.active=false。完走済み--runを再実行せず、s11_deck_report.py→s11_deck_document.pyで閲覧/再集計（追加0戦）。cloneはs11_deck_restore.pyで保存B/PとE/S/Oを復元しID一致を確認。旧J1B再集計は元commit121a8aaの環境を使う。設定実体/DB/生ログ/非公開リプレイ/画像はGit除外。

使用済みshadow1644000〜1644001、pilot1744000〜1744001、独立1844000〜1844007。機能1644200〜1644207も新しい独立へ流用しない。過去J1/J1B独立は使用済みのまま、S12予約1014000〜1014999は未使用。

開始HEAD121a8aa、開発ブランチcodex/s11-self-play。J2実装/テスト完了時にcommitする。AGENTSの通常手順に従いJ2のpushはレビュー承認後とし、タグ/main/正式昇格は行わない。最新コミットはgit log -1。報告後は追加実験を行わずレビューを待つ。

以下はJ1B完了時の履歴（今回承認済み）。

# Pokémon TCG Lab — S11-J1B完了・レビュー待ち

## 最新状況（以下の履歴より優先）

J1Bは共通基盤・選択起動・同条件経路比較・保守的上書き・Shadow・GUI/保存/バッチを実装し、修正版3,120戦（Shadow120/pilot600/独立2,400）と全22DB検証を完了、ユーザーレビュー待ち。D1−Bの同じA相手の差+0.21pt（95% seed区間+0.00〜+0.62）、D2−Bの同じA相手の差+0.42pt（95% seed区間+0.00〜+1.25）。 引分20、未完了/異常0。 D1は平均8.55ms/P95 39.09msで目標達成、D2は13.84ms/111.56msで未達。差は1seedの1〜2勝分だけで改善未確認。次の研究の出発点はD1を提案し、正式昇格/J2移行は行わない。

累積予算消費999.62秒（16.66分）/60分。失敗/無効化分と保守的機能確認枠も含む。最大4worker・4096MiB Job・Below Normal、温度未取得。 Simulator205/205、専用17/17（全体に含む）、Dashboard16/16、型検査/Lint/ビルド、375px/1440px E2E4/4成功。GUIは1280×720/1440×900、D2選択/経路比較表示/公開抑制を確認。

正式A s6-heuristic-2、固定B `s11i-2a1e18957f71dfaf`、旧C s11j-cf6cd838ac571baa は維持。D1 `s11jb-77eeb97c720bfdb4` / D2 `s11jb-ab3667aad0a99419`、補助Bはreal_followup25%、他100%。正式AI/既存式/重み/安全処理/ルール/固定レシピ/旧J1パッケージは不変。GA停止、I3/J2以降保留。J1は基盤だけ承認、性能不合格。J1Bの完了承認はまだ受けていない。main/タグ/正式昇格は禁止。

経緯：J1B旧Dの比較器反例（Bの確定勝利やサイド取得を非勝利攻撃に替え得る）を機能確認で検出し、独立1,012戦を停止・無効化。勝率で調整していない。ユーザーが修正・新ID/未使用seed再評価を明示承認。旧ソース/設定/DBは旧正本のreproduction_sources/frozen-plan.jsonに保存、旧結果は合算しない。生DB/設定実体/私的リプレイ/画像/ログはGit除外。

報告 `PokeTCGSim/docs/S11_SELECTIVE_TACTICAL_PLANNER.md`、レビュー例20件程度 `S11_SELECTIVE_TACTICAL_CASES.md`、機械結果 `benchmarks/S11_SELECTIVE_TACTICAL_RESULTS.json`、計画 `benchmarks/s11-j1b-plan.json`。実装前分析はs11-j1b-diagnosis.json。保存J1の2戦のうち1戦hash一致・1戦時計差を明記し、因果効果を断定しない。

正本 `PokeTCGSim/data/batch_runs/s11-j1b-selective-v2/` はfinished、operations.active=false。全22DBの条件/マスク/指紋/SQLite/256遷移を照合。完走済み--runを再実行しない。閲覧/再集計はs11_selective_report.py→s11_selective_document.py（追加対戦0）。cloneはs11_selective_restore.pyでBと現在のD設定を復元し、ID不一致なら上書き拒否。旧J1の再集計は元commit6cfd649の環境で行う。旧無効Dは元commitへ保存ソースを重ねて復元する。

使用済み：修正版shadow1344300〜1344301、pilot1444100〜1444101、独立1545000〜1545007。旧失敗/開発1344000〜1344001、1344100〜1344101、1444000〜1444001、無効独立1544000〜1544007は再利用しない。機能1344200/1344210〜1344215も独立へ流用しない。J1独立1244000系は使用済み、S12予約1014000〜1014999は未使用。

開始HEAD6cfd649、既存開発ブランチcodex/s11-self-playへcommit/pushを明示承認済み。最新成果はgit log -1、リモートrefとHEADの一致はgit ls-remoteで照合。強制push/履歴書換えはしない。報告後は追加実験せずレビューを待つ。

以下はJ1完了時の履歴。

# Pokémon TCG Lab — S11-J1完了・レビュー待ち

## 最新状況：J1（以下の履歴より優先）

共通目標指向型戦術プランナー、GUI/リプレイ/Headless/Batch接続、機能確認と凍結比較を完了。ユーザー指定BはI2開始親 `s11i-2a1e18957f71dfaf`（real_followup25%、他100%、8ba基準）。C `s11j-cf6cd838ac571baa` は同じBを補助評価器に固定。Aは正式AI `s6-heuristic-2`。設定・実行ソース15指紋をpilot前に凍結し、結果を見た調整/追加seedは行わない。

pilot360＋独立1,440＝1,800戦、独立8seed。B/C直接はC勝率22.08%、純勝敗差-55.21pt。同じA相手のC−B差-22.50pt（95% seed区間-27.71〜-16.88）。引分14、未完了/異常0。 勝率改善を基盤の合格条件とはせず、結果と限界は `PokeTCGSim/docs/S11_TACTICAL_PLANNER.md` に記載。

対戦計算1737.66秒（28.96分）/60分、最大4worker・4096MiB Job・Below Normal。CPU平均33.85%/最大95.16%、Jobピーク188.54MiB。温度未取得。 Simulator全体188/188、J1専用21/21（全体に含む）、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。 B指定Cの11例、Gの旧レックウザ敗戦ハッシュ一致、合成10例の全列合法性と即時勝利3経路を検証。12番目の目標変更例は旧目標を注入する機能対照で、自律選択の成功例とは数えない。

正式AI・Baseline・保存候補・旧評価式/重み・既存探索本体・ルール・固定レシピは不変。GA追加最適化停止、I3保留。J1はユーザーレビュー待ち、J2/J3/J4/S12/S13・正式昇格・mainマージ・タグへ進まない。今回J1の既存開発ブランチへのcommit/pushは明示承認済み。

正本 `PokeTCGSim/data/batch_runs/s11-j1-planner/` のstudy-stateはfinished、operations.active=false。全12DBのマスク/条件均等/指紋/SQLite整合性/512遷移上限を照合。閲覧・再集計は `s11_planner_report.py` → `s11_planner_document.py`（追加対戦0）。完走済みの--runは再実行しない。報告 `S11_TACTICAL_PLANNER.md`、例 `S11_TACTICAL_PLANNER_CASES.md`、機械結果 `benchmarks/S11_TACTICAL_PLANNER_RESULTS.json`、計画 `benchmarks/s11-j1-plan.json`。

使用済みseed：pilot1144000〜1144001、独立1244000〜1244007。変更後AIの独立評価へ再利用しない。機能用1054000〜1054003/1054010〜1054014も独立へ流用しない。S12予約1014000系は未使用。cloneは `s11_multiplier_restore.py` で保存Bを復元後、計画のconfigをPlannerConfigとしてregisterし、CのID一致を確認する。DB・設定実体・私的リプレイ・画像・生ログはGit除外。

開発ブランチcodex/s11-self-play。開始HEAD5cbec09、表示名修正0a52784。最新成果は `git log -1`、リモートは `git ls-remote origin refs/heads/codex/s11-self-play` で照合。強制push・履歴書換えを行わない。

割込依頼：本番Dashboardのwater表示名を「ヒトデマン」→「イルカマン」に修正済み。D1更新1件・再読込確認、0012_water_display_name.sql保存。Shared seedは既に正しく、レシピ/対戦/Access不変。

## 以下はI2完了時の履歴

# Pokémon TCG Lab — S11-I2完了・レビュー待ち

## 最新状況：S11-I2（以下の履歴より優先）

S11-I1はユーザー承認済み。S11-I2は集団6・子6・3世代、共通9倍率のみのGAを完了しレビュー待ち。47,520戦、世代内生成18体＋初期補充1体、作業親更新0回。学習後親は開始親s11i-2a1e18957f71dfaf（real_followup25%、他100%）のままで、追加学習による改善は確認できない。独立24seedでは0%対照比+1.67pt、H100%比+0.37pt（後者の95%区間は0を含む）。正式AI・Baseline・H式/安全処理/旧ID・S9重み・ルール・固定レシピは不変。I3/S12・正式昇格・タグ・mainマージは未実施。

pilot45.50秒＋本実験1692.49秒＝1737.99秒（約29分）/90分。最大4worker・4096MiB Job・Below Normal。CPU平均28.13%/最大58.06%、Jobピーク529.78MiB、温度未取得、50分未満で冷却0回。引分395、未完了/異常0。

報告は `PokeTCGSim/docs/S11_MULTIPLIER_GA.md`、全集計は `PokeTCGSim/benchmarks/S11_MULTIPLIER_GA_RESULTS.json`、事前計画は `PokeTCGSim/benchmarks/s11-i2-ga-plan.json`。ローカル正本 `PokeTCGSim/data/training_runs/s11-i2-multiplier-ga/ga-state.json` はfinished、operations.active=false。完走済みの学習は再開せず、閲覧・照合は `s11_multiplier_report.py`（追加対戦0）を使う。

使用済みは学習914000〜914011、検証924000〜924023、独立934000〜934023。単体954000/954001は合成記録のseedラベル（新規強さ評価ではない）。これらを変更後AIの独立評価へ流用しない。S12予約1014000〜1014999は未使用。

全270DBの結果マスク・SQLite整合性・条件均等・AI/レシピ/ソース指紋、全18体の交叉/変異、学習だけの選抜、既存検証ゲート、独立前の役割凍結を照合済み。Simulator全体165件＋後追加2件を含む専用7件（ユニーク167）、Dashboard16件、型検査・Lint・ビルド、375px/1440px E2E4件が成功。既存Gの5敗戦254判断を再現して回帰確認。

設定実体はGit除外。cloneでは `s11_multiplier_restore.py` で保存数値から旧S9基準と全24研究個体を復元する。既存GUIの「S11-I1 倍率設定」にI2個体も表示される。ソースが異なれば旧ID上書きを拒否。公開KO由来のサイド/終局を能力・攻撃・unknownへ分類するが、相手自爆も含む終局の直接由来であり対戦全体の勝因とは断定しない。

開始HEAD aa71647600535844a7a117ed43a30664f6c01eca、開発ブランチcodex/s11-self-play。I2成果をcommitし、I2のユーザーレビューを待つ。I2のpush・タグ・追加実験・I3は実施しない。最新コミットはgit log -1で確認する。

## 以下はS11-I1完了時の履歴

# Pokémon TCG Lab — S11-I1完了・レビュー待ち

## 最新状況：S11-I1（以下の履歴より優先）

ユーザーがS11-Hを実装/機能面で承認し、IをI1分析/I2 GA再最適化/I3探索再評価へ分割した。今回はI1のみ完了。依頼書は `PokeTCGSim/docs/S11_ABLATION_REQUEST.md`、報告は `S11_ABLATION.md`、全機械結果は `PokeTCGSim/benchmarks/S11_ABLATION_RESULTS.json`、次工程提案は `S11_I2_OPTIMIZATION_PLAN.md`。正式AI、Baseline、Hの9式/既存ID、S9重み、ルール、固定レシピは不変。I2/I3・GA・正式昇格・タグ・mainマージは未実施。

`agents/ablation/policy.py` が9項目の独立倍率0〜150%を新しいs11i版として保存する。Hパッケージを変更せず、0%でもHの即時勝利/致命的ボム安全処理は固定。両基準の254観測で0%採用手/100%全候補が一致し、全0%実対戦でも安全処理による基準差0。ただし人工反例では差があるため一般同値ではなく「H安全処理付き基準」と扱う。

基本30構成＋影響上位2項目の感度8構成、比較8、独立確認4、正式ベース移植4の54評価、計18,960戦（pilot240を再利用）を完走。15対面・先後・配置・固定相手を均等化、172DB、引分217・未完了/異常0。独立候補は比較段階でreal_followup25%（他100%）と共通50%に凍結し、確認後に変更していない。

real_followup25%は8ba基準比+2.99pt [95% seed bootstrap +0.90,+4.86]、H100%比+0.69pt [−0.14,+1.60]。正式ベースで同じ倍率は基準比+2.78pt [+1.39,+5.00]。全体を弱めれば必ず改善する結果ではなく、H100%への明確な上積み・最適倍率は未確定。共通50%は独立確認で基準比+2.29pt [−0.42,+5.21]。詳細のデッキ別/先後/対面/区間、重複・副作用・因果計測の限界は報告書を読む。

主なI1候補ID：0% s11i-9061a8c60200dda5、100% s11i-cf138693e6dc5b6e、real_followup25% s11i-2a1e18957f71dfaf、共通50% s11i-11d1996efac89b2f。正式ベースの同候補はs11i-ccdefea34bc11f3f。初期集団案 `benchmarks/s11-i2-initial-population.json` は研究用。C系3構成は比較seedで基準と全状態ハッシュが同じで、行動の多様性が増えたとは数えない。既存の正式AIへ自動採用しない。

ローカル正本 `PokeTCGSim/data/training_runs/s11-i1-ablation/` のstudy-state.jsonはfinished。計算はpilot18.11＋本実験682.56＝700.67秒（約11.68分）/90分。最大4worker、4GiB Job、Below Normal。CPU平均41.44%/最大88.04%、Jobピーク299.99MiB、最低利用可能10,202MiB。温度未取得、50分未満で冷却0回。CPU使用率による熱的安全は保証しない。

screen814000〜814001、compare824000〜824003、confirm834000〜834007、formal844000〜844003、単体815000系は使用済み。I2学習914000系・検証924000系、S12最終1014000系は予約のみで未使用。今回の独立確認はS12最終の代替ではない。

確認のみなら `python PokeTCGSim/benchmarks/s11_ablation_verify.py`（追加対戦0）。再集計は `s11_ablation.py --report` → `s11_ablation_interpret.py`（追加対戦0）。回帰のみ再実行する `s11_ablation_regression.py` は旧5敗戦を再現するため閲覧だけならJSONを読む。完了済み実験を--runで再開しない。非公開DB・生ログ・設定実体はGit除外。

検証はSimulator全体158/158＋後追加2試験を含むI1専用7/7（ユニーク160）、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。全DBマスク/選抜順/指紋/seed/旧H IDを照合。能力勝利やサイド取得の厳密な因果帰属は未計測であり、共有resolver名や直近自行動から推定しない。

開始HEAD ad999f9、originの対象refは5a2b4a6と照合済みで、G/Hはcommit済み・当時未pushだった。今回の指示でG/H/I1をcodex/s11-self-playへ通常commit/pushする。最新refはgit status -sb、git log -1、git ls-remote origin refs/heads/codex/s11-self-playで照合する。I1報告後は追加実験をせずレビューを待つ。

I1成果コミット `66f2c9066c929b7311556d11f97e1ac6049c02ab` を既存originのcodex/s11-self-playへ通常pushし、リモートref一致を確認済み。Gの2603aff・Hのad999f9も同時に反映した。強制push・mainマージ・タグ・追加学習は行っていない。この確認記録も同ブランチへ反映する。

## 以下はS11-H完了当時の履歴

## 最新状況：S11-H（以下の履歴より優先）

S11-Gはユーザーレビュー承認済み。H開始指示に従い、`PokeTCGSim/src/poketcgsim/agents/tactical/` に行動後評価とデッキ戦術の候補を分離して実装した。詳細は `PokeTCGSim/docs/S11_TACTICAL.md`。正式AI s6-heuristic-2、Baseline、ルール・固定レシピ・既存S9重みは不変。Iの再最適化、S12/13、push・タグは未実施。

候補は正式ベース `s11h-c2ce41363bbef6d3`、8ba作業親ベース `s11h-0c28ed62c244fd61`。GUIの「S11-H 戦術候補」、既存CLIのpolicy/version、Batch、リプレイから利用できる。基準S9設定がないcloneでは作業親ベースは非表示。復元方法はH報告書参照。H版はソース指紋付きであり、Hコードを変更すると版が変わる。

レックウザの全加速枚数・移動元/先・にげる費用・色を行動後に計算。既知手札の残り手貼りから攻撃できるか、主力準備を壊すかを評価する。既知トップ、未進化を除く実働後続、公開ボム/ホウオウ加速の可能性、ボム後継続、山札ドロー、妨害から攻撃への移行も追加。即時勝利・致命的ボムは旧評価の制約を維持。

事前固定の80条件機能確認（10対面×先後×配置×2基準、seed714000、1worker、上限180秒）は初回19.73秒、設定コピーの防御を補強した最終版13.23秒で完了（計160実行）、各候補17勝23敗、未完了/異常0。係数不変で80件の全状態ハッシュ・5診断が初回と一致。改善未確認。最終は `benchmarks/s11-h-tactical-v2-{plan,results}.json`、旧結果は同名v2なしで保持し、検証は `s11-h-verification.json`。元5敗戦254判断では13判断変更、レックウザStep10はにげる15→−265点で番終了を選ぶ。元経路での比較であり勝利の証明ではない。

Simulator全体151/151＋後追加2試験を含むH専用15/15（ユニーク153件）、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。投影とエンジン一致、非公開順/RNG不変、GUI、リプレイ、直列/2worker、停止再開、指紋改ざん拒否を確認。旧S11-FのBaseline/Hybrid DBの互換性とGの17,280件・73局面ハッシュ・5敗戦・24ペアの保存結果照合も成功。

ローカル機能DBは `PokeTCGSim/data/batch_runs/s11-h-smoke-v2/`（最終）と `s11-h-smoke/`（初回）、画面検証はGit除外の `test-results/s11-h-{1280,1440}.png`。学習を再開しない。Hの713000/713001/713002・714000、Gの712000〜712002、Fの既使用/予約seedを新規独立最終へ再利用しない。次はHレビュー後、別途S11-I開始指示を待つ。正式採用はS12で別途判断する。

## 以下はS11-G完了当時の履歴

## 最新状況（2026-12-22、以下の履歴より優先）

ユーザーがS11-Fレビュー承認済みと明示し、S11-Gの既存データ分析を指示。分析・提案を完了。入口は `PokeTCGSim/docs/S11_DIAGNOSIS.md`、コードは `benchmarks/s11_diagnosis.py`、集計は `benchmarks/s11-g-diagnosis-results.json`。S11-H以降は未着手で次の指示を待つ。

正式AI s6-heuristic-2、Baseline s6-heuristic-1、S11-F開始親b59・作業親8ba、ルール・レシピ・重み・採否基準を維持。既存最終17,280戦と73問題局面を再利用。問題局面は水46/ドラパルト25/ルカリオ2、ヤドキング・レックウザ0で、監査の偏りを確認。学習seed612018の作業親敗戦を各デッキ1件、5件を完全一致再現。計測確認と詳細計測で計10実行、独立した新規評価ではない。

3局面×8ペアの反実仮想は全完了。レックウザの加速→つけかえ→にげるで準備を壊す候補が有力だが差区間は0を含む。水のドロー優先は改善未確認。確定悪手は0件。Hへの優先案は行動後の色/準備/移動費用、主軸成立と後続の実働、公開ボム/加速脅威、目的別の資源管理、均等な監査抽出。詳細な受入例は報告書参照。

私的判断記録と比較枝は `PokeTCGSim/data/training_runs/s11-g-diagnosis/` にGit除外で保存。診断sample seed712000〜712002は使用済み。632000〜632023は今後の変更後AIの独立最終に流用しない。閲覧だけなら再現コードを再実行しない。追加重み最適化は停止。

次の順序はS11-H評価/戦術拡張→S11-I再最適化→S12品質検証/Champion→S13構築。今回H以降・push・タグは行わない。ブランチcodex/s11-self-play、開始HEAD5a2b4a6（5360614の成果＋引継ぎ記録）。リモート現状の照合はDNS不通で未確認。

検証はSimulator138/138、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。新規対戦なしの `s11_diagnosis.py --verify-only` で最終24DBの17,280件・73局面ハッシュ・5敗戦記録・24比較ペアを照合済み。元のsrc/Sharedに変更なし。

## 以下はS11-F完了当時の履歴

## 最新状況（この節を優先）

S11-Eはユーザー承認済み。S11-Fは全10世代・本実験103,680戦（学習/検証86,400、独立最終17,280）を完了。試運転は別3,554戦。引分816・未完了0、作業親更新1回。正式AIはs6-heuristic-2を維持し、S12以降は未着手。今回の成果報告で終了し、次の指示を待つ。追加学習・最終seedの再消費をしない。

報告は `PokeTCGSim/docs/S11_EXTENDED_GA.md`、再現/制御は `PokeTCGSim/benchmarks/s11_extended_ga.py`、追加対戦なしの検証は `s11_extended_ga_verify.py`。計画/集計/デッキ別CI/検証/試運転は `benchmarks/s11-f-*.json`。全1,304DB、条件均等、既使用seedとの非重複、交叉マスク再構成が成功。既存src/Sharedには差分がない。

独立最終各5,760戦：正式2,950勝2,768敗42分（51.22%）、開始親b59は3,031勝2,690敗39分（52.62%）、作業親8baは3,106勝2,617敗37分（53.92%）。作業親−正式+2.71pt（95%区間+1.22〜+4.15）、作業親−開始親+1.30pt（−0.24〜+2.86）。今回の追加学習の確証は未確認。最終8baは保存72からの突然変異のみで生まれた第1世代個体で、交叉の独立した効果は未実証。

条件：C、集団6・子8・10世代・75%mixed・エリート2、学習2/検証4/最終24seed、4worker、4,096MiB、Below Normal、S11-E同等の固定4相手と探索予算・旧5レシピ（water1.0）。Dashboardのヒトデマン1.1へ実験レシピを差し替えていない。温度は取得不能、CPUサンプル平均27.78%/最大75.22%、Job観測最大ピーク212.32MiB、10分冷却2回。

15:23:30 UTC開始、全作業期限18:23:30 UTC（試運転・冷却・検証・報告・Git含む3時間）、延長なし。本実験開始15:35:15、集計保存17:52:09 UTC、壁時計約136.91分、累積予算計上6,685.42秒（監視・復旧込み）/10,800秒。今回の運用時間と累積予算は区別し、増枠していない。

正式最終評価のIPC終了待ちを、運用ドライバーだけの小型完了通知・キュー終了処理・SQLite監視の修正で解消。正式5,760戦と開始親341戦を保持し、未処理IDのみ再開。新しい作業枠を作る--resumeは使わず元期限の--runで継続。保存結果の読み直し試験は0新規対戦・バイト一致で正常終了。アルゴリズムと評価条件を変更していない。

ローカル正本は `PokeTCGSim/data/training_runs/s11-f-extended-ga/main/`。3者の凍結はs11-f-final-freeze.json、完了は集計のstudy_status=finishedとheldout-{formal,start,working}.json。汎用evolution-state.jsonは自動S11-E最終に進めないためpausedで残す。これは未完了学習ではない。再開/参照に通常evolve CLIを使わず専用ドライバーを使用する。完了後は再学習しない。生DB・telemetry・詳細ログ・候補実体はGit除外のまま保持。

本実験seed612000〜612019/622000〜622039/632000〜632023、試運転予約512000〜512019/522000〜522039/532000〜532023は新しい独立最終に再利用しない。進化乱数は611025、試運転511026。既存検証はSimulator138/138、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。

ブランチcodex/s11-self-play。成果コミット53606141902817da0175f0c5c2ed9e392a9e30b6を既存originへ通常pushし、リモートref一致を確認済み（記録UTC 2026-12-21T18:02:48.202324+00:00、作業開始から約159.30分）。このpush記録も別コミットで同ブランチへ反映する。タグ作成、正式採用、S12開始は行わない。最新refはgit status -sb、git log -1、git ls-remote origin refs/heads/codex/s11-self-playで照合する。

## 以下はS11-E完了時点の履歴


# Pokémon TCG Lab — S11-E 集団進化・交叉

## 最新作業（この節を優先）

ユーザーがS11-Eとして一様交叉・ブロック交叉・複数親・エリート/多様性・過去候補再利用・GUI設定・同予算A/B/C比較とcommit/pushを明示指示した。実装は `PokeTCGSim/src/poketcgsim/agents/evolution/`、説明は `PokeTCGSim/docs/S11_CROSSOVER.md`。旧 `agents/training/` のコードと保存形式は変更していない。正式AI・ルール・構築・採否基準を維持し、S12以降は未着手。

実装・検証・比較は完了、ユーザーレビュー待ち。小規模各352戦（計1,056）とC直列再現352戦が成功。全個体/世代/親子関係/結果/状態ハッシュの再現を確認。Simulator138/138、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。GUI設定・保存・一時停止・応答も実プロセスで確認。

比較は3世代・各12,480戦、計37,440戦、未完了0・引分243。独立最終は固定4相手に対してA992勝912敗16分、B994勝918敗8分、C992勝917敗11分（各1,920）。共通の正式AI対照は984勝914敗22分で全ハッシュ一致。A/B/Cの対照差+0.42/+0.52/+0.42ptと、方式間の差はいずれも95%区間に0を含み、明確な優位は未確認。正式AIは維持。

Cで一様4/block4、保存版への作業親更新1回・新規交叉由来個体への更新1回を確認。最終C候補 s9-b59d16abf512b771 は第2世代にblock交叉＋突然変異で生成され、非エリート枠で保持され第3世代で再選定された。独立最終では優位未確認なので正式採用と混同しない。B/Cとも集団サイズ3・エリート保存・パラメータ多様性を維持した。

ブランチ `codex/s11-self-play`。S11-E実装・比較・検証のコミット `bda61b7` を既存originへ通常push済みで、リモートref一致を確認した。upstreamは `origin/codex/s11-self-play`。このpush記録の文書追記も同ブランチに含める。最新HEADは `git log -1` と `git ls-remote origin refs/heads/codex/s11-self-play` で照合できる。タグ作成は未承認で実施していない。正式AI採用・S12以降には進まない。

実行は既存Pythonと `PYTHONPATH=PokeTCGSim/src;.python-deps` を使用。新CLIは `evolve` / `evolve-status`、保存は `evolution-state.json` / `evolution-result.json`。GUI「自己対戦学習」に旧方式/A/B/Cを追加し、集団・交叉設定ダイアログを提供。新旧フォルダの混用をCLIで拒否する。

小規模は `python PokeTCGSim/benchmarks/s11_crossover.py --small`。最終版データは `data/training_runs/s11-e-small-v2/`、全5デッキの比較は同コマンドを引数なしで実行し `data/training_runs/s11-e-comparison-v2/` に保存する。`--method A` 等で方式ごとの独立実行もでき、全方式完了後は引数なしで集計する。計画と各方式/全体の集計は `benchmarks/s11-e-*-v2-*.json`。

Aは1親+N+P−1子、B/CはP親+N子で世代の学習対戦予算を同じにする。固定相手・初期アーカイブ・レシピ・seed・先後/AI配置を共通化し、比較用の最終候補は最後の学習選定候補を凍結する。検証不合格でも研究用の最終評価は実施するが、作業親や正式AIには採用しない。詳細はS11_CROSSOVER.md。

最初の同時起動で共有ファイル発行のWindows競合を検出。修正前の部分比較 `s11-e-comparison/` と小規模 `s11-e-small/` はローカル履歴として保持し本集計から除外。修正前の計画・集計とpipelineのコピーは `data/training_runs/s11-e-publication-pilot/`。既存設定を再書込みせず再利用し、発行のみ共通ロックで直列化する修正後に、新しいv2 seedで小規模検証をやり直してから比較する。

小規模v2の予約seed: 学習212000〜212001、検証222000〜222003、最終232000〜232001。比較v2: 学習312000〜312002、検証322000〜322008、最終332000〜332007。修正前の211000/221000/231000系と311000/321000/331000系、単体テスト201000/202000/203000系も、新規実験の独立最終評価に使わない。

## S11までの引継ぎ（以下は履歴）

## 再開手順

1. `C:\GAMEDEV\PokemonTCG` のAGENTS.md、正式v3/v4仕様、`PokeTCGSim/docs/AI_V4_IMPLEMENTATION_PLAN.md`、`PokeTCGSim/docs/S11_SELF_PLAY.md` を読む。
2. `git status -sb`、`git log -5 --oneline`、タグを確認する。S10承認境界は `a00d6c6` / `s10-complete`。S11作業ブランチは `codex/s11-self-play`。
3. S11は2026-12-21のユーザー指示で実装。レビュー承認待ち。S12以降は開始しない。正式AIは `s6-heuristic-2`、固定Baselineは `s6-heuristic-1`。
4. S11の承認後にタグと既存originへのpushを行う。今回はコミットまで。Cloudflareへは変更しない。

## フェーズと成果

- 0、D1〜D4、S1〜S10はレビュー承認済み。公開URLは https://poketcg-lab.ameotoko.workers.dev 。Access許可1名、既存D1・PWAを維持。
- S11-A: S7分析・問題仮説/反実仮想比較、S8バッチ、S9進化的重み更新、S10探索相手を統合。候補を学習勝率で選び、独立検証のゲートで採否判定し、採用候補を次世代の親にする。最後に親を凍結して独立最終評価する。
- S11-B: Baseline・正式AI・固定Hybrid・過去の全採用/棄却候補をLeagueに保持。世代開始時に相手を固定し、過去版を削除しない。
- S11-C: GUI「自己対戦学習」、CLI、対象デッキ・seed数/対戦数・世代・候補・CPU・探索予算・停止条件・累積時間/合計メモリ上限。停止/再開、候補保存直後の障害復元、旧S9版を親にした新規学習。
- S12の正式Champion採用、品質保証スイート、S13構築最適化は未実施。学習の親更新は正式採用ではない。

## 実装の入口

- `PokeTCGSim/src/poketcgsim/agents/training/pipeline.py`: 設定、split分離、世代更新、S7監査、採否、原子的チェックポイント。
- `agents/training/league.py`: AI版・設定・世代・採用/棄却を保持。
- `agents/training/resources.py`: Windows Job Objectと監視プロセスで学習コーディネーターと子プロセス全体を制限。GUIは上限の対象外。時計は累積、メモリはコミットメモリの合計。OS割当失敗・worker異常・未完了を勝敗と分離する。
- `ui/training_center.py`: 別プロセスの学習をQtワーカーから監視し、進捗・League・採否を表示する。終了時は停止要求。旧版を選んで別実験を作ることでロールバック/重み再利用を行う。
- 既存のルール、観測、探索、S9評価、固定Baselineは変更していない。AIに相手の非公開情報・実山札順・未来乱数を渡さない。

## 実行

`PokeTCGSim-Start.cmd` →「自己対戦学習」。CLIは既存Python環境を使用する。

```powershell
$simPython = Get-Content .wrangler/sim-python.local
$env:PYTHONPATH = 'PokeTCGSim/src;.python-deps'
$env:PYTHONIOENCODING = 'utf-8'
& $simPython -m poketcgsim.cli self-play PokeTCGSim/data/training_runs/my-run --config my-config.json
& $simPython -m poketcgsim.cli self-play PokeTCGSim/data/training_runs/my-run --resume
& $simPython -m poketcgsim.cli self-play-status PokeTCGSim/data/training_runs/my-run
& $simPython -m unittest discover -s PokeTCGSim/tests
```

設定JSONは `TrainingConfig` の部分指定も可能。詳細はS11_SELF_PLAY.md。再開は保存条件を使い、ルール・AI・レシピ・学習コード・予算の変更は拒否する。時間予算を使い切った実験は再開できない。途中分析は段階単位でやり直す場合があるが、S8で確定済みの対戦IDは再実行しない。

## ローカルデータとseed

- `data/training_runs/`、`data/batch_runs/`、`data/ai_versions/`、`data/problem_scenarios/`、リプレイ・SQLite・画像キャッシュ・依存実体はGit/公開対象外。既存S9/S10データも維持。新cloneには生データがない。
- Sharedは契約・seed・レシピの正本、Dashboard D1は実戦の正本。実戦40戦と学習結果を混ぜない。旧水と新水を分離。不明情報を推測しない。
- S9最終seed34000〜34007/35000〜35007、S10比較46100/46101など51000未満をS11では予約済みとして拒否する。
- S11既定: 学習51000〜、検証61000〜、最終71000〜。世代ごとに異なる連続範囲を事前確保する。
- S11回帰試験81000/82000/83000、動作確認91000/92000/93000、全5デッキ統合計測101000/102000/103000は、新規実験の独立最終評価へ流用しない。
- 統合計測の生データは `data/training_runs/s11-integration-final/`。初期の `s11-smoke/` と `s11-integration/` も残している。最終集計は `benchmarks/s11-self-play-results.json`。同じ条件の再現計測であり、途中の結果を見て重みや採否基準を調整していない。

## 検証とレビュー

Simulator131/131成功。S11追加8試験は複数世代の採用/棄却、停止/再開、独立split、候補保存後の障害復元、条件不一致拒否、旧版からの開始、実対戦、OSメモリ制限と累積時間制限を含む。型検査・Lint・Dashboard単体16件・ビルド成功。日本語UIの375px/1440px E2E4件成功。Simulatorの1280×720/1440×900と学習画面、Qtワーカーからの一時停止中もGUIが応答することを確認。GUI動作確認seed111000/112000/113000も開発用として使用済み。

全5デッキの統合計測は `python PokeTCGSim/benchmarks/s11_self_play.py`。2世代、世代境界で一時停止/再開、同型込み15組、先後・AI配置均等、固定探索相手と過去候補を使用。最小探索予算・小標本による機能検証であり、正式AIより強くなったという結論には使わない。集計値はCHANGELOGとbenchmark JSONを確認する。

3,240戦・230.35秒・未完了0。第1世代 s9-480bbafdf388c820 は棄却、第2世代 s9-b5337039ae3f268c は学習内の親に採用。独立最終評価は現行187/360勝、候補189/360勝、差+0.56pt、95%seed bootstrap区間0〜+1.11ptで下限正の条件不成立。正式採用はしない。S7の問題仮説は各世代2件を保存・比較した。

## 維持する既存条件

- 公式コード確認済み現行5デッキを使用し、既存レシピ・S6固定Baselineを変更しない。未知効果は開始前に拒否する。
- S9候補は正式採用基準未達。S10も明確な改善未確認。既存比較の詳細は `PokeTCGSim/docs/S10_SEARCH.md` とbenchmarks。
- 画像は公式URLだけを保持し、画像実体を同梱・恒久保存・公開しない。秘密情報・生ログをGitに含めない。
- 単一Gitリポジトリ、origin https://github.com/daichiono/PokemonTCG.git 。強制push・既存履歴書換・自動デプロイは禁止。

## 次の作業

ユーザーのS11継続指示に基づく追加実験を完了。交叉は結果を見て検討する方針で、現時点では未導入。事前固定した追加実験は `PokeTCGSim/docs/S11_EXTENDED.md`、計画は `benchmarks/s11-extended-plan.json`、実行は `benchmarks/s11_extended.py`。3世代・各3候補、学習4seed/検証8seed/最終24seed、51,840戦すべて完走、引分312、異常/時間/Step上限0。生データは `data/training_runs/s11-extended-mutation-1/`。使用した121000〜121011、131000〜131023、141000〜141023は新規実験の最終評価へ流用しない。

開始親は s9-b5337039ae3f268c。新世代の検証差+0.83/+0.77/+1.42ptはすべて95%区間の下限正を満たさず棄却、親更新0件。凍結した開始親の独立最終評価は正式AI2,930勝/5,760戦、候補2,985勝/5,760戦、差+0.95pt、95%区間−0.31〜+2.29ptで改善未確認。正式AIは維持。集計 `benchmarks/s11-extended-results.json`、30本の学習seed軌跡の行動診断 `benchmarks/s11-extended-diagnostics.json`。重み変更で非強制選択1.01〜6.91%、通常行動1.00〜11.74%が変化したが、その手の良否を示す診断ではない。

当初の1,800秒上限で50,771戦を保存して停止し、残る凍結最終評価1,069戦だけを最大300秒/4,096MiBの追加枠で完了した。追加使用23.33秒、実行合計1,823.51秒。`benchmarks/s11_finish_final.py` は学習や候補選定を延長せず、時間停止した最終評価に限定する一度限りの補助手順。停止状態を `self-play-time-budget-state.json` に保持し、元の計画/identityは変えず、結果の `resource_extensions` に別枠を記録。通常のCLIでの予算消費済み学習の再開は拒否する。完了後の `s11_extended.py` は結果の再読込のみで、チェックポイントと使用時間を変えないことを確認した。

追加実験でもSimulator131/131、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。AI・ルール・学習の更新/採否本体を変更していない。

S11の追加実験と交叉検討用の基準データをユーザーレビューに提示する。交叉を導入する場合はユーザーの指示に従い、この方式との同予算比較と新しい独立seedを用意する。承認後にタグ/pushする。S12はユーザーの開始指示に従う。

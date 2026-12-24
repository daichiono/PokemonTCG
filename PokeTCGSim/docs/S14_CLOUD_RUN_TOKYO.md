# Cloud Run東京：費用・認証・教師互換性の追加調査

確認日：2026-12-24。ユーザーの「Cloud Runを本命として東京費用・認証・教師互換を追加調査」に対応する。**調査・設計と一時合成fixtureだけ**。M2/API/クラウド資源作成/契約/課金/配備、Linux/WSL/Docker導入、本番Access変更、学習は実施しない。正式AI/評価式/重み/効果/recipe/既存データを維持する。

## 推薦と確度

**本命候補を東京Cloud Run request-based＋Firestore Standard＋東京GCSへ更新する。** 既存Access/Workerを入口に保ち、min0で人間の待ち時間に計算費を使わない。標準3戦/日・teacher20MB/戦の明示したモデルでは**追加約157円/月、年間約1,882円**。VPSより低い固定費とOS保守の削減が期待できる一方、永続化Adapterとクラウド受入は必要。M1Bの2GB VPSは比較・fallbackとして保持する。

これは**東京の公式公表単価による試算で、実請求ではない**。実行/ネットワーク/インデックス容量は未実測。USD→円は仮定150円、税感度10%（USD×165）で、Googleの実JPY SKU・月間換算/請求税とは区別する。既存CF費用C0は不明で、実総額は `C0＋以下の追加Δ`。無料枠の共有残量やCF新bindingの契約適用条件も未確認。

| 確認段階 | 今回の結果 |
|---|---|
| 公式料金 | 公開HTML内の**Tokyo (asia-northeast1)**に対応する表を選別。米国初期選択の値を東京と呼んでいない |
| 認証構成 | Cloudflareにprivate Cloud Run向け公式federated bindingが存在。ローカルWrangler4.176.0のschemaにもtarget_url等あり |
| 教師形式 | Windowsの5family×24境界でJSON分割→互換SQLite再生成→既存S14-A再実行/S14-C読取を確認 |
| 未確認 | 東京実行、Linux双方向指紋、実IAM連携、Cloud SDK/transaction/再起動/競合、実料金、スマホ実機 |

## 1. 東京の公表単価

Cloud Runの[公式地域一覧](https://docs.cloud.google.com/run/docs/locations)で東京はTier 1。公開料金ページの地域別埋込表を読み、通常オンデマンド値を抽出した。生HTMLは一時領域、選別値・URL・取得HTML hashだけを[S14_CLOUD_RUN_TOKYO_PRICES.json](../benchmarks/S14_CLOUD_RUN_TOKYO_PRICES.json)へ保存する。

| サービス/項目 | 東京USD単価 | 無料枠/補足 |
|---|---:|---|
| Run request-based CPU | $0.000024/vCPU-s | 月180,000vCPU-s相当のTier 1支出割引 |
| Run RAM | $0.0000025/GiB-s | 月360,000GiB-s相当 |
| Run requests | $0.40/100万 | 月200万、billing accountで共有 |
| Firestore read/write/delete | $0.038 / $0.115 / $0.013、各10万doc | 1無料DB/project、日50k/20k/20k。retry/index読み取りも確認 |
| Firestore live storage | $0.115/GiB-month | 無料1GiB、metadata/indexも対象 |
| Firestore PITR | $0.195/GiB-month | 無料枠なし |
| Firestore backup / restore | $0.038/GiB-month / $0.256/GiB復元 | 無料枠なし、restoreは必要時の別費用 |
| GCS Standard、flat namespace | $0.023/GiB-month | **東京に米国限定5GB保存無料枠を適用しない** |
| GCS Class A / B | $0.005 / $0.0004、各1,000操作 | 東京ではUS限定操作無料枠も引かない |
| 外向き通信 | $0.12/GiBを費用感度に採用 | Cloudflareの出口/宛先/routeで変わる。US通信無料枠は引かない |
| Artifact Registry | 約$0.10/GiB-month | account合計0.5GiB無料、旧releaseも保持 |

出典：[Run](https://cloud.google.com/run/pricing)、[Firestore](https://cloud.google.com/firestore/pricing)、[GCS](https://cloud.google.com/storage/pricing)、[network](https://cloud.google.com/vpc/network-pricing)、[Registry](https://cloud.google.com/artifact-registry/pricing)。Firestoreは**月額表**を抽出し、隣のhourly単価と混ぜない。CPU常時割当/Jobsの$0.000018やCUDは今回のサービス計算へ使わない。

### 初期構成・料金仮定

- Run：1vCPU/1GiB、request-based、min0、concurrency1、max1、startup CPU boost無効。CPU pool/Coaching/大量対戦なし。1要求1判断境界で応答後CPUに処理を残さない。
- 1戦600 HTTP要求（300commit＋300表示等）、通常1秒/要求。3 cold start/戦×10秒を起動/終了の予算として追加。起動回数/秒数も実測ではない。
- Firestore：1戦1,200read/900write、live容量をindex/receipt込み4MiB/戦＋control0.1GiBと仮定。均等利用なら10戦/日でも無料日次枠内。偏ったburst/retryは別。
- teacher容量S=10/20/30MB/戦。immutable wire events、SQLite、Replay、別backup、7日soft-deleteを含め、GCS課金容量を `0.25GiB＋4.5×N×S×10^6/2^30` と置く。圧縮割引は使わない。
- GCS操作は1戦Class A300/B600、通信は観測/再送9MiB＋teacher/Replay1.3Sを全量課金。東京Run↔同一地域サービスの通信とインターネット出口を分け、proxyで二重に同じ出口を加算しない。
- Firestore PITR有効＋日次backup7世代を料金に含める。backup全世代を月末live容量で保持する保守的計算。GCSの別privateコピーとPC取込も前提。
- image旧/新合計1GiB（実サイズ未確認）。build8分/月・通常ログ0.25GiB/月は該当無料枠内の場合0。Cloud SQL/LB/NAT/独自domain/custom KMS/scan/有料CFを必須にしない。

GCSの4.5倍は、イベント/原本/Replay計約2.3倍、別コピー約1.3倍、計3.6倍にsoft-delete7日等の余裕を加えた予算。実形式の圧縮率・世代数・cleanup承認遅れで変わる。30日保持は**同期検証・backup・明示整理承認がある場合**の計算条件で、自動削除仕様ではない。未同期を消してこの料金へ合わせない。

### 追加月額・年間

各セルは円感度/月。既存CF料金C0別、追加CF課金なし、共有枠に余裕があり、上記仮定を満たす場合。

| 戦/日（月） | teacher10MB/戦 | 20MB/戦 | 30MB/戦 | 20MB時の年間感度 |
|---|---:|---:|---:|---:|
| 1（30） | 52円 | **63円** | 75円 | 約762円 |
| 3（90） | 121円 | **157円** | 193円 | 約1,882円 |
| 5（150） | 190円 | **250円** | 310円 | 約3,002円 |
| 10（300） | 405円 | **524円** | 644円 | 約6,292円 |

標準90戦/20MBのUSD内訳：Run0、Firestore live/operations0、PITR約0.088、7backup約0.120、GCS保持約0.179、GCS操作約0.157、通信約0.356、Registry0.05、計約$0.9505/月。無料枠だけを足して0円と呼んでいない。

| 条件変更、teacher20MB | 3戦/日 | 5戦/日 | 10戦/日 |
|---|---:|---:|---:|
| 通常1秒/要求 | 157円 | 250円 | 524円 |
| 3秒/要求 | 157円 | 624円 | 2,028円 |
| 5秒/要求 | 524円 | 1,376円 | 3,602円 |
| モデル内の無料枠を引けない場合 | 約476円 | 約756円 | 約1,457円 |
| CF Paidの追加$5が必要な場合（通常へ加算） | 約982円 | 約1,075円 | 約1,349円 |

追加Paidを必要とするか/現planに含むかは確認待ちで、勝手に昇格しない。円150→170なら上記費用は170/150倍。1GBから2GBにする、min1、CPU常時割当、多数cold start、全原本の毎操作export/検証等でも増える。**現時点で月1,000円を上限保証できない**が、東京で低頻度運用を検証する価値は十分ある。

[計算スクリプト](../benchmarks/s14_cloud_run_tokyo_cost.py)・[全12ケース/感度JSON](../benchmarks/S14_CLOUD_RUN_TOKYO_COST.json)。年間は同条件12ヶ月で、料金据置/保持量一定を保証しない。初回build/image/必要時restore、source archive取得、実JPY請求は別確認。build無料枠は対象machine/default pool限定であり永久保証しない。[Build](https://cloud.google.com/build/pricing)・[Logging](https://cloud.google.com/products/observability/pricing)・[Secret Manager](https://cloud.google.com/secret-manager/pricing)。長期SA鍵を置かない構成なら新規secret versionは必須ではない。

### 費用制御

専用GCP projectで課金を分離し、serverless min0/max1、DB/object上限、ownerごとの要求頻度、no endless polling、原本を含まないlog、image世代管理を行う案。max1は料金の絶対上限や排他lockではなく、revision切替/一時的増設を考えてDBのCASを残す。

Cloud Runの[spend cap案内](https://docs.cloud.google.com/run/docs/configuring/billing-settings)と[Billing budget](https://docs.cloud.google.com/billing/docs/how-to/budgets)を確認した。通知だけのbudgetと実停止cap、Run以外のGCS/Firestore/Registry費用を区別する。停止しても未同期dataを保持。最終見積が1,000円を超える場合は処理/保持条件をレビューし、無断で安全条件を削らない。

## 2. 既存Access＋非公開Cloud Runの認証

```mermaid
flowchart LR
  Phone[スマホ] --> Access[既存Access / 本人JWT U]
  Access --> Worker[既存Worker / U検証・同一Origin]
  Worker --> Binding[公式GCP federated binding]
  Binding --> WIF[Cloudflare workload OIDC / Google STS]
  WIF --> ID[専用caller SA / Google ID token G]
  ID --> Run[東京Cloud Run / IAM Invoker必須]
  Worker -. Authorizationで元のU .-> Run
  Run --> App[既存Access U再検証 / owner認可]
  App --> DB[(専用Firestore / private GCS)]
```

**推奨はCloudflareの `federated_credentials`＋`provider:gcp`＋`service_account`＋`target_url`。** 公式にprivate Cloud Run対応があり、長期JSON秘密鍵をWorkerへ置かずGoogle ID tokenをサービスごとに取得する。[Cloudflare公式Cloud Run節](https://developers.cloudflare.com/workers/configuration/federated-credentials/google-cloud/#call-a-private-cloud-run-service)。ローカルWrangler schemaにも同項目があるが、デプロイ/実IAM交換は未確認。新機能の契約条件/運用成熟度は試験時に確認する。

| 認証対象 | トークンと検証 | 権限 |
|---|---|---|
| 本人 | **U：既存Access JWT**。現在のissuer/audience/許可最大2名/時刻/subを既存Workerで検証。Cloud Runアプリも確立済みJWTライブラリで同じissuer/aud/本人を検証 | `owner=(iss,sub)` のgameのみ。UはGoogle Invokerの代用ではない |
| Workerのworkload | Cloudflareが署名するissuer `/accounts/<ID>/federated`、subject `worker:<ID>`、`execution=deployed`をGoogle WIFに固定 | 指定caller SAの `roles/iam.workloadIdentityUser`。wildcardでPreviewを許可しない |
| Run呼出 | **G：Google発行ID token**、audは確定したrun.appサービスURL。bindingが `X-Serverless-Authorization`へ設定 | caller SAに当該Runだけ `roles/run.invoker`。`allUsers`なし |
| サービス内部 | Run専用runtime SA、Google client libraries/ADCでFirestore/GCSへアクセス | 専用project/DB/bucketへ必要最小限。caller SAと別にする |

Google APIのOAuth access token、Cloudflare workload OIDC、本人Access U、Run用ID Gは別物。bindingはGを55分cacheし、Runがその署名を除いてcontainerへ渡す仕様であり、アプリはGを本人識別に使わない。Uは自前の `Authorization`へ明示設定できる。ブラウザーから来た `Authorization`/owner/`X-Serverless-Authorization`をそのまま転送せず、Workerで検証済みUを取り直して設定する。CookieやGoogle tokenをブラウザーへ返さない。

`target_url`はserviceの確定URL（path/query/tag/custom audienceなし）へ固定し、任意originへproxyしない。custom domain/tag URLはこのbindingの対象外なので最初は使わない。既存workers.devとrun.appで**新規domain/Tunnel/LBは不要**。[GoogleのID token規約](https://docs.cloud.google.com/run/docs/authenticating/service-to-service)。CF User AccessのaudとGoogle Runのaudを混同しない。

外部Workerから到達するには通常Runのnetwork ingressを`all`にするが、これは匿名許可ではない。**IAM authentication required＋限定Invoker**を維持する。`internal`ではCloudflareをGoogle内部callerと認識しない。[ingress](https://docs.cloud.google.com/run/docs/securing/ingress)。匿名run.app直アクセス/Google tokenなし/owner違いは拒否。既存Access許可/TTLは変更しない。

GCPのWIF pool/provider/caller SA/必要role/Runを新設する設計であり、今回作成しない。既存のAccess end-user JWT自体をWIF credentialとして汎用交換する案は採らない。CF workload identityを固定する。[WIF](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-other-providers)。

代替は公式`oidc_tokens`を専用gatewayでWIF→generateIdTokenへ交換する方式だが、tokenがgateway内へ入るため認証実装/保持/refreshが増える。通常bindingが使えない時だけ再レビュー。長期SA鍵、匿名Run＋共通API keyへの無断fallbackはしない。

## 3. 教師データの互換性と永続化

### serverlessに合わせた正本

Runのlocal FSはメモリ上の一時領域で、停止後に残らない。[runtime規約](https://docs.cloud.google.com/run/docs/container-contract)。GCS FUSE上のSQLiteをローカルdisk同等の正本にせず、次のAdapter案にする。

1. 凍結checkpointから、既存Python engine/AI/Replayの規約で次の1判断を計算する。original metadata/IDs/UTC/timingを一度生成し、再送では保存済みを使う。
2. before/after/private trace/許可観測/合法手/選択/結果/Replay差分/教師row等の**immutable commit候補**をGCSへ保存し、generation/hashを得る。1MiBを超えるprefix等はobject/chunk参照へ置く。上書きはcreate-only preconditionで拒否。
3. Firestore transactionでowner/expected revision/request ID/payload hashを照合し、checkpointまたはpointer・履歴ref・教師outbox・冪等replyを**まとめて公開commit**する。既に成功したIDは既保存reply、ID異内容/旧revisionは409。
4. GCS成功・Firestore失敗の候補objectは未採用として教師件数に含めない。DB成功後ACK前の切断はrequest receiptから復帰。Cloud Runが複数instanceになっても同じDB制約が作用する。
5. materializerは採用済みcommitだけから、既存S14-A互換SQLiteを新規一時生成し、既存verify後に終了gameのexport objectを確定する。pendingを保持し、未生成を保存完了と表示しない。

FirestoreとGCSを単一分散transactionと称さず、**immutable payloadを先に保存し、DB transactionのpointer公開を適用の境界にする**。[Firestore再試行](https://docs.cloud.google.com/firestore/native/docs/manage-data/transactions)・[GCS precondition](https://docs.cloud.google.com/storage/docs/request-preconditions)。transaction callbackが複数回走るため、その中でUUID生成/外部object書込/実session変更をしない。copy/receiptを含むexactly-once相当は実装・故障試験で実証する。

### 今回の形式検証

[隔離probe](../benchmarks/s14_cloud_run_compat_probe.py)で5family×24＝**120合成判断**を確認した。seed6044442〜6044446は機能専用で、新独立へ流用しない。A/Cはhistory上の版ラベルのみでAI性能評価ではない。

- UTF-8 JSONを256KiBへ分割しbase64 transport→復元。metadata/decision payload/hash/ID/review順序を保持して新しいSQLiteへmaterialize。
- 既存 `TeachingStore.verify()` のSQLite/FK/許可観測/合法手/行動再実行が全120件成功、Replay復元のstate hash一致。
- cloud consent scopeというmetadata値と、webでは未測定のthinking_msをNoneにしたrowを既存readerで読めることを確認。用途同意未指定は学習適格0、撤回後は収集対象0、原本読取不変。
- 論理的row/payloadは一致しても、再生成SQLiteのpage byte/hashは旧fileと同じとは限らない。新exportのfile hashを付け、元game/decision IDと論理signatureを別に照合する。

[機械結果](../benchmarks/S14_CLOUD_RUN_COMPAT.json)。これは**Windowsローカルの形式検証**で、Firestore SDK/実GCS/Cloud Run/Linux/HTTP認証/競合/再起動の合格証ではない。試作probeのreview列数誤りは一時コード内で修正し、最終形式を再検証した。旧コード・原本は変更していない。

### 同意・時刻・非公開の残ゲート

現在の `HumanRecorder.start()` は `consent_scope=local_capture_and_explicit_observation_export` を生成する。**その同意をクラウド保存同意へ読み替えない**。将来の開始UIで、東京保存/外部backup/PC取込/保持・削除/本人対象を提示し明示同意を得る。クラウドscopeの値を既存readerが受理することは、本人の同意や学習許可があることを意味しない。新Adapterでscope/provenanceを持ち、既存records.py/ゲートを無断変更しない。

rowのsourceは実際に人間がSimulatorを操作した時だけ`simulator_human`。入力方式`live_simulator`を維持する場合もouter envelopeへweb/cloud経路を記録し、AIの操作/過去Replay再生を人間教師化しない。S14-C用途同意は別manifestのまま。Coaching初期無効、既存の同group支援台帳・撤回情報を取込時に照合する。

ブラウザーとserverのmonotonic時計は比較できない。server受信UTCをselected_atとして定義し、本人が考えた時間を推定しない。thinking_ms=None、timing_scope=unmeasured_web_boundary、missingを保存する案。実timestamp/収集期間の分割を捏造しない。client時刻を付ける場合も参考値に分離する。

原本は双方の秘密stateを含み、**終了/再開不能の放棄gameだけ本人が明示export**。中断gameから原本を見て再開する経路は拒否する。GCSはprivate/Uniform bucket-level access/Public Access Prevention、read/write主体を分離し、任意object一覧をブラウザーへ公開しない。[GCS保護](https://docs.cloud.google.com/storage/docs/public-access-prevention)。初期は既存Access経由の認証済みstream downloadとし、期限付きURLでも本人認可が代替されないことに注意する。

LinuxではPython/依存版と**source生byte**をWindowsと合わせる。AI94・効果/collector hashが改行だけで変わっても旧ガードを緩めない。固定byte releaseを配置し、Windows→Linux→WindowsのReplay/教師相互監査をM2の必須条件にする。

## 4. 保全・M2へ進むための条件

Firestore PITRは最大7日・分単位の過去状態、日次backupは独立したpoint-in-time copyで別課金。GCSは既定soft-delete7日の保持料金も考慮。[PITR](https://docs.cloud.google.com/firestore/native/docs/pitr)・[backup](https://docs.cloud.google.com/firestore/native/docs/backups)・[soft-delete](https://docs.cloud.google.com/storage/docs/soft-delete)。新規bucket/projectを作る前に保持/撤回時の削除可能性を確認し、immutableは勝手な永久保持の意味にしない。

PITR/日次backupだけで「最後のACKまで復元できる」とはしない。live DBのpersistent commitがRun再起動の復帰正本。DB誤削除/region災害は別の復旧試験で、committed object/receipt、backup時点以後の追補、同意/支援台帳、recipe/releaseを使う。GCS先行書込の未採用候補を誤って復活させない。Cloud Run再起動での判断欠落0と、広域災害のRPO/RTOは分けて報告する。M1のRPO1h/RTO2hは未達成の設計目標。

Cloud Run版の全体工数はM1Bの**72〜108h**を暫定維持。次のM2-AではAPI実装より先に、Linux byte互換、公式federated bindingのstaging実証、GCS/Firestore公開commit方式、長期fixtureと処理時間を受入条件へ固定する。一般M2承認がないので、今回spikeやAPIを開始していない。

| 承認/検証点 | 必要な具体物 |
|---|---|
| M2-A開始 | Cloud Run本命のscope、変更候補、故障matrix、旧AI/DB/認証不変、Linux検証手段。新規WSL/Docker導入も別承認 |
| 無料資源/課金開始 | 専用GCP project/billing、CF新binding、IAM role一覧、東京サービス/backup/保持、料金上限/通知とstopの範囲を示す。無料でも無断作成しない |
| staging配備 | owner違い拒否・IAMなし拒否・Access失効・鍵更新・redirect/任意URL拒否、秘密情報の出力なし。既存本番Accessは触らない |
| 永続化 | GCS前後/Firestore前後/応答喪失/同一request10回/同ID異内容/2端末/複数revision競合。確定判断1回、教師欠落0 |
| 互換/性能 | 5deck×A/Cの固定機能fixture、各種検索/長期Replay、Linux相互監査、cold/warm、最大RAM、1要求の実課金duration。勝率比較とは分ける |
| 同期/復旧 | 同game複数import no-op、異内容隔離、撤回/支援情報、終了export制限、DB/GCS/旧releaseを空環境へ復旧。未同期自動削除なし |
| 料金見直し | 実際のTokyo SKU/JPY請求とusageを照合、CF追加料金/共有枠/保持増加を含む。目標超過時はレビュー |

既存180DB/AI94/過去S14証跡を追加0戦で照合する。今回productionコード変更がないため、403/403回帰を今回再実行したとは報告しない。調査資料・再現集計を通常commit/pushし、M2実装/契約/本番配備はユーザーレビューを待つ。

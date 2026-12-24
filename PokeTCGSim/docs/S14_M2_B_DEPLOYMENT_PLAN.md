> 2026-12-24更新：A2と初期10戦/月・6,000要求は承認済みです。要求・容量・時間枠を実装した最新の[S14-M2-B準備](S14_M2_B_PREPARATION.md)を参照してください。現CFは本人申告Free/0円、原本6GiB/backup8GiB・時間30,000秒が初期設定です。以下はA2当時の未実行計画を履歴として保持します。実資源作成・課金・OS・本番変更は引き続き別承認待ちです。

# S14-M2-B 配備計画（未承認・未実行）

2026-12-24。A2の[検証結果](S14_M2_A2_VALIDATION.md)を前提に、Cloud Run **東京`asia-northeast1`**へ隔離smokeを配備するためのレビュー用計画。以下の操作は**何も実行していない**。資源作成・課金・IAM/本番設定・OS変更は別承認が必要。通常commit/pushは配備承認ではない。

## 承認する単位

推薦は**初期10戦/月の試験構成**。30戦/月への増枠・90戦/月・追加Paid契約は同時承認しない。M2-Bで認めるのは隔離資源・合成fixture・許可本人の認証確認・実backup/復元/故障/容量/費用測定まで。人間教師収集はM3画面、強整合quota、M4 export/importと同意UIの受入後。正式AI・式/重み・カード効果・レシピ・学習・成績の自動登録は対象外。

承認前に具体値を埋めた資源名/project番号/billing account/CF account・Worker ID・既存CF費用C0・税込上限・quota方式・復旧担当を示す。残課題はLinux runtime、実IAM、quota enforcementと実復元であり、A2のfake合格を代用しない。

## 必要な資源と境界

| 資源 | 配置・設定 | 保存するもの |
|---|---|---|
| 専用GCP project | 新設なら別途作成/課金紐付け承認。既存成績・本番projectへ混在させない | play専用のサービスと監査 |
| Cloud Run service 1個 | 東京、request-based、service/revision双方min0/max1、1vCPU/1GiB、concurrency1、timeout60s、startup boost off | リクエスト中の一時状態のみ |
| Firestore Standard 1DB | 東京regional、`ptcg-play`等の専用DB、Web SDKからの直接接続なし | namespace別head/receipt/event参照。将来のbyte予約/停止状態 |
| GCS Standard primary 1bucket | 東京、Uniform bucket-level access＋Public access prevention、public/signed URLなし | private圧縮不変オブジェクト、孤立候補 |
| GCS backup 1bucket | 東京、別operatorだけread/write。runtime SAは権限なし | 検証manifestと増分copy、復旧用source image指紋 |
| Artifact Registry 1repo | 東京、old/new合計1GiBを目安に保持、imageはdigest指定 | byte保持contextから作ったimage |
| SA 2個＋WIF pool/provider | invoker用とruntime用を分離、長期SA JSON鍵なし | 認証主体だけ。資格情報をGitへ保存しない |
| Cloudflare専用binding | 現行productionへ追加していない。既存Access判定後だけ呼ぶ | providerがGoogle ID tokenを処理、本人JWTは別途転送 |
| 強整合admission領域 | 新しい専用D1 quota DB等を候補。既存成績D1を流用しない。資源/料金/方式を別途承認 | 要求数・ゲーム数・予約時間・停止epochのみ。盤面/教師データを置かない |
| PC private backup | 明示した保存先・アクセス権、Git/公開成果物の対象外 | private backup、対応release tar、復元検証記録 |

LB/NAT/Cloud SQL/GPU/常駐VM/公開bucket/有料スキャン/CMEKは作らない案。必要になれば見積と承認をやり直す。Secret ManagerへSA鍵を入れる方式は採らずADC/WIFを使う。サーバーのPLAY設定は既存Access値を読み替えて入力するが、既存設定/許可者/TTLを変更しない。

## 認証の確定仕様

```mermaid
flowchart LR
  U[スマホ・既存Accessログイン] --> W[同一Origin Worker: 既存認証・CSRF]
  W --> Q[強整合admission・停止判定]
  Q --> B[PLAY_CLOUD_RUN target_url binding]
  B --> I[Cloud Run IAM: 専用Invokerのみ]
  I --> A[API: 元Access JWT署名・許可者・owner]
  A --> F[専用Firestore / private GCS]
```

既存WorkerはAccess認証成功後にだけproxyする。本人JWTを`Authorization: Bearer <元のAccess JWT>`へ設定し、クライアントが送ったAuthorization/`X-Serverless-Authorization`/owner/メール等をそのまま信用しない。Cookie・cf認証用Secret・不要なヘッダーはupstreamへ転送しない。固定の`run.app` origin＋明示API pathだけ許し、任意URL proxy/redirect追従を拒否する。状態/応答はno-store、body/盤面/JWTをログへ出さない。未完了gameのprivate Replay/exportを返さない。

Cloudflareの**`target_url`専用モード**はGoogleサービスID tokenを`X-Serverless-Authorization`へ付け、アプリ用Authorizationを保持する。一般Google APIモードではAuthorizationが置換されるので混同しない。poolは`https://oidc.cloudflare.com/accounts/<ACCOUNT_ID>/federated`、provider条件は**固定Worker ID＋`execution=='deployed'`**、SA impersonation＋Cloud RunサービスURLのaudience。scopes/subject/custom audience/tag URLは併用しない。[Cloudflare公式の専用モードとヘッダー仕様](https://developers.cloudflare.com/workers/configuration/federated-credentials/google-cloud/#call-a-private-cloud-run-service)、[Googleのサービス間認証](https://docs.cloud.google.com/run/docs/authenticating/service-to-service)。bindingはBetaのため契約適用/実挙動も配備前に確認する。

Cloud Runは**IAM認証を必須**にし、`allUsers`/`allAuthenticatedUsers`/不要なInvokerを付けない。CloudflareはGCP外から呼ぶのでnetwork ingressは`all`であり、ネットワーク自体をprivateと呼ばない。`run.app` URLへの未認証直アクセスはGoogle IAMで403、サービス認証だけ通っても本人JWTなし/不正ならアプリ401、他ownerのgameは404。これは設計で、実403は未測定。外部へ出したサービスtokenやGoogleトークンをブラウザーへ返さない。

## 最小権限

| 主体 | 付与する範囲 | 付与しないもの |
|---|---|---|
| Cloudflare federated principal | 固定Invoker SAに`roles/iam.workloadIdentityUser` | runtime/backup SAのimpersonation、project Editor/Owner、長期鍵 |
| Invoker SA | 対象Run serviceだけ`roles/run.invoker` | Firestore/GCS/他Runへのアクセス |
| Runtime SA | 専用Firestoreでget/create/update/transaction、primary bucketでobject create/get | object delete/list、backup bucket、IAM/DB作成、成績/Simulation/既存教師DB |
| Backup operator | 対象DBのget/list/backup/export/restoreの必要操作とbackup bucketのcopy/read | 人間用public API経由のprivate export、runtime SAとの共用 |
| Cleanup operator | 承認したnamespace/object generationだけの一時削除権限 | 常設の一括削除、自動age削除 |
| Deployer | Run developer＋runtime SA actAs＋対象Artifact Registry、必要な初回provision権限は一時 | runtimeへのadmin権限常設 |

[Firestore role案](../infra/cloud-run/iam-firestore-runtime.json.example)は`datastore.databases.get`（transaction開始/rollback）、`datastore.entities.get/create/update`。[GCS role案](../infra/cloud-run/iam-gcs-runtime.json.example)は`storage.objects.create/get`だけ。bucket単位・専用database/projectへ絞り、実SDKの必要権限をsmokeで確認し、足りないからとEditorへ広げない。[Firestore公式API権限表](https://docs.cloud.google.com/firestore/native/docs/security/iam)、[GCS公式権限](https://docs.cloud.google.com/storage/docs/access-control/iam-roles)。サーバーSDKはSecurity RulesではなくIAMを使い、ゲームowner分離はAPIで毎回検証する。IAM管理者が読めるprivate backupをrow-levelの秘密とは呼ばない。

## 安全上限：設計値と強制方法

| 項目 | 初期試験案 | 強制する場所/停止時の扱い |
|---|---|---|
| 月のgame/request | **10戦/6,000要求**。拡張候補30戦/20,000要求 | Workerの専用強整合counter。全GET/POST/再送/拒否も数える。自動リセットで未処理分を消さない |
| 速度・日次 | owner30要求/分、global60要求/分、日次1,800要求 | edge limiter＋強整合global枠。POPごとの概算limiterだけを月間上限と呼ばない |
| 同時・実行 | 原則1対戦、Run service/revision max1/min0、concurrency1、1 worker、timeout60s | 再送は同ID、429/503時はbackoff。人間待機中のpoll/loop/常駐なし |
| 消費時間 | 月間60,000課金秒の保守的予約枠を設計 | edgeで要求前に60s相当を予約、完了後の検証済み実時間だけ精算。crash/ACK喪失は予約を保持。cold start/拒否要求/backupも別reserve。運用の金額保証にはしない |
| ゲーム/単位 | 500commit/戦を超える前に停止・再取得維持、JSON body8KiB、展開状態32MiB | 既存8KiB/32MiBは実装済み。commit上限500は公開前追加ゲート |
| 保存総量 | primary **20GiB**、backup **27GiB**、soft-delete等は別枠最大約11GiBの計画 | upload**前**にFirestoreで圧縮byteを予約。失敗/孤立も消費、枠不足ならuploadせず停止。quotaを下げる時も既存データを削除しない |
| Firestore/registry/log | DB0.5GiB、registry1GiB（old/new）、log0.25GiB/月を目安 | index/receipt/backupを計上し監視。admin/privateログの内容は制限、安易な全ログ無効化はしない |
| 金額 | 総1,000円目標、50/80/100%アラート案 | 通知と停止は別。80%または先行指標で新規開始停止を手動/安全なkill switchで行い、既存保存は保持 |

**月間request/時間/byte枠は現在未実装・未配備**。M2-B隔離smokeはoperatorだけに限定し、人間向け開放前の必須ゲートとする。強整合admissionに新D1等が必要ならその資源も承認対象。現在のproduction D1/認証を変更せず、別schema/別DBで実装する。Firestore runtime側のbyte予約と、edge側の転送前request予約は役割が異なる。拒否要求もRunまで到達すれば料金を生み、保存/backup料金は受付停止後も続く。

min0はidleのcompute削減策。max1は金額のhard capではなく、短時間の超過もあり得る。[Googleの最大instance仕様](https://docs.cloud.google.com/run/docs/configuring/max-instances)。[予算アラート](https://docs.cloud.google.com/billing/docs/how-to/budgets)は通常通知で、自動課金停止ではない。別のspend-cap機能が表示されても本構成への適用/超過遅延を未確認のまま頼らない。billing unlinkによる一括破壊的停止は実装/実行しない。

## 総費用の再試算

[機械モデル](../benchmarks/S14_M2_A2_COST.json)と[実測元](../benchmarks/S14_M2_A2_LOCAL_PROBE.json)。同日保存済みの東京単価を用い、料金ページを再確認した：[Run](https://cloud.google.com/run/pricing?hl=en)、[Firestore](https://cloud.google.com/firestore/pricing?hl=en)、[GCS](https://cloud.google.com/storage/pricing?hl=en)、[Artifact Registry](https://cloud.google.com/artifact-registry/pricing)。USDJPY150・税感度10%（×165）は仮定で、実JPY SKU/請求/税/為替ではない。無料枠は共有残量が未確認、専用DBの対象可否も配備前に確認する。

平均3秒/要求、300commit/600request/戦で、10戦/月追加約203円（無料枠あり）〜328円（なし）、30戦/月約567〜864円。**総額はC0＋追加額**で、C0は既存CFの不明費用。10戦側でもC0≤約672円、30戦側ではC0≤約136円が必要（無料枠なし側）。旧157円/90戦モデルは現方式の累積全履歴保存に適用しない。90戦は追加約1,659〜2,472円で設計上限外。

CF Paid新規の$5/月が必要ならさらに約825円で、30戦側追加約1,689円となり目標を満たさない。[CF公式料金](https://developers.cloudflare.com/workers/platform/pricing/)。既存Paidに含まれている/Freeで全必要機能を賄えることを確認するまで追加0円と断定しない。新D1 quotaは既存Free枠内を想定するが、枠/契約を未確認で確約しない。新ドメインは不要、同一origin proxyを使う。

modelは全履歴gzip外挿＋50%余裕、backup1.35倍、soft-delete7日、Firestore PITR/7日backup、registry1GiB、build8分/log0.25GiB、復元1回、全incremental PC backupを$0.12/GiBでdownloadする感度を含む。backupを毎日全量取り直す場合や長いgame/再送/孤立増加はこの枠を超える。保管継続月は蓄積し続けるため、30日で自動的に消える仮定ではない。検証済みPC搬出後の明示整理か、新規停止を選ぶ。backupから全履歴状態をdelta化する最適化は今回は行わない。

60秒の要求が続けば30戦だけでも追加約4,432〜5,350円。**1,000円は現在未証明の目標で、料金保証ではない**。C0/CF契約/無料枠とLinux・東京での平均時間/通信/保存量を入れ直し、目標を超えたら枠/方式をレビューする。AI式・重み・レシピで費用差を隠さない。

## 配備手順：承認後だけ実行

1. **変更前記録**：承認したproject/billing/resource名・税込上限・連絡先を確定。既存Dashboard/D1/Access設定をexport/backupし、hashと復元先を記録。今回のplayは別project/DB/bucketで、既存側にmigrationを当てない。
2. **Linux検証**：既存の承認済みLinux実行場所を確保する。LaptopへWSL/Docker/OS機能が必要なら別承認。`s14_m2a2_release.py`でbyte保持tarを生成し、承認済み固定AI JSON2件とmanifestを同梱。Linux上のpreflightとcompatibility_probeをWindowsの40境界contractと比較する。失敗時に指紋ゲート/AIを変更しない。
3. **image**：新しい空directoryへtarを安全展開し、[Dockerfile](../infra/cloud-run/Dockerfile)で`linux/amd64` build。固定base digestと43wheel hashを照合する。非root起動/1GiB peak/RNG/Replay/終了復元を確認。悪いimageはpushしない。imageとsource tarは対応するhashで保管、`latest`を配備先にしない。
4. **隔離資源**：承認したAPIだけ有効化し、東京Run/Firestore/GCS/Registry、SA/WIFを作る。PITR/backup/soft-delete/権限/予算通知を明示設定。公開invoker/public bucket/SA keyを作らない。設定案は[service template](../infra/cloud-run/service.yaml.example)、[binding fragment](../infra/cloud-run/worker-binding.json.example)で、`REPLACE_*`を残したまま適用しない。
5. **環境**：`PLAY_BACKEND=firestore-gcs`、project/database/private primary bucket、新しい小文字namespace、既存のissuer/audience/allowlist/originだけをPLAYへ入力。`PORT`/`K_SERVICE`はRun側。ADCはruntime SA。sqlite-localはRun上で起動拒否する。既存認証設定値を上書きしない。
6. **IAM確認**：新RunをIAM privateのまま起動。Google認証なし直アクセス403、正しいサービス認証＋本人JWTなし401、期限切れ/署名不正/別aud/許可外401、別owner404、許可2名の本人GET/合法1手のみ成功を確認。bindingのtarget_url/署名検証/worker ID条件/host制限を実測する。実JWTはログ/成果物に残さない。
7. **実保存・故障**：create/human/AI/収集停止の各保存、upload前後・publish前後・応答喪失、stale/CAS競合、同ID10回、quota到達を少数fixtureで試す。head/receipt/event/教師1対1を確認する。大量Simulationや学習を実施しない。CPU1/最大4worker・4096MiB/Below NormalのLaptop制約も維持。
8. **実復旧**：入口maintenance→inflight drain→静止点取得→下記backup/restore drill。両ユーザー・private情報・支援済み扱い・同意・再送が維持されるか検査し、実RPO/RTO/byte/費用を記録。目標RPO1h/RTO2hは未達を隠さず報告する。
9. **終了**：M2-B結果をcommit/pushしてレビューを待つ。既存production Workerのproxy追加やスマホ公開、教師収集開始、30戦への増枠は別ゲート。合格前に入口を開放しない。

ローカル準備コマンド（クラウド操作ではない）：

```powershell
python PokeTCGSim/benchmarks/s14_m2a2_release.py <new-context.tar>
```

承認済みLinuxでのみ、空contextへ展開した後の操作例：

```sh
PYTHONPATH=PokeTCGSim/src python PokeTCGSim/infra/cloud-run/preflight.py
PYTHONPATH=PokeTCGSim/src python PokeTCGSim/infra/cloud-run/compatibility_probe.py
docker build --platform linux/amd64 -f PokeTCGSim/infra/cloud-run/Dockerfile -t LOCAL_REVIEW_IMAGE .
```

これらも今回未実行。Cloud Runへ反映するコマンドは完成済みservice YAMLに対する`gcloud run services replace ... --project ... --region asia-northeast1`等になるが、実名とIAM policyをレビューし、別承認後に限る。CLI導入/認証/資源作成/自動CI配備は設定していない。

## Backup・復旧・孤立候補

**backup**：入口をmaintenanceにし、全inflightを完了/timeoutさせ、再送も含む書込みを止める。特定namespaceのgames/requests/全eventsを読み、参照されるblobのbytes/hash/encoding/generationをmanifest化。参照GCSをbackup bucketへincremental create-only copyし、各hashと全graphを検査する。metadataもimmutableに保存。PCへのprivate増分backupを取得し、対応image/source/lock指紋と結び付ける。大きいbackupはstream/chunkで処理し、A2のメモリーfixture helperを20GiB一括処理に使わない。Firestore PITR/日次backupとGCSだけの取得時刻を勝手に混ぜない。

**復旧**：壊れたnamespaceを上書きしない。新namespaceへ参照blobを先にcreate-only copyし、hash一致後にmetadata/receipt/event/headを復元する。未公開destinationは入口から隔離したまま検査し、欠落/破損/履歴gapなら破棄せず隔離保持。既存releaseと合うimageでGET/合法手/再送/owner/教師Replayを確認し、管理者が設定を切り替える。D1等のadmission枠も別snapshotから復旧し、月枠を0へ戻して二重消費を隠さない。A2のrestore_planは計画を生成するだけで、実復旧executorはM2-Bの残ゲート。

**孤立**：uploadは成功したがpublishされなかった候補を想定する。静止点で全head/receipt/event参照とgeneration付きinventoryを突合し、未参照をholdする。24h等の猶予・実SDK timeout/再試行の上限・backup検証・再突合・個別承認を満たした候補だけ、generation一致でcleanup operatorが削除する。runtimeにdelete権限を与えず、cleanupで月間byte枠を戻すのは実削除確認後だけ。bucket全体やcandidate prefixへのage lifecycle設定は禁止。

**rollback**：入口停止→静止点/backup→直前の対応image digestとnamespaceへ切替→契約/Replay/owner/receipt検査→少数smoke→再開。new/old両imageが異なる保存schemaを読むなら、単にtrafficを戻さず対応backupへ復旧する。M2-Aはgzip非対応なのでA2データをそのまま渡せない。最初の配備に旧cloud revisionがない場合は入口を停止したまま修正を待つ。main merge・Git tag・正式AI昇格は不要。

## レビュー時の承認事項

- A2成果と「Linux/実IAM/復旧/全体費用は未証明」の扱い。
- 既存CF費用C0・契約/無料枠、初期10戦/6,000要求/月、総1,000円目標、アラートと停止責任者。
- 専用project/課金紐付け・東京Run/Firestore/GCS/Registry・SA/WIF・必要なquota領域の**具体的な資源作成**。
- 承認済みLinux場所と、必要なら別途OS/Docker導入。
- 隔離CF gateway/bindingへの変更範囲。本番Access/既存production Workerは無断変更しない。
- 実backup/復元/少数故障試験の実行。未同期/未検証データを削除せず、採用や教師収集開始は再レビューすること。

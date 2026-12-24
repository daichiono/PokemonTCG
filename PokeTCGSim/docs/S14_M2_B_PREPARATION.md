# S14-M2-B準備：初期10戦/月・6,000要求と保存容量の強制

2026-12-24。ユーザーがA2と初期10戦/月・6,000要求を承認したため、**未配備の上限制御を実装してローカル検証**した。クラウド資源作成・課金・本番設定・OS変更は別承認待ち。既存正式AI A/条件付きC、式/重み/カード効果r5、登録レシピ、Access/Worker/実カード・Simulation・教師の既存保存先は変更していない。学習・追加強さ評価は0。

## 実装した強制上限

| 範囲 | 上限 | 実装/到達時 |
|---|---:|---|
| 全owner合計要求 | **UTC月6,000** | edgeの専用D1とAPIのFirestore transactionで二重に制限。転送前拒否/429、GET/POST/再送/認証拒否等も枠を消費 |
| 全owner合計game作成予約 | **UTC月10件** | upload前にFirestoreで要求キー単位予約。失敗しても枠を保持。同IDの同月再送はgame枠を重複消費しない |
| 原本GCS upload予約 | **全期間6GiB** | gzip後の実bytesをupload前に加算。超過507、実uploadを起動しない |
| private backup upload予約 | **全期間8GiB** | operator用budgeted upload helperで加算。runtimeにbackup bucket権限を与えない |
| private外向きdownload予約 | **UTC月8GiB** | operator用download helper。既知サイズ＋1byteを転送前予約、range/hash検査、32MiB以下のchunk |
| 処理時間予約 | **UTC月30,000秒** | 要求前60秒予約、確定応答後に経過時間＋1秒へ一度だけ精算。応答喪失/失敗不明/精算失敗は60秒分を保持 |
| 対戦更新 | **500commit/戦** | 超過429。保存済みゲームを削除/再実行しない |
| HTTP | 要求8KiB・応答1MiB・upstream timeout60秒 | gatewayで制限。APIは展開状態32MiBを維持 |

30,000秒はA2の設計案60,000秒から初期運用用に抑えた。平均3秒/要求なら精算余裕込み24,000秒/6,000要求を想定するが、遅い処理・cold start・失敗が多ければ**10戦/6,000要求へ達する前に停止**する。10戦は保証試合数ではなく上限。原本6/backup8GiBも、A2で提案した20/27GiBから初期用に下げた。必要時に無断で枠を広げない。

保存容量は**月替り・process再起動・game namespace切替でリセットしない**。新月のrequest/game/time/downloadだけ新しいcounterを使い、旧月の精算は旧月へ戻す。時計の月後退は拒否する。未公表のgame作成予約は月を跨ぐと409で拒否し、前月予約の持越しで新月に10件を超えない。公表済み要求は既存receiptから元の結果を返す。

## 構成と初期化

[gateway](../infra/cloud-run/play-gateway.mjs)は**既存Workerへまだmountしていないmodule**。専用`PLAY_QUOTA`の[SQL](../infra/cloud-run/quota/0001_play_quota.sql)を利用し、単一INSERTのSQLite trigger/条件UPDATEで月間counterと要求leaseを原子的に更新する。D1 `batch`に条件不成立のUPDATEを並べただけで成功扱いする実装ではない。SQLは既存Dashboard migrationsへ置かず、既存`DB`とは別binding。初期SQLのenabledは0、`PLAY_PROXY_ENABLED`も既定disabled。不足設定・DB障害・不明な書込み結果では転送しない。[binding案](../infra/cloud-run/worker-quota-binding.json.example)はplaceholderを含む未適用fragment。

gatewayは未認証や不正Origin等を枠に数え、既存`auth.mjs`のAccess認証・同一Origin JSON判定を**読取り利用**する。既存authソース/許可者/TTL/local認証は変更しない。gateway自身はAccess modeだけを受け付け、local fallbackを提供しない。元の本人JWTだけをAuthorizationへ再構成し、ブラウザーCookie/owner/偽サービス認証ヘッダーを転送しない。固定run.app origin/許可API pathに限定し、redirectを拒否、service header/cookieを応答へ返さない。全失敗を含む要求を数えるため、外部の不正アクセスで枠が消費される可用性上のtradeoffはある。

[FirestoreBudget](../src/poketcgsim/server/budget.py)は、DB内の固定`play_controls/initial-10-v1`を全game namespaceで共有する。Cloud Runの既存entry pointでは必ずこのBudgetをCloudStoreに付ける。API middlewareは認証前に要求を予約する（container healthzだけ除外）。ゲームとblobの上限はCloudStore側もupload前に確認し、edgeを経由した要求だけに依存しない。raw状態/teacher eventの生成後に上限へ達しても、既存保存状態は変更されない。capacity満杯でもrequest/time枠が残るGETは成功する。

controlが欠けた/disabled/初回inventory未確認/policy hash不一致/値が壊れた状態では503。**controlを自動作成・再初期化・削除・増枠するAPIはない**。[disabled control案](../infra/cloud-run/budget-control.disabled.json.example)は別承認後の初期化用で、現時点はどこへも書いていない。新規の空DB/bucketをinventory照合した後だけ初回値0を有効化する。既存/復元先が非空なら0で始めず、参照・孤立・lease・byteの高い側へreconcileする。DB/namespace切替やbackup復元で枠を再び使えるようにしない。

GCSへのuploadは予約後create-onlyで行い、upload前後の失敗・ACK喪失・transaction競合・孤立分も予約を返さない。公表済み同ID再送はblobを追加しない。同時要求で候補が複数できた場合は未参照候補も容量に数える。容量を自動回収する削除処理はなく、backup検証・inventory・明示承認・generation一致で削除した後の別reconciliationが必要。soft-delete中のbytesも保持量に含め、期限満了と実inventory確認まで容量を返却しない。空き枠がなくても既存DB/teacher/Replayを削除しない。

operator backup/downloadも新helperを通す。GCS管理者がconsole/gcloudで直接upload/downloadする操作や、別project/DBへ勝手に新controlを作る操作を制限する**GCPネイティブ課金capではない**。そのような運用は今回の承認構成に含めない。Firestore/Registry/logの実bytesは計測・運用制約を要し、GCS予約と同じ物理容量hard capがあるとは報告しない。

## 月額1,000円の確認

ユーザーから **「Freeで、現状ゼロ円」**と回答を受け、既存Cloudflare費用C0=0円を入力した。これは本人申告で、請求書/APIによる照合ではない。新規Paidへの変更は行わず、[Workers Free](https://developers.cloudflare.com/workers/platform/pricing/)・[D1 Free](https://developers.cloudflare.com/d1/platform/pricing/)内の構成を前提とする。専用D1の使用は月6,000要求程度で、SQLの書込みやindex分を含めても通常想定はFree枠内。共有利用量・作成可能DB数・Free CPU10msへの適合は実配備前に確認する。Free枠超過時は失敗させ、Paidへ自動変更しない。

[料金機械結果](../benchmarks/S14_M2_B_COST.json)は既存同日東京単価・1USD150円＋税感度10%を使う。10戦/6,000要求・平均3秒/要求、全履歴gzipのA2外挿、backup/soft delete/PC搬出/Firestore/PITR/7backup/registry/build/log/復元に、今回のlease処理を追加：

| ケース | 既存CF込み月額試算 |
|---|---:|
| GCP共有無料枠あり | **約203円** |
| GCP無料枠を使えない場合 | **約334円** |
| 保存枠満量、30,000処理秒＋全6,000要求にcold start各10秒、応答各1MiB、private download8GiB、metadata等の多めの運用仮定 | **約931円** |

**記載した構成・料金仮定なら1,000円以内のモデル**になる。931円は実測の最悪値や請求保証ではない。cold start各10秒、metadata0.5GiB、250k read/write、registry1GiB、build8分/log0.25GiB、復旧回数などは計画上のreserveで、実GCP動作や共有枠をまだ測っていない。為替/税/SKU、未承認の追加build/copy/復元、IAM設定不備による直アクセス、管理者によるquota bypass等で超過し得る。予算アラートを自動課金停止とは扱わない。

[CloudflareのCloud Run用binding](https://developers.cloudflare.com/workers/configuration/federated-credentials/google-cloud/#call-a-private-cloud-run-service)は公式に機能/ヘッダーが記載されているが、公開資料だけでは**Freeでの利用資格と追加料金を明示確認できなかった**。アカウントでFree適用を確認することを配備前の停止ゲートに残す。Paid $5/月が必要なら通常保守側が**約1,159円**となるため、**本構成は不採用として停止し、昇格・契約・代替認証への無断変更をしない**。今回、plugin-managementで連携の有無も確認したが請求を読める接続はなく、本人へ金額を確認した。新規plugin接続/権限変更はしていない。

## テストと確度

- 新Python13件：6,000境界、永続counter/再起動、時間不明時の保持/二重精算防止、月替りと時計後退、10game/重複/月跨ぎ、同時最終slot、原本6GiB/backup8GiB境界、upload前拒否、upload失敗後の予約保持、download枠、capacity満杯時のGET/保存状態保持。
- 新Node6件：**実SQLiteで6,000回の予約SQL**、6,001拒否、最後の枠の競合、disabled/DB不明時の転送拒否、未認証/不正Origin等の計数、未応答予約保持、ヘッダー除去、正しいJSON転送・サイズ超過。D1本体ではなくNode SQLiteのSQL実行。gatewayの正常転送試験は認証stubを使い、既存認証の回帰は既存25テスト側で維持。
- Firestore/GCSの強制処理はSDK契約fakeを使う模擬検証。実サービスのtransaction/競合/latency・実IAM・実cold start・実請求・Linux build/run・スマホは未確認。既存全体回帰/不変照合の最終件数と指紋は[準備機械結果](../benchmarks/S14_M2_B_PREPARATION_RESULTS.json)を正本とする。

本予算の最終化で処理時間枠を30,000秒/精算余裕1秒へ下げたため、初期60,000秒案での全体438件成功に加え、最終設定でも全体回帰を行う。古いA2成果や初期案の結果を最終実装の結果として上書きしない。

## 配備までの残ゲート

1. Freeアカウントでfederated Cloud Run bindingと追加D1を使えること、既存共有枠を確認。Paid必須なら停止。
2. 新project/課金紐付け/東京Run・Firestore/GCS/Registry・SA/WIF・専用quota D1の具体値と費用を提示し、**資源作成・課金を別途承認**してもらう。
3. Linux byte保持contextでA2契約、Budget/Gatewayの実サービス境界、min0/max1/concurrency1、実IAM403/401/owner404、異常停止とcontrol/lease/receipt/教師の復元を少数fixtureで受入する。OS導入が要る場合も別承認。
4. enabled/control/入口の有効化はinventory後に明示操作。既存production Workerへのmount・binding追加は別承認。今回はproxy module/SQL/templateだけで公開反映していない。
5. M3画面・M4教師export/import・同意UIと復元の受入後に人間収集を開始する。main/タグ/正式昇格/AI変更/学習は行わない。

ローカル再現（既存Python3.12と隔離server依存のPYTHONPATHを使用）：

```powershell
python -m unittest discover -s PokeTCGSim/tests -p test_budget.py -v
node --test tests/play-quota.test.mjs
python PokeTCGSim/benchmarks/s14_m2b_cost.py
python PokeTCGSim/benchmarks/s14_m2b_acceptance.py
```

SQLを本番/既存D1へ適用するコマンド、controlのremote作成、有料機能の有効化、gcloud/docker/WSL導入、配備コマンドは今回実行していない。機能seed6044742は独立強さ評価へ流用しない。

# S14-M1B 改訂MVP・実装工程案

2026-12-24。**調査・設計のみ**。M1合格、M1B成果をレビューするための計画であり、M2以降の実装/契約/リソース作成/本番変更は開始していない。[実現性](S14_M1B_LOW_COST_FEASIBILITY.md)、[費用・保持](S14_M1B_COST_COMPARISON.md)。M1の詳細API/安全設計は簡素化後も根拠として保持する。

## 推奨構成と承認分岐

```mermaid
flowchart TB
  Phone[スマホ文字カードUI] --> Access[既存Access / 許可2名・既存TTL]
  Access --> Worker[既存Dashboard Worker / owner検証]
  Worker --> VPC[VPC Service binding / Beta・domain不要]
  VPC --> Tunnel[VPS cloudflared / outbound QUIC]
  Tunnel --> API[単一FastAPI/Uvicornプロセス / core A・C]
  API --> DB[(専用play.sqlite / state・history・request・teacher outbox)]
  DB --> Teacher[冪等materializer / ゲーム単位の互換教師SQLite]
  DB --> Backup[整合backup / immutable game archive]
  Teacher --> Backup
  Backup --> R2[private外部保管 / 暗号化・枠管理]
  Teacher --> Export[終了済み本人gameだけ明示export]
  Export --> PC[PCでS14-A/C監査・重複検査・backup]
```

標準案BはKAGOYA NVMe 2GB/200GB、日額/月額上限770円。1GB/100GB月550円は測定後に選べる代替。Ubuntu Server＋固定CPython＋venv/systemdを最小案にし、M1のコンテナー2CPU poolを必須にしない。byte保存release/依存lock/非root/読取専用code/専用data・旧release保持は継続する。Laptopは接続先にしない。

VPC Serviceは特定host:portだけへ権限を絞る。広いVPC Network bindingや任意URL proxyは不要。cloudflaredの対象APIをloopbackに限定し、外向きUDP7844/QUICが使えることを確認。[公式](https://developers.cloudflare.com/workers-vpc/configuration/tunnel/)。ベータの受入/料金変更に同意しない場合は、所有zone＋公開Tunnel＋内部Accessへ切り替える。その場合の更新費例を料金表へ加算し、勝手にdomain/Secretを作成しない。

Cloudflareの一般的なproduction推奨はconnectorを**2台・各4GB/4core**。[公式基準](https://developers.cloudflare.com/workers-vpc/configuration/tunnel/hardware-requirements/)。今回の1〜2GB/単一hostは、その推奨構成を満たすと称するものではない。個人1対戦向けの低負荷試験案で、HAを省く代わりに故障後の復旧を受入にする。connector実測で収まらなければ、安さのために強行せず方式/費用をレビューする。

## 最小仕様と、維持する不変条件

初期は最大2利用者、人間vs固定A/C、登録済み対応recipe版、原則同時1対戦、文字カード、手動終了game export/import。対戦作成/本人盤面/合法対象/行動/AI進行/中断再開/結果/記録状態/同意撤回/終了exportが最小縦slice。375px UIはM1ワイヤーフレームを簡素化して使う。

Coaching、複数対戦の並列実行、自動教師同期、学習済みAI配備、クラウド大量対戦、豪華な演出、画像再配信、offline対戦、高度な監視通知は対象外。1〜5戦/日は見積もりであり日次課金quotaやハード上限にしない。容量/負荷上限は別の安全上限として条件を説明し、到達時は新規作成を止めて既存データを保持する。本人が中断したgameを勝手に放棄しない。

認証/owner認可/CSRF、非公開zone保護、server合法手再検証、永続state、revision/request冪等性、教師原子性、版固定、backup/復旧、課金制御は削らない。実カード/Simulation/教師の分離、既存Access主体/TTL、正式AI/式/重み/ルール/recipeは維持。

## 単一プロセスでjobを簡素化する

1. Uvicorn workerは1本、CPU pool/別job worker/Redis/メッセージbrokerなし。プロセス内lockに加えてDBのrevision CASとrequest unique制約を持つ。
2. `POST /games/{id}/actions` はrevision/action_id/request_idを検査し、人間の操作を適用。state/履歴/返信/教師outbox/次のcontroller状態を**同じDB transaction**でcommitしてから応答する。
3. AIの番は `POST /games/{id}/advance` で**1判断境界だけ**実行し、同じ方式でcommit。返却後もAIの内部選択が続くなら次のadvanceを行う。全ターン/全試合を1 HTTP要求へ詰めない。UIはAI処理中を表示する。
4. 応答喪失は同じrequest_idで保存済み返信を再取得。プロセス停止がcommit前なら不適用として同条件で再計算、commit後なら手を二重適用しない。メモリ上の「完了」だけを根拠にしない。
5. 切断中は次のAI要求が来るまで止まってよい。ブラウザー復帰時にGETで保存済みstateを確認し、必要ならadvanceを再送する。接続をstateの寿命にしない。
6. 起動時/要求境界で永続outboxを冪等配送する。物理教師DBへの配送が遅れたらpendingを表示し、終了解放/exportを成功扱いしない。disk full等では状態を保持して操作を制限する。

これで汎用非同期queue/lease管理は省けるが、**永続AI-pending/冪等応答/outboxは残る**。単一host1プロセスという配備前提を起動時に確認し、将来workerを2本へ増やす場合は設計レビューが必要。CPUとSQLite操作にboundedな同期実行を使い、HTTP再送で無制限のbackground taskを作らない。長い検証/exportはstreamでpeak RAMを抑え、本人要求のblock時間に上限を設ける。

FastAPIの`async` handlerで重いcoreを無制限に呼ぶ、sync handlerの標準thread poolに複数sessionを任せる、Python GILがあるから安全とする、という実装は避ける。1本の直列実行経路とDB制約を受入で確認する。

## 教師互換・手動同期・整理

S14-Aの原本schema、ID、分岐group、時刻/同意/撤回/支援情報、許可観測/合法候補/選択/適用、ソースbyte/AI/ルール/recipe指紋を保持する。原本形式を省略せず、outbox→旧形式への冪等materializationは新Adapterへ分離。既存records.py/AIを無断変更しない。必要な旧API拡張が判明したら互換性レビューに戻す。

raw原本は秘密stateを含むため、終了または再開不能にした放棄gameのみownerが取得可。中断中に原本を見て再開する経路を作らない。PC取込は別 `data/teaching/cloud/` namespace。同game同hashはno-op、同ID異内容は隔離、過去ファイルを上書きしない。

PCで検証/重複検査/指紋/用途同意/支援履歴を照合し、backup後にreceiptを保持。cloud整理は対象ID/hash/同期・backup状態を表示して、その対象一覧についてユーザーが明示承認した時だけ実施。未同期/未検証/撤回台帳/支援台帳は自動削除しない。cloudとPCで同意撤回を照合し、古い許可exportを後日の学習へ使わない。

backupは終了gameをimmutable保存し、control DB/live gameをSQLite backup等で整合snapshot化。外部保管には暗号化したprivate objectを使い、復旧鍵をVPSだけに置かない。PC未同期のgameも外部保管対象。S14-Cの学習準備ゲートを緩めず、学習は別指示まで実行しない。

## M2〜M4 改訂工程・変更候補（全て未実装）

| 工程 | 内容とゲート | 候補ファイル | 推定 |
|---|---|---|---:|
| M2-A | 固定byte artifact/Python lock、Linux相互fixture、単一API/owner、revision/idempotency、AI advance、transaction/outbox。先に隔離ローカルで完成 | `server/app.py`, `auth.py`, `adapter.py`, `store.py`, `teaching_outbox.py`, server依存lock、`tests/test_mobile_api*.py` | 20〜28h |
| M2-B | M2-A後、見積/plan/接続/backupを承認して初めて試験VPS。1/2GB RAM・connector・復旧測定、認証済み実機接続 | `infra/mobile/systemd/*`, release manifest、backup/restore手順、任意Dockerfile | 4〜8h |
| M3 | 既存Worker同一Origin認証proxy、375px文字盤面、合法手/対象選択、接続/保存表示、1境界AI進行。Coachingなし | Dashboard `Play.tsx`, `play-api.ts`, `components/play/*`, `worker/play-proxy.mjs`, router/navigation | 18〜26h |
| M4 | 終了game export/import、圧縮wrapper、撤回/支援情報、PC重複/復元、2名認可、通信/電源故障、容量/費用を統合受入 | `storage/mobile_teaching_import.py`, CLI、`Shared/schemas/mobile-teaching*.json`, API/同期/E2E fixtures | 14〜22h |
| 合計 | 調達/レビュー待ちを除く | 上記のみ | **56〜84h（約9.3〜14人日、6h/日）** |

M1の84〜132hから削る根拠は、CPU pool/queue/lease/2並列/Coaching/拡張監視を最初に作らないこと。文字盤面/手動同期は前回もMVP寄りだったため、そこを再び大きな節約として二重計上しない。永続化/セキュリティ/故障試験の削減ではない。Linux環境の新規導入承認/契約待ちは工数外。今回Windowsしか実行できていないので下限の保証はしない。

Python DOを案Aとして優先する場合は別承認の**最大8hの互換性spike**を先に提案。Pyodide依存/全5deck固定fixture/生byte指紋/RNG/SQL Adapter/互換教師materialize/128MB peakを検証し、失敗なら打切る。採用時の全体目安80〜124h（VM案へ追加24〜40h、spike込み）で、無料のために無制限移植しない。Cloud Run/Containersは全体72〜108hを仮置きし、外部永続層/復元の追加分を見込む。今回そのspike自体も開始していない。

## テスト・受入基準

| 項目 | 必須確認 |
|---|---|
| 互換 | Windows→Linuxと逆向きの既存Replay/教師fixture、RNG/状態/行動/指紋一致。AI94/レシピ/ルール不変。旧180DB/既存S14資料は追加0戦照合 |
| Linux資源 | 1GB/2GBに制限した実環境で全5deck・A/C・保存/復元/長期fixture/backupを検証。OOMなし、swap常用なし、メモリ余白とCPU/時間上限を報告。機能seedは新独立へ流用しない |
| 応答性 | 提案目標warm1境界P95 1秒以内、複雑対象を含む最大5秒以内。未達をAI/ルール変更で隠さず方式/予算レビュー。cold start別計測 |
| owner/認証 | 未認証拒否、許可外拒否、owner違いのstate/actions/advance/export拒否。CSRF/偽header/失効JWT、既存許可2名・TTL維持、匿名fallbackなし |
| 非公開 | 相手手札/山札順/seed/private snapshotをbrowserへ返さない。中断gameのraw export拒否。ログ/backup listing/エラーへ秘密を出さない |
| 二重送信 | 同request10回で1適用/1教師判断、ID異内容409、stale revision409、2端末競合も同じ。request成功後の応答喪失を再現 |
| 故障 | human/AI各commit前後、outbox append前/後/ACK前でkill。復帰後にstate/履歴/教師1対1、欠落/二重適用なし。disk full/backup失敗も保存済みを維持 |
| 同期 | 同game3回importしてno-op、内容衝突隔離、ZIP traversal/リンク/容量超過拒否。撤回/支援情報、未支援学習適格性を照合 |
| backup | 空の隔離dataへ復元し、hash/SQLite/Replay/教師再実行。RPO1h/RTO2hは設計目標、未達は数値報告。ACK済みoutboxを含む最新性を確認 |
| 保存UI | AI処理中/送信未確認/保存済み/教師pending/中断/再認証/再開を区別。375px/PCと実機Safari/Chrome、縦横/lock/切断復帰 |
| 費用/容量 | 1/3/5/10戦のモデルと実測を区別。C0/Δ・枠共有・R2/更新/domainを含む。上限超で自動Paid昇格/未同期削除せず停止。VPC GA移行時も再承認 |

今回のWindows測定は上記M2/M4受入の代わりではない。全体回帰403/403は前回GUI成果の保持値で、今回の調査で再実行した件数として報告しない。

## 契約前の確認・ユーザー承認

1. **M1Bレビュー**：案B2GBを基本にするか、無料DO spikeを先にするか。承認まではM2へ進まない。
2. **M2-A開始**：変更scope/禁止事項とLinux実測手段を固定。既存PCにWSL/Docker/機能追加が必要なら、その導入も別に承認する。
3. **M2-B費用と構成**：申込最終総額、通常更新、domain有無、VPC betaと公式推奨以下の単一host受入、backup/R2 billing、card/外向き通信/在庫、月額/年間上限を示して承認を得る。無料アカウント作成も含む。
4. **公開設定/配備**：既存データbackup、Access不変、必要なbinding/Secret名と配備先を具体化。実Secret値を報告書へ記載しない。本番変更は別承認後。
5. **M4受入**：2名の実機と故障/復元/互換試験をレビューし、初めて教師収集運用へ移す。正式AI昇格や学習開始とは別。

ロールバック：新規作成/操作を止め、専用DB/outbox/原本を整合backup。旧byte releaseを保持して同じgameの版へ復帰。互換未確認なら原本を保留し、古いbackupで新しいACK済み判断を消さない。proxy/UI経路を戻しても実カード/Simulation/教師の既存DBを巻き戻さない。VPS削除/解約は未同期・backup検証・対象明示承認後。mainマージ/タグ/自動deployはしない。

将来はsingle-executor/store/DTOの境界を維持してjob化・storage差替えを可能にする。低価格サービス固有の型をcore/AIへ埋め込まない。S14-D/E・S15での独立評価/実カード比較/最終統合と矛盾しない。小規模先行対応を理由に既存指紋/正式昇格基準を緩めない。

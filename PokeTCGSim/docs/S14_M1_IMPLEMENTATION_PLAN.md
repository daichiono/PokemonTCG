# S14-M1 → M2/M3/M4 実装工程案

2026-12-24。M1の調査・設計だけを完了対象とする。本書にある新規API、Docker、スマホUI、同期は**未実装**で、別途明示承認まで開始しない。ローカル収集支援GUIは別の承認範囲で実装している。

## 順序と工数

| 工程 | 内容/依存 | 変更対象候補（新設案） | 見積もり |
|---|---|---|---|
| M2-A | byte保存release/依存lock、Linuxのcore import/Replay/教師相互検証、API DTOとowner認可、1手/複数対象のadapter。先にローカル隔離で完成させる | `server/app.py`, `server/auth.py`, `server/session_adapter.py`, `server/dto.py`, `server/store.py`, `server/jobs.py`, `server/teaching_outbox.py`, server用lockfile、`tests/test_mobile_api*.py` | M2合計5〜8人日の内数 |
| M2-B | M2-A後、契約/費用/domain/Tunnel/内部Accessのユーザー承認を得て試験VPSへ配備。既存公開Accessの許可/TTLを維持 | `infra/mobile/Dockerfile`, `compose.yaml`, `backup/restore手順`, 環境変数名だけのexample | 同上 |
| M3 | M2 API契約後、Dashboardで375px向け対戦、対象選択、状態制限、接続/保存状態、Workerの同一Origin proxy。最初は文字カード | `PokeTCGDashboard/src/pages/Play.tsx`, `src/lib/play-api.ts`, `src/components/play/*`, `worker/play-proxy.mjs`, router/navigation追加 | 5〜8人日 |
| M4 | M2永続化の故障試験、M3実機、game単位の手動export/import、重複/撤回/支援履歴/版/対戦分割を統合。ここまでが教師収集MVPの受入 | `storage/mobile_teaching_import.py`, CLI import/status、`Shared/schemas/mobile-teaching*.json`, `tests/test_mobile_sync*.py`, E2E/復旧試験 | 4〜6人日 |

合計14〜22人日、1人日6実装時間で84〜132時間の推定。調達、在庫待ち、ユーザーレビュー、画像許諾、Linux依存での追加問題は含めない。最短順はM2-A→費用/構成レビュー→M2-B→M3最小縦slice→M4。M3画面が動くだけで教師収集の安全な本番利用を開始しない。

M2の時点で永続化/outbox/idempotencyを設計・実装する。M4へ整合性そのものを先送りせず、M4で端末切断/再起動/同期を統合検証する。Coachingは既存coreを再利用しやすいが未支援収集を優先してMVP初期は無効を推奨、M4後の小追加に分けられる。PWAは既存online-onlyを維持し、リアルタイム双方向同期/学習済みAIの自動配備/クラウド大量対戦は初期に入れない。

## API/データの実装上の注意

- 既存 `rules/engine.py` / `effects/` / `agents/` / レシピを変更しない。`ManualMatch`/Headless/Replayの公開規約をAdapterで利用し、UI/Workerへルールを移植しない。
- `RecipeCatalog.support` で実行不可版を無効化し、選択されたversion ID/hashをfreezeする。own/opponent familyはAI向け対応表であって、別レシピへ変える操作ではない。初期catalogは承認済み読取snapshot、ユーザーの新版登録後は明示管理更新し進行中gameへ影響させない。
- 安定したowner/game/decision/request ID、revision/CAS、AI job lease、outboxをM2から持つ。state/履歴/outbox/冪等応答を同じtransactionに保存し、教師物理ファイルへの配送は照合付き再試行にする。
- 私的原本のbrowser出力は終了済み本人gameに限る。自分のAI相手の秘密状態も途中exportで見せない。中断/再開APIは公開観測だけを受け取ってstateを作り直さない。
- 稼働中の旧releaseを消さない。Python/JSON依存、Shared、カード/AI設定、ソースbyteの指紋をWindows/Linux両方で一致させる。旧ガードを緩和せず、合わなければ旧artifactで隔離復旧する。

## 検証計画・受入ゲート

### M2-A

1. LinuxでQtを入れずにcore/既存A/C/保存版compile、合法手/複数選択・状態保存復元が動く。
2. Windows fixture→Linux再実行、Linux fixture→Windows S14-A/C監査で同じ内容/指紋/終局前状態hash。単にengine revision文字列が同じだけを互換扱いにしない。
3. 権限なし401、別ownerのgame/actions/job/export拒否、raw state/相手手札/山札/サイドがレスポンス/ログにない。RS256/issuer/audience/時刻/鍵更新の確立した検証を既存ポリシーに合わせて試験。
4. 古いrevision/偽造action_id/別game token/同ID異payloadを拒否。同ID同payload再送ではstate/教師件数が増えない。
5. 人間手とAI手を区別、AIをhuman教師にしない。初期同意/撤回/欠測/全情報/支援履歴を保存。既存S14-Aの入力形式と分離を維持。

### M2-B

Tunnel/内部Access/Worker proxyの組合せを試験環境で確認。VPS IP直アクセス不可、サービスtokenだけ/ユーザーtokenだけでもAPI不可、期限切れ/署名不正/別AUDを拒否。Secretsはbrowser/Git/ログへ出さない。既存2名のログインを再利用し、AccessのTTL/許可主体を広げない。採用Linuxのp50/p95、RSS、disk増加とAPI CPUを短い上限付きprobeで測り、403/429や復元の挙動を確認してから公開承認へ進む。

### M3

375px Safari/iOSとChrome/Androidで、開始・対戦再開・バトル場/ベンチ/手札・特殊状態・カード詳細・対象/支払/ワザ・番終了・ログ・記録状態を操作できる。横overflowは意図したカード列のみ。イルカマンex等の次の番制限を文字で示し、無効行動を実行できない。二重tap・未ACK・画面切替からの復帰を含む。画像なしでも対戦でき、許諾未確認の画像再配信をしない。

### M4

| 故障/競合試験 | 合格の観測 |
|---|---|
| 人間POST中切断、同request再送10回 | 行動適用1回、同reply/同revision、教師decision1件 |
| AI計算中にアプリ切替/PCで再開 | AI job1件、commitした手1回、最新観測に復帰 |
| state commit直前/直後のAPI強制終了 | commitしていない操作は未適用、ACKした操作は残り、outboxで教師を復旧 |
| 教師append後/outbox ACK前の強制終了 | 同ID/hashで配送済み照合し重複行なし、不一致は隔離 |
| VPS再起動/ディスク満杯/DB共有拒否 | 原本保留/明示警告、匿名fallbackや欠落したexport成功なし |
| 同じgameを2端末で操作 | 古いrevisionだけ409、勝手な分岐/二重記録を作らない |
| 同bundleをPCへ3回取込 | 最初だけ新規、2回目以降no-op。既存DB/レシピを上書きしない |
| 異内容の同game/decision ID | mergeせず隔離・報告 |
| 収集撤回/Coaching要求後の同期 | 旧許可/支援前扱いへ戻らない。ローカル監査でも該当対象を利用しない |
| 未終了の原本export要求 | 409等で拒否し、秘密原本を見たまま通常再開できない |
| backupから別の隔離環境へ復元 | 全対象のsnapshot/履歴/teacher hash/件数/版とoutbox状態が一致 |

最低2ユーザー/2gameで短い機能試験を行い、大量Simulation/GA/学習はしない。負荷試験をする場合も事前の時間・メモリ・同時数を固定し、Laptopは既存4worker/4096MiB/Below Normal等を守る。Linux上限はOS側で別に実装する。性能目標（提案）は通常の保存済み観測応答p95 500ms以下、AI待ちは非同期表示。通信/機種を固定して測るまで達成済みにしない。

## ロールバックと分離

各工程を独立commit/releaseで保持し、APIはfeature flag/新namespaceで無効化できるようにする。Worker/画面を戻してもクラウドgame/teacher/outboxは消さない。DB変更はappend-onlyを基本とし、破壊的downgradeをせず旧releaseと新DBの互換可否を確認する。backup復元は復元点以降の更新を失うため、自動で本番全体を戻さず、先に隔離検証と対象確認を行う。

既存Dashboard D1の実カード/Simulation、既存ローカルDB、教師原本はM1/M2の試験用データへ流用して変更しない。将来の本番移行でも実カード成績とhuman_practice、Simulation、teacher、Coachingを合算しない。mainマージ/タグ/正式AI昇格は個別承認のまま。

## 承認ポイント

1. **今回**：収集支援GUIとM1の文書・未確認事項をレビュー。M2着手の可否を決める。
2. **M2-A後**：Linux/版互換/所有者/永続化の具体的な検証成果をレビュー。
3. **契約/構成前**：VPSの最新在庫・本体/backup/domain/Cloudflareを含む金額と期間、所有domain、内部API用Access/Tunnel/Secret、試験配備先を確認して承認。費用だけでなく認証設定の追加も別範囲。
4. **M3/M4後**：実機/2ユーザー/切断復旧/秘密情報/重複防止/export/import/backup restoreの結果をレビューして、スマホでの教師収集開始を承認する。
5. **学習前**：実際の人間データと用途同意/分割を確認。S14-Cの学習本体・S14-D独立評価・学習済み候補のクラウド配備は別途判断する。

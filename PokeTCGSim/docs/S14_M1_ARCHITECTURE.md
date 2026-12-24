# S14-M1 アーキテクチャ設計案

2026-12-24。以下は未実装の設計。既存Dashboard/Accessの設定は今回変更しない。

## 推奨構成と代替

```mermaid
flowchart TB
  Browser[スマホ / PCブラウザー] --> Access[既存Cloudflare Access / 許可2名]
  Access --> Worker[既存Worker + Dashboard /api/play]
  Worker --> Internal[別の内部API用Access / Service Auth]
  Internal --> Tunnel[Cloudflare Tunnel / 外向き接続]
  Tunnel --> API[VPS localhost FastAPI]
  API --> Play[(play.sqlite / state・action・request・outbox)]
  API --> Engine[既存Python engine・A/C / CPU最大2]
  Play --> Materializer[冪等な教師materializer]
  Materializer --> Teacher[(ゲーム単位のS14-A教師原本)]
  Teacher --> Export[終了済み本人対戦だけ明示export]
  Export --> Local[PC / S14-C監査・後日の学習]
  Worker --> Existing[(既存D1 / 実カードとSimulationを維持)]
```

| 案 | 評価 |
|---|---|
| **既存Worker同一Origin proxy→Tunnel→VPS** | 推奨。ブラウザーは既存cookieのまま。VPSポートを一般公開せず、Dashboardの移設も不要。実装時のUI/Worker再配備は別承認が必要 |
| Worker→公開HTTPS VPS | Tunnelが使えない場合の代替。別途TLS/到達制限/mTLS等とorigin認証、IP直アクセス拒否が必要で初期管理が増える |
| ブラウザー→別API Origin | Access cookie/CORS/CSRF/追加認証が増える。初期には採用しない |
| DashboardもVPSへ移す | 同一Originにできるが既存D1・配備・障害範囲まで移行するため最小変更ではない |

**前提**：通常の公開Tunnel hostname/内部Accessアプリには所有するCloudflareのactive domain/zoneが必要。[公式前提](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/)を確認した。現在のworkers.devだけから任意のTunnel hostnameを作れるとはしない。所有zone未確認のため、M2前に既存domain利用可否と必要費用を確認する。Workers VPC等のprivate接続は別候補だが、利用条件/配備手順が未検証でMVPの暗黙前提にはしない。

[Tunnelの外向き接続](https://developers.cloudflare.com/tunnel/concepts/)を使い、APIはloopback/container内部にbind。外部からVPSのAPI/SQLite/管理portへ到達させない。Tunnelに失敗した場合の匿名fallbackを用意しない。

## 認証・認可

1. ブラウザー→既存Workerでは既存Accessアプリ/許可2名/TTLを維持。`auth.mjs::authenticate/verifyAccessToken/sameOriginJson` の既存検証を通す。ブラウザーへVPS認証キーを渡さない。
2. Worker→内部hostnameは**別のService Authアプリ**。Service tokenのClient ID/SecretはWorker Secrets、Tunnel tokenはVPS管理Secretsだけ。今回これらを作らない。[Service tokens](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/)参照。
3. 元のend-user Access JWTを、Workerが検証後に専用の内部ヘッダーへ設定する。クライアントが送った同名ヘッダーは廃棄する。内部Accessが付けるservice JWTと、元のuser JWTを混同しない。
4. FastAPI側でも確立したJWTライブラリで両トークンの署名/固定issuer/各audience/expiry/not-before/許可主体を検証する。JWKS取得元を固定し、期限切れ/鍵更新失敗で検証を無効化しない。[公式JWT検証](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/)と[origin保護](https://developers.cloudflare.com/tunnel/reference/origin-parameters/)を受入試験にする。
5. `owner_id=(issuer,sub)` とgameのowner_actorをDB正本に持ち、全要求で所有者を照合。game UUIDを知っても他ユーザーのstate/actions/jobs/exportへアクセス不可。メールは許可照合に使い、教師データへ識別情報を出さない。
6. 書込は既存と同じOrigin/JSON/CSRF検査、bodyサイズ/頻度/同時2対戦を制限。Cookie/JWT/手札/山札/教師本文はアクセスログへ出さない。rootバックアップ操作を一般APIとして公開しない。

ブラウザーは同じ `/api/play/*` を呼ぶため追加ログインを通常は要求しない。期限が切れた場合は既存Accessへ再認証し、永続gameへ戻る。[Access cookie/session](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/)の期間をサーバー独自ログインで延長しない。Cloudflare設定変更はM2以降の別承認。

## REST API案

全てserver authoritative、ownerで絞り込み、`Cache-Control: private,no-store`。URLはブラウザー側prefix `/api/play/v1`、VPSのrouting名は別途固定する。実カード `/api/matches` やSimulation `/api/simulations` へ書き込まない。

| 操作 | Endpoint案 | 入出力の要点 |
|---|---|---|
| 選択肢 | `GET /catalog` | 登録版ID/親family/レシピhash/実行可否/許可A/C。AI係数は返さない |
| 新規作成 | `POST /games` | own/opponent version、AI、先後、収集同意、request_id。serverがgame_id/seed/owner_actor/凍結releaseを保存 |
| 自分の対戦 | `GET /games` | ownerのactive/suspended/finishedだけ |
| 観測 | `GET /games/{id}` | revision、step、current_actor/turn_owner、本人許可観測、記録状態、AI job状態 |
| 合法選択 | `GET /games/{id}/actions?revision=r` | revisionに固定した不透明action_idと本人に許可された表示。山札順/相手手札を返さない |
| 複数選択preview | `POST /games/{id}/preview` | revision/選択token集合からserverが次の合法対象を提示。ルールをJSへ複製しない |
| 人間の操作 | `POST /games/{id}/actions` | revision/action_id/request_idのみ。serverで再照合して適用・保存、次の観測/AI jobを返す |
| AI実行 | `POST /games/{id}/ai-jobs` | 対象はserver側AI controllerの判断境界だけ。二重起動拒否/既存job再利用、202＋job_id |
| job照会 | `GET /games/{id}/jobs/{job}` | owner確認後pending/running/done/errorと保存済みrevision |
| 中断/再開 | `POST /games/{id}/suspend` / `/resume` | 新規状態を端末から受け取らずDBから復帰。中断は研究キャンセルではない |
| 結果 | `GET /games/{id}/result` | 終了理由/勝敗とhuman_practice由来。実カード/Simulationへ合算しない |
| 収集状態/撤回 | `GET /games/{id}/teaching` / `POST /games/{id}/teaching/revoke` | 件数/欠測/outbox状態/本人収集同意。捕捉同意と学習用途同意を区別 |
| Coaching | `POST /games/{id}/coaching` | 完了済み本人decision_refのみ。選択前DTOを既存coreへ渡し、支援要求後の教師収集停止。初期はflagで無効でもよい |
| 教師export | `POST /games/{id}/teaching/exports` / `GET /exports/{export}` | 終了済み本人対戦に限定。manifest＋互換SQLiteを明示ダウンロード |

```json
{"revision":31,"action_id":"opaque-server-action-id","request_id":"client-generated-uuid"}
```

```json
{"game_id":"opaque-id","revision":32,"step":45,"current_actor":1,"turn_owner":1,
 "can_human_act":false,"phase":"main","ai_job":{"id":"opaque-job","status":"pending"},
 "teaching":{"saved":17,"pending":0,"consent":true},"observation":{"players":"本人許可観測へ変換した盤面"}}
```

後者は構造例で、実カードJSONの代替schemaではない。GameState/seed/RNG/非公開zonesをstateレスポンスへ丸ごと返さない。`ManualMatch.view` を材料に、許可項目だけへDTO化する。現行state内の `resume_player` を考慮してcurrent_actorとturn_ownerを区別する。

revision不一致409、同じrequest_id/同じpayloadは保存済み返信を返し、同じID/異なるpayloadは409。action_idはowner/game/revisionへ固定し、偽造・他game・古い候補は拒否。複数選択の内部stepとAPI revisionは別物で、1要求内の一連適用を全体としてcommitする。

RESTで十分な見込み。AI待ちだけ短時間pollし、画面復帰時GET。idle時の常時0.5秒pollはWorkers枠と電池を消費するため避ける。SSEは後日必要ならjob通知だけ、WebSocketは当初不要。いずれも接続をstate正本にしない。

## 永続化・障害時処理

新規 `play.sqlite` にgame/release/recipe、snapshot、branch/action/event、revision、request冪等応答、AI job lease、**教師outbox** を持つ。SQLite単一VPS/WAL＋`synchronous=FULL`・game単位直列化・revision CASを初期案とする。SQLiteのトランザクション/backupを使い、稼働中ファイルを無造作にコピーしない。[Python sqlite3](https://docs.python.org/3.12/library/sqlite3.html)参照。

人間要求ではsnapshot/履歴/新revision/冪等返信/教師outboxを同じtransactionへcommitしてからACK。教師原本は別ファイルのまま、materializerがstable decision_idで配送する。append後ACK前に落ちても同ID/同内容hashなら既処理、内容不一致なら隔離する。outbox未反映のままexport成功とはしない。現状の `ManualMatch._commit_actions` の二段階保存をそのままクラウドの原子的保存と呼ばない。

AI計算は凍結snapshotから行い、接続とは独立したjobにする。commit直前にもrevision/leaseを照合し、再起動後に未commit部分だけ再実行する。既にcommitしたAIの手は二重適用しない。中断要求とAI完了の競合も同じgame lock/revisionで順序を決める。

| 事象 | 復帰方法 |
|---|---|
| 通信切断/画面lock/アプリ切替/再読込 | 再認証確認後GET。未ACK要求は同request_idで照会/再送 |
| PC↔スマホ/2タブ | 同ownerで同gameを取得。古い画面からの操作は409で最新観測へ |
| VPS/API再起動 | SQLite snapshot＋履歴とjob/outboxを復旧。メモリーだけのManualMatchを正本にしない |
| AI中の切断 | jobを継続し、復帰後GET。ブラウザーの再接続で再起動しない |
| AI中のクラッシュ | lease復旧、commit済みなら再適用せず、未commitなら同条件で再計算 |
| 教師書込障害/ディスク不足 | ACK済みoutboxを保持、収集/新操作を制限し警告、復旧までexport不可。欠落を黙認しない |
| 実行版更新 | 進行中gameは旧releaseを保持、新gameだけ新release。互換未確認なら再開拒否して原本保留 |

## 同期・非公開情報

初期同期は「終了した新しい対戦単位」の手動export/import。game_id/decision_id/export_idと内容hashで重複拒否。既存教師DBへ複数gameを無理にmergeせず、PCの `data/teaching/cloud/{game_id}.ptcgteach.sqlite3` へ新規取込し既存を上書きしない。同一game同hashはno-op、異なる内容は隔離。ZIP等は許可ファイル名・サイズ・パス/リンクを検査し、一時領域で検証後に確定する。

envelopeの案は `s14-mobile-teaching-1`。終了revision、元game/decision ID、source環境、seed利用区分、engine/effect/AI/source byte指紋、版ID/レシピhash、原本hash、支援履歴・撤回情報を含める。旧S14-A内部schemaは変更せず、クラウドの認証主体/PIIは外側で分離。ローカルS14-C監査へそのまま接続できることをM4で実証する。署名/監査証明と単なる内容hashは区別する。

**原本は両者の秘密局面を含む**ため、対戦中/中断中の私的Replay/教師原本ダウンロードは拒否する。終了済みまたは再開不能にした放棄対戦だけ本人が明示取得できる。中断中に全原本を見て再開する抜け道を作らない。途中の本人観測だけのexportは将来候補だが、現行S14-Cはそれだけでは再実行検証できないためMVPでは採用しない。同期は支援履歴/同意撤回も運び、古い許可のコピーを学習へ再利用しない。

学習済みAIは将来S14-Dで承認された独立artifactだけを管理者が手動配備し、署名/manifest/対応ソース/安全ゲートを検証する。新規gameだけへ反映し、進行中gameのAI/重みを入れ替えない。今回S14-Cは未学習なので配備対象はない。

## 375pxスマホUI案

```text
┌──────────────────────────┐
│ 対戦名  接続状態  中断      │
│ Turn / あなた or AIの処理中 │
│ 相手バトル  HP  残サイド    │
│ ベンチ概要（横スクロール）   │
│ 自分バトル  HP/ダメージ     │
│ エネルギー / 特殊状態       │
│ [次の自分の番 攻撃不可]     │
│ 自分ベンチ（タップで詳細）   │
│ 手札（横スクロール/拡大）    │
│ [行動] [盤面] [ログ] [記録] │
│ 合法な行動グループ           │
│ [対象を選ぶ] [確認して実行]  │
│ 教師保存17件 / 送信待ち0     │
└──────────────────────────┘
```

開始画面は保存版/相手AI/先後/同意→確認→作成。1画面へPC盤面を縮小せず、カード詳細・ワザ/特性・支払/対象選択をbottom sheetで段階表示する。44px程度以上のタップ領域、固定操作バー、二重tap無効化、色だけに頼らない状態ラベル、横overflowは手札/ベンチ内へ限定。ワザの「今使えない理由」と「次の番の制限」を別表示する。

イルカマンex等の制限はserverの公開Pokemon情報（`attack_lock_turn`、現在turn、ワザ条件）から表示DTOへ変換する。`rules/engine.py` の `state.turn+2` と比較規則を唯一の根拠にし、JSで独自カウントしてルール判定しない。カード詳細は名前・タイプ・HP・エネルギー・状態・合法対象を優先し、画像の許諾確認まで文字カードを使う。

既存DashboardのReact/TypeScript/Vite、375pxの設計規約、既存online-only PWAを再利用する。現在の `public/sw.js` は認証API/文書をcacheしないため維持。ホーム画面追加は任意、初期はoffline対戦/送信queue再生をしない。再接続時は必ずserver revisionと照合する。Coachingは別の本人用振り返りsheet、実行前の助言ボタンにはしない。

## 配備・運用

単一VPS、FastAPI/Uvicorn1プロセス＋CPU pool最大2、SQLiteとdata volume、cloudflaredの小構成。Docker ComposeでAPI/connectorを分離し、non-root・read-only code・secret mount・volume backup・restart/healthcheckを設計する。直接配備ならvenv＋systemdで同等にできるが、Python/byte指紋/依存差の再現が難しいためコンテナーを第一候補とする。[FastAPI container設計](https://fastapi.tiangolo.com/deployment/docker/)参照。

gitの未固定branchを起動時pullしない。commit/byte archive/依存lock/image digestを検証し、旧image/旧dataを保持して更新する。API/AI/教師データをログへ出さずrequest/job IDと状態だけを記録。disk70/85%等で通知/新規作成制限、outbox滞留・backup経過時間・復元試験を監視する。hourlyのSQLite整合snapshot＋暗号化した外部バックアップを案とし、鍵はVPS外にも安全保管。RPO1時間/RTO2時間は設計目標で、M4復旧試験まで達成済みとはしない。

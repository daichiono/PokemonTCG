# S14-M2-A：認証→合法な1手→永続保存→再取得

2026-12-24。ユーザー承認に基づく、Cloud Run東京を本命とする**最初のローカル縦切り実装**。クラウド資源・課金・OS変更・本番配備は実施していない。S14-M2全体やスマホ収集環境の完成とは区別する。既存正式AI A・条件付き推薦C・評価式・重み・ルールrevision5・登録レシピ・既存Access設定を変更せず、学習は0回。

## 実装した境界

追加した `poketcgsim.server` は既存エンジン・Replay・HumanRecorderを呼ぶ独立JSON API。Qtを起動しない。固定の本人actor0対AI1、登録8版中対応7版、同型可、A/Cの既存IDのみ選択できる。familyは既存カタログからAI選択へ渡すだけで、登録版ID/枚数/hashを書き換えない。正式AIの既定・採用・重みは既存コードのまま。

認証は既存Cloudflare Accessと同じissuer/audience/許可メールを**別のPLAY設定へ明示入力**し、元の本人JWTをPyJWTで署名検証する。RS256、固定issuerのJWKS、kid一意性、aud配列、exp/iat/nbf、sub、許可1〜2名を確認し、ownerはissuer/subのハッシュから作る。クライアント指定owner・メールヘッダー・Cookieだけの認証・匿名fallbackを受け付けない。JWKS取得失敗は拒否、未知kid再取得は5秒間隔。設定値を既存環境からコピー・変更したり本番へ反映したりする処理はない。

`Authorization: Bearer <original Access user JWT>` を各APIへ渡す。将来のCloud Run IAM用Google ID tokenは `X-Serverless-Authorization`、本人Access JWTは `Authorization` と分ける案。[Google公式の両ヘッダー仕様](https://docs.cloud.google.com/run/docs/authenticating/service-to-service)に合致するが、CF federated binding・実IAMの接続は今回未実装/未検証。入口WorkerでのJWT取得・転送・既存Origin/CSRF処理はM3の作業で、現行Workerを変更していない。

ブラウザー向け応答は `observe(state,0)` の許可観測から作る。相手手札、山札/サイドの順序、seed/RNG、private Replay、教師private snapshotを返さない。生Actionを入力できず、そのrevisionの再列挙合法手に一致するaction_idだけ実行する。1要求で人間1手またはAI1境界。AIの裏で継続ループを起動しない。HTTP要求JSON8KiB・保存単位32MiBを上限とし、応答はprivate/no-store。エラーにtoken/内部パス/盤面を含めない。ネットワーク公開前の利用件数/費用上限、gatewayの転送ヘッダー、実機表示、バックアップ運用は残ゲート。

## API契約

全パスは `/api/play/v1` が接頭辞。`/healthz` の生存確認だけ認証不要。JSONの余分な項目・重複キーを拒否する。GETも毎回JWTが必要。

| 操作 | HTTP | 入力/結果 |
|---|---|---|
| 登録版/対応状況 | GET `/catalog` | 8版のID/hash/対応範囲とA/C ID |
| 新規作成 | POST `/games` | request_id、own_version、opponent_version、ai、first(0/1)、capture、capture_consent |
| 再取得 | GET `/games/{game_id}` | 本人の保存済みrevision・許可観測・手番・収集件数 |
| 合法手 | GET `/games/{game_id}/actions?revision=0&offset=0&limit=50` | 最大100件/ページ、total、action_id/kind/表示名/公開対象 |
| 人間1手 | POST `/games/{game_id}/actions` | request_id、revision、action_id |
| AI1境界 | POST `/games/{game_id}/advance` | request_id、revision。AI手番だけ |
| 収集停止 | POST `/games/{game_id}/capture/revoke` | request_id、revision。既存分を保持し以降の収集を停止 |

request_id/game_idは32桁小文字hex、action_idは64桁。作成例（tokenは記録しない）：

```json
{"request_id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","own_version":"lucario-v2.1","opponent_version":"water-v1.0","ai":"<catalogが返す既存AI ID>","first":0,"capture":false,"capture_consent":false}
```

同一owner/request_id/内容の再送は保存済み応答を返す。別内容でのID再使用、古いrevisionは409。別ownerのgameは404。存在しない合法手は422。保存失敗は503で更新を公表しない。競合した端末は再取得して新revisionの合法手から選び直す。再送時に過去revisionの保存済み応答が返るのは契約どおりなので、最新状態が必要ならGETする。

## 永続化とデータ分離

ローカル参照バックエンドは専用 `.ptcgplay.sqlite3`。application_id/user_versionを照合し、無関係な既存DBは初期化しない。ゲーム状態/Replay・要求receipt・教師イベントを1SQLite transactionにまとめ、revisionの比較更新で同時適用を防ぐ。既存実カードDB、Simulation DB、`.ptcgteach`、`.ptcgcoach` への書込み経路はない。サーバーDBはprivate状態を含むためGit対象外。テストfixtureは破棄した。

Cloud RunではローカルSQLiteを永続領域として使用できないため、`K_SERVICE` があるのにsqlite-localを指定すると起動を拒否する。追加したFirestore/GCSアダプターは既存Google SDKを使い、GCSのprivate不変候補をcreate-onlyで書いてからFirestore transactionでgameのhead/receipt/event参照を同時公開する。callback再試行中にルール実行・教師追加・UUID生成・GCS書込みをしない。publish前の失敗は未公開、publish後の応答喪失はreceiptで復帰する。

候補オブジェクトの孤児は**削除せず保持**する。receipt/eventは不変の参照を使う。ライフサイクル/容量上限/孤児整理/backup/復元と実サービス上での障害試験はクラウド承認後の受入事項。今回のCloudStore試験はインメモリーfakeであり、Firestore emulatorや実クラウドの実証ではない。SDKのimport・参照作成・メソッド引数をWindowsで接続せず確認した。

captureは明示bool必須で例/推奨はfalse。有効化には `capture_consent:true` が必要で、旧local同意をクラウド同意と読み替えない。別scope `server_capture_private_export_v1` を保存する。人間の選択だけ既存HumanRecorder形式のprivateイベントを同一commitへ入れ、AI手を人間データにしない。thinking_msはnull、時間範囲はunmeasured_web_boundary、学習用途のgrantは付与しない。収集停止は将来分の停止で既存private保存の削除ではない。削除/export/PC取込/UIの説明はM4で別途実装する。

生成1判断を一時`.ptcgteach`へ論理再構成し、既存verifyで再実行一致・S14-Cの学習ゲート不通過をテストした。これは製品のexport/import実装ではない。未完了ゲームのprivate exportはAPIに存在しない。Coachingは提供せず、既存の支援閲覧済み判定に該当する教師追記は拒否する。

保存物にengine/AI/effect/collectorとserver全Pythonソースの指紋を付ける。再起動時の不一致は409で拒否し、旧保存物を無断変換/再実行しない。改行差を含むLinux生byte指紋と旧ゲーム再開のリリース方針は未検証で、Linux配備前のゲートに残す。

## ローカル再現

基礎依存は従来のpyprojectどおり。API依存は `server-requirements.lock`、Google SDKは追加の `server-cloud-requirements.lock` へ分離固定し、既存pyproject/Qt/`.python-deps`を変更していない。[FastAPI](https://pypi.org/project/fastapi/)、[PyJWT](https://pypi.org/project/PyJWT/)、[Firestore](https://pypi.org/project/google-cloud-firestore/)、[Storage](https://pypi.org/project/google-cloud-storage/)の配布を隔離targetで取得。Linux wheels/コンテナbuildは未実行。

作業ルートをrepo、Python3.12、srcと隔離依存をPYTHONPATHへ設定した環境で：

```powershell
python -m unittest discover -s PokeTCGSim/tests -p test_server.py -v
python PokeTCGSim/benchmarks/s14_m2a_http_probe.py
python PokeTCGSim/benchmarks/s14_m2a_acceptance.py
```

HTTP probeはloopbackに一時uvicornプロセスを起動し、一時署名鍵/fixture JWTで1手→成功ACK→process kill→同DBで再起動→GET一致→再送1回適用を検査する。実Accessログインやユーザーのプレイではない。seed6044542/6044543は機能fixture専用で、独立強さ比較へ再利用しない。`--write` は新M2-A成果だけ保存し旧凍結成果を書き換えない。

手動起動の環境設定名は `PLAY_ACCESS_ISSUER`、`PLAY_ACCESS_AUDIENCE`、`PLAY_ACCESS_ALLOWED_EMAILS`、`PLAY_APP_ORIGIN`、`PLAY_BACKEND=sqlite-local`、`PLAY_LOCAL_DB=<専用.ptcgplay.sqlite3絶対パス>`。`python -m poketcgsim.server` は127.0.0.1:8765、アクセスログなしで起動する。ダミー署名/JWTを受け付ける本番設定や開発認証bypassはない。

将来のcloud backendは `PLAY_BACKEND=firestore-gcs` と `PLAY_GCP_PROJECT` / `PLAY_FIRESTORE_DATABASE` / `PLAY_GCS_BUCKET` / `PLAY_NAMESPACE` を必要とし、ADCで**承認後に用意された既存資源**を参照する。作成・課金有効化・IAM変更・API有効化・Secret配置を行うコマンドは今回実行していない。

## 検証結果と残工程

新API契約12件と実HTTP停止再起動probeが成功。署名/期限/対象/許可メール、owner分離、入力/Origin、不正手、stale、ID競合、SQLite rollback、同時CAS、収集停止、A/C/同型/版ID維持、教師互換を確認。CloudStore fakeでupload失敗、publish前失敗、publish後応答喪失、callback再試行、所有権/指紋/競合を検証した。実Google IAM/サービスは未検証。

全体回帰の最初の起動はstdin runnerがWindows multiprocessing子プロセスを復元できず中止し、guard付きファイルrunnerで再実行した。結果の件数/秒数は [S14_M2_A_VALIDATION.json](../benchmarks/S14_M2_A_VALIDATION.json)、互換指紋は [S14_M2_A_ACCEPTANCE.json](../benchmarks/S14_M2_A_ACCEPTANCE.json)、HTTP結果は [S14_M2_A_HTTP_PROBE.json](../benchmarks/S14_M2_A_HTTP_PROBE.json) を正本とする。既存build/E2Eを今回の再実行と数えない。

次はレビュー後、M2-Aの残る故障点/backup復元/容量制限・Linux指紋/packagingの確認、承認済み構成でのM2-B実IAM/Firestore/GCS接続、M3スマホGUIと既存Workerの同一origin proxy、M4教師export/importの順。M2-Bで資源作成/課金が必要になる前に具体的な構成・上限・復旧手順を提示して別承認を得る。スマホ実機の人間対戦・教師データ収集運用はまだ開始できない。正式AI変更、学習、追加強さ比較、main/tagは行わない。

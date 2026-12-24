最新：S13-Cはユーザー承認後、バックアップ・復元照合を経て0014を本番適用し、Dashboardを公開済み。[公開結果と確認範囲](S13_C_DEPLOYMENT.md)。以下の「未公開」「レビュー待ち」は実装時点の履歴です。

# S13-C：DashboardのSimulation専用領域

S13-Bのユーザー承認後、Dashboardに `/simulation` を追加した。ローカルSimulatorの結果を明示出力し、プレビュー確認後に専用領域へ取り込める。実カードの勝敗・履歴・所持・購入・レシピへ書き込まず、ホーム/実カード分析の成績にも合算しない。正式AI A・式・重み・レシピ・revision5・Cの条件付き推薦を維持する。

## 利用の流れ

1. Dashboardでユーザーが構築版を登録・確定する。必要なら既存の実カードバックアップ1.2をローカルSimulatorへ読み込む（Simulatorはレシピだけを投影する）。
2. 「デッキ版比較」で保存版/AI/相手/seed/資源上限を固定して実行する。旧保存条件には既存の実行ソース一致規則を適用する。
3. 「保存結果を分析」→「Dashboard用JSON」でファイルを保存する。保存は背景スレッドで行い、ネットワーク送信はしない。
4. Dashboardの「Simulation」でJSONを選択し、前後版・AI・完走/予定実戦数を確認して「Simulationとして取り込む」を押す。
5. 比較AI、全体/相手版/相手AI/相手組/先後/配置/seedを選ぶ。勝敗・勝率/得点率差・95%区間・保守幅・戦術指標・欠測・凍結指紋と未完了条件を確認できる。

CLIの明示出力も同じ基盤を使う。既存の分析JSONとは別形式なので、取り込みにはこちらの専用JSONを使用する。

```powershell
python -m poketcgsim.cli comparison-dashboard-export ./comparison.ptcgcompare.sqlite3 ./simulation-dashboard.json
```

Dashboardから対戦を起動/停止/再開しない。表示する実行状態と時間は保存時点の値。構築の自動採否・AIの正式昇格は行わない。同効果公式例の利用と、所持している物理印刷版の未確認も別表示する。カード実行可能性とAI評価能力を区別する。

## 分離・互換性

新migration `0014_simulation.sql` は `simulation_reports` / `simulation_parts` / `simulation_conditions` / `simulation_plans` だけを追加する。既存の実カード表・列・ID・集計SQL・交換1.1/バックアップ1.2を変更しない。既存認証・同一Origin JSON・private/no-store・online-only PWAを継承する。

比較は不変の保存時点として記録する。同じ内容はJSONの空白や整数/小数の表記だけを変えても再取込できない。同じ凍結条件で結果が増えた場合、または保存状態が更新された場合は別のスナップショットを保存できる。複数スナップショットを合計して実戦数を増やさない。

同じ比較指紋で設定/レシピ/実行指紋が変わった場合、同じ条件IDの勝敗/終局hash/公開指標が変わった場合は拒否する。事前検査に加えSQLトリガーとD1のatomic batchで競合時にも全体を取り消す。相手版を新版へ自動置換せず、未登録版・ID/親版/枚数/レシピhashの不一致も拒否する。登録やレシピ変更を自動で行わない。

既存S13-A/BのSQLiteは単一読取スナップショットから出力する。旧Aの未収集指標はnullのまま。旧Aの保持コードによる再開規則、承認済みBの実行指紋、旧S12のソースガードを維持する。既存180DB（172 Batch＋A6＋B2）の整合/hashとAI94ファイル不変を照合した。追加の強さ比較は0戦。

## 交換契約と検査範囲

外側は `s13-dashboard-report-1`、内側はJSON文字列 `payload_json` とそのUTF-8 byte列のSHA-256。Pythonの `1.0` とJavaScriptの `1` の再整形差で壊れない方式とし、元payload文字列とhashを保存・再出力する。外側JSONの整形は保証対象外。

内包するのは、公開用の条件/版/指紋、集計、ID付き公開結果、数値の初動指標だけ。手札・シャッフル後の山札順・サイド・リプレイ原本・自由形式エラー・プロセスIDを含めない。未知項目、重複JSONキー、深すぎる階層、hash不一致、版・件数・勝敗・対応差・欠測指標の矛盾を拒否する。厳密なShared schemaを生成し、Workerでは事前コンパイル済みvalidatorを使う（runtime evalなし）。

bootstrapはローカルS13-Bの計算値を保持する。Dashboardは公開結果から件数・得点・対応差・完全seed数・戦術指標を再計算し、区間のnull条件・順序・可能範囲を検査する。2000回の再標本化自体はWorkerで再実行しない。ローカルの完全manifestやAI実行の真正性を認証する仕組みではなく、指紋は提出されたローカル記録として表示する。区間は探索的・多重比較未調整で、少数seedや評価順位反転はユーザー確認対象。

交換payloadでは重複するseed別集計/全seed差配列/未処理一覧を省き、seed表示と未完了一覧は公開結果と凍結条件から求める。通常のS13-B分析JSONの契約は維持する。詳細は [Shared交換仕様](../../Shared/schemas/simulation-report.md)。

## 容量と保存

1比較20,000評価視点、payload 8MiB、入力ファイル/HTTP body 16MiBまで。超過時は切り詰めず拒否する。比較一覧と未完了一覧は30件ごとに表示する。保存時はUnicodeのペアを壊さず100,000 UTF-16単位以下へ分割し、D1の単一値/行の2MB上限を避ける。[Cloudflare公式の上限](https://developers.cloudflare.com/d1/platform/limits/)。

10,000条件の合成データで、2MBを超えるpayload・未処理/上限到達・分割保存・条件ID台帳・再出力の一致を検証した。これは容量試験であり対戦成績ではない。実Cloudflare環境でのCPU上限/無料枠到達試験は未実施で、今回リモートDB migration・デプロイ・有料設定変更は行っていない。

既存の「実カードの全データJSON」は従来1.2を維持し、Simulationを含めない。Simulationは保存済み比較ごとの「Simulation JSONを再出力」で別にバックアップする。DB永続化ディレクトリの従来バックアップも継続利用できる。

## 検証

- Simulator全体332/332（235.522秒）、専用4/4再確認（2.952秒）。CLI/Qt背景出力、秘密項目の除外、旧指標の欠測、参照本文が一致しない場合の未確認表示、DB不変を含む。
- Dashboard単体25/25（うちSimulation専用7）。旧契約、認証、recipe不変、preview無書込、重複/競合/凍結条件不一致/レシピ不一致、Unicode、10,000条件とページ境界を含む。
- 型検査・Lint・build成功。既存のbundle容量警告は継続。D4＋S13-Cの375px/1440px E2E6/6（18.1秒）で認証/PWA・取込/内訳/ダウンロード・実カードbackup/stats不変を確認した。初回E2Eのテスト側接続先とlocatorを修正し、最終全成功。
- 既存版管理/対戦登録・編集・取消/ガイド/購入のD3 E2E2/2（15.7秒）も成功。機械結果は `S13_C_VALIDATION.json`、ローカル180DBは `S13_C_ACCEPTANCE.json`。`s13c_acceptance.py` の既定は追加0戦の照合。

スクリーンショットは [375px](../../docs/screenshots/s13-c-mobile.png) / [1440px](../../docs/screenshots/s13-c-pc.png)。今回のfixtureは承認済み機能対戦の安全な移送用で、構築優劣の根拠にしない。S12累積4955.549秒とC条件付き推薦は維持する。

通常commit/push後にS13-Cレビューを待つ。main/タグ/正式昇格、S14以降の実装、リモート公開は行わない。

# S13-C 公開反映

ユーザー承認に基づき、既存データのバックアップ・復元照合後に0014だけを本番D1へ適用し、承認済み `dcb3ba9` のDashboardを公開した。

- 公開先：[Simulation](https://poketcg-lab.ameotoko.workers.dev/simulation)
- Worker version：`d825a2c0-0c00-43e3-93d8-b0b8a3d7be65`、最新deploymentの配信率100%。直前版は `1636ef8a-1b5f-4d93-a83e-0a26892282a0`。
- 機械結果：[S13_C_DEPLOYMENT_RESULTS.json](../benchmarks/S13_C_DEPLOYMENT_RESULTS.json)

## バックアップと既存データ

公開前の完全SQLを `.wrangler/s13c-release/production-before.sql` に保存した（124,349 bytes、SHA-256 `450045778404d6f5bf48abc1ef95bbae5ccfb82f3b455f836d936f89d74610c8`）。隔離SQLiteへ復元し、integrity/foreign key検査と17表の全行・rowid一致を確認。SQL、復元DB、生行、Time Travel bookmark、認証関連のローカル資料はgit対象外で保持する。

既存アプリ16表の全行、既存31 schema objectは不変。カード145件・登録8版・実カード54戦（個別19＋過去集計35）を保持した。公開後にも既存行とmigration履歴の一致を確認した。

本番のmigration履歴は0001〜0011までだった。0012/0013の内容は既存データに適用済みのため再実行せず、追跡済み0014のSQLと0014の履歴追加だけを実行した。新規4表・2トリガー・1indexが追跡SQLと一致し、foreign_key_check/quick_checkも成功。Simulation4表は空で、合成試験や研究結果を本番へ取り込んでいない。実カード成績には合算しない。

## 認証・公開後確認

`wrangler deploy --config wrangler.production.jsonc --keep-vars` で公開。Secret値は取得・更新せず、6件のSecret名/type、DB/ASSETS binding、直前版のruntime設定が公開後と一致することを照合した。Accessポリシーの変更操作は行っていない。ポリシー全体をAPIで取得して比較したという意味ではない。

公開前後の10経路（画面・既存API・Simulation一覧/取込・PWA資産）はすべて未認証で同じAccessへ302転送。ブラウザーでも既存Cloudflare Accessログインを確認した。認証済みブラウザーセッションがないため、ログイン後の本番画面操作・取込は未確認。ローカルで承認済みの認証/E2E検証と、この本番の未認証保護確認を区別する。

今回Dashboard25/25、型検査、Lint、build、本番設定のWrangler dry-runを再確認した。buildの既存chunkサイズ警告は残る。承認済み実装時のSimulator332/332＋専用4/4、E2E8/8は既報の結果であり、今回の本番ログイン後操作の結果ではない。

正式AI A・評価式・重み・ルールrevision5・レシピを変更していない。追加強さ比較0戦、S12累積4955.549秒、C条件付き推薦を維持。mainマージ・タグ・課金設定変更・S14以降の実装は行っていない。

## 復旧時の注意

Workerだけを戻す場合は直前版を指定する。新しい空のSimulation表は旧Workerの既存機能に影響しない。DB全体の復元は公開後のユーザー更新を失う可能性があるため、自動実行しない。バックアップは隔離環境で確認し、必要な復旧範囲を先に特定する。

手法参照：[D1 export](https://developers.cloudflare.com/d1/best-practices/import-export-data/)、[Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/)、[Wrangler Worker commands](https://developers.cloudflare.com/workers/wrangler/commands/workers/)。

# D4公開作業（進行中）

- 指定CloudflareアカウントへのOAuth接続を確認。
- ユーザー指示により公開用Accessの許可対象を当面1名とする。アプリ側は1名または2名の明示的許可リストに対応、許可外を拒否。対象メールは公開用秘密設定にのみ設定する。
- リモートD1 poketcg-production をAPACに作成済み。マイグレーション0001〜0009を適用、ローカルの13業務テーブルと全行内容のハッシュ比較が一致。6レシピ・141カード・38戦を確認。認証セッションは移行していない。
- Worker poketcg-lab を配置済み。wrangler.production.jsonc にリモートD1 bindingを設定。workers.dev=false / preview_urls=false / routesなし。配置時出力 No targets deployed。認証設定が不完全な場合は503を返す。
- Access無料プラン設定はユーザーが完了報告。WorkerのAccess設定（全トラフィック、指定メール1名、Allow）をユーザーの管理画面で確認済み。アプリAUDを確認し、Cloudflare認証リダイレクトからチームissuerを確認。
- Accessポリシー適用確認後、Worker側の設定不足時503の状態で公開URLを有効化。未認証リダイレクトとRSA署名鍵エンドポイントを確認し、AUTH_MODE/issuer/AUD/HTTPS origin/メール許可リストの5つを秘密設定に登録済み。公開URL: https://poketcg-lab.daichiono-727.workers.dev 。preview URLsは無効。
- 1名限定対応の単体テスト13件、型検査、Lint、ビルドは成功。公開URLの未認証9ルートと偽造JWTの拒否を実環境で確認済み。認証後のテストと公開画面を確認中。次Phase開始は保留。
- D1 Time Travelの現在ブックマークをread-onlyで取得済み。復元は実行していない。

## 公開時の署名鍵取得エラーと第39戦（2026-12-19）
- 公開WorkerのJWKS取得でネットワークエラーが発生。署名検証は必須のまま、公式issuerからHTTPSで取得したRSA公開鍵を7日間の期限付きでフォールバック登録。正常時はライブJWKS優先、通信失敗時のみ同じissuer・kidで期限内の鍵を利用。署名不一致、許可外メール、期限切れ、異なるAUDは拒否。公開鍵の期限は2026-12-26 23:02頃（JST）。node scripts/refresh-access-jwks.mjs と node node_modules/wrangler/bin/wrangler.js secret bulk .wrangler/production-jwks.local --config wrangler.production.jsonc で更新する。恒久的なネットワーク問題は引き続き確認が必要。
- 第39戦をShared/seed/match-39.jsonおよびdashboard.json、交換fixture、ローカル・リモートD1の0010へ反映。35戦集計と4個別戦、総勝敗各39、全6レシピ・版不変。DB比較で一致、ガイドは仮説。PC・スマホE2E4件、単体15件成功。

## 第40戦・公開認証結果（2026-12-19）
- ユーザーより公開Dashboardにログインできたとの報告あり。Edge経由の実認証後表示をユーザーが確認。自動化した実環境ログイン後のスクリーンショットは未取得。
- 第40戦と2件の考察ガイドをローカル・リモートD1へ適用。両環境のデッキ・版・レシピ・集計・対戦・タグが一致。40戦（35集計＋5個別）、総勝敗各40。ローカルPC・スマホE2E4件、単体16件成功。

- 2026-12-20：アカウントのサブドメインを ameotoko に変更。Workerの APP_ORIGIN を https://poketcg-lab.ameotoko.workers.dev に更新し、既存のAccess設定を維持。ユーザーがEdge・スマートフォンでログインとPWAの動作を確認し、移行完了を承認。


## デッキ表示名の修正（2026-12-22）

ユーザー指示により、本番D1のwaterデッキのshort_nameを「ヒトデマン」から「イルカマン」、nameを「イルカマン：メガスターミー＋イルカマン」に修正。変更前のID・両名称の完全一致を条件とする0012_water_display_name.sqlを直接適用し、更新1件と再読込した名称を確認した。レシピ・版・対戦記録・Access設定は変更していない。Shared seedは既に正しい名称で、変更不要。SQLは再適用時に変更0件となる。

## ルカリオZ Ver2.2（2026-12-23）

ユーザー指示で本番D1バックアップ後、0013を直接適用し、前後12テーブルを照合。旧データと既存50戦を保持、新版0勝0敗を確認。画面更新をデプロイ済み（1636ef8a-1b5f-4d93-a83e-0a26892282a0）。既存D1/Access/Secretsを維持。[入力・ガイド・検証・再現手順](LUCARIO_V22.md)。

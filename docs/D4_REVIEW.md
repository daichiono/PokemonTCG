# Phase D4 レビュー報告（2026-12-19）

Phase 0 / D1 / D2 / D3 はレビュー承認済み。D4は認証・アクセス制御・PWAのローカル実装と検証を完了し、レビュー待ち。

## 実装
- AGENTS.md / 正式仕様の承認状態更新。旧水の表示名をスターミー、新水をイルカマンに変更。既存の deck_id・版ID・対戦参照は保持。
- ローカル認証：メンバー1/2のランダムなアクセスキーを初回生成。資格情報のハッシュ、8時間セッション、HttpOnly / SameSite=Strict Cookie、ログアウトでDBセッション失効。HTTPS時はSecure。
- Workerの全ルート先行実行、未認証画面はログインへ誘導、APIは401、同一オリジン以外の書込は403、秘密設定不備は503。D3管理操作の監査ログにactor_idを追加。WranglerのローカルExplorer/Observabilityを無効化。
- Access実環境向けに設定したチームissuer、AUD、HTTPS origin、許可メール2名、RS256署名・鍵ID・期限などを検証するWorkerコードを実装。JWKSは設定済みチームから取得。秘密設定は .dev.vars.example の雛形を参照。公開初期値は workers.dev=false、preview_urls=false、ダミーD1 ID。
- PWA：manifest、192/512/maskable/Apple Touchアイコン、インストール導線、network-only service worker。Cache Storageへのデータ保存・オフライン書込を行わず、接続案内を表示。
- ローカルD1マイグレーション 0007〜0009をレビュー用DBに適用。既存6デッキ60枚、35戦集計＋3戦を確認。

## テスト結果
- TypeScript / ESLint / Viteビルド成功。
- JS単体13/13（既存データ7件＋認証6件）。署名付きテストJWTでAccessの2名許可、第三者、期限・issuer・audience・署名不一致、鍵取得失敗、設定不備、Origin違反を確認。実Cloudflare Accessへの接続は未実施。
- Python 3.12 Shared契約検証成功。
- D1/D2回帰E2E 4/4、D3回帰E2E 2/2、D4 E2E 4/4（PC 1440px・スマホ375px）。
- D4：未ログイン画面リダイレクト、13読取/エクスポートAPIの拒否、匿名書込拒否、偽造ヘッダー不許可、第三者・誤キー拒否、2名のログイン、Cookie属性、他Origin書込/ログアウト拒否、セッション失効後の再利用拒否、正しいmanifestと画像、service worker制御、Cache Storage空、オフライン画面、通常Edgeプロファイルのインストール適格性（CDPエラー0件）。
- 既存実データ：未認証401、認証200、スターミー/イルカマン表示、6レシピ各60枚、38戦。開発Explorerルートは未認証で302。
- 実機iOS SafariやAndroidのホーム画面追加は未確認。Edge通常プロファイルのインストール適格性を検証し、OSへの実インストールは未実施。

## 画面
- PC [ログイン](screenshots/d4-pc-login.png) / [ログイン後](screenshots/d4-pc-dashboard.png)
- スマートフォン [ログイン](screenshots/d4-mobile-login.png) / [ログイン後](screenshots/d4-mobile-dashboard.png)

## ローカルレビュー
ルートで pnpm db:seed → pnpm auth:setup → pnpm build → pnpm dev。http://127.0.0.1:8787 。初回生成した2名分のアクセスキーをローカルの .wrangler/auth/credentials.local で確認する。キー・セッション・秘密変数ファイルはGitの対象外。環境ファイルは .wrangler/auth/local-auth.env。認証ファイルの再生成や削除は通常不要。
バックアップはサーバー停止中に .wrangler/d2-final をコピーする。認証ファイルは別途保管する。復元されたローカルセッションを失効させる場合は、サーバー起動前にローカルD1で DELETE FROM local_sessions を実行する。JSONデータアーカイブに認証セッションは含まれない。

## 公開前の残課題（別途承認後に実施）
- Cloudflare実環境のAccessアプリ・正規HTTPSホスト・チームissuer/AUD・許可メール2名の設定、実トークン・未認証・許可外・ログアウトの確認。
- リモートD1の作成と移行・バックアップ、無料枠の最新条件、独自ドメイン要否とAccess適用可否を検証。保護条件を満たしてから公開承認を得る。
- 実機PC・スマートフォンのホーム画面追加と起動確認（ループバックアドレスはPC内のみ）。
- JSバンドルサイズ警告、カード印刷版と割当、全データアーカイブ復元画面は後続課題。Simulator本体は未着手。

技術参照： [Cloudflare Access JWT validation](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/authorization-cookie/validating-json/)、[Workers static assets binding](https://developers.cloudflare.com/workers/static-assets/binding/)、[PWA installability](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable)。

Cloudflareの実環境変更・リモートD1・公開・課金は実施していません。レビューまで停止。

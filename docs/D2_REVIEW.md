# D2 レビュー報告

- Phase 0 / D1は承認済み。D3デッキ管理仕様を追記。
- WranglerローカルD1、3マイグレーション、141仮カードID、6レシピ各60枚、35戦集計＋個別3戦。所持数初期値はnull。
- API: /api/snapshot, /api/cards, /api/decks, /api/decks/:id, /api/versions/:id, /api/matches, /api/stats, /api/guides, /api/inventory, /api/export, /api/import。所持数PATCHと交換JSON復元POSTは同一オリジンのみ。
- 画面: ホーム・デッキ・対戦をD1読取に変更し、カード名検索、カテゴリ絞込、枚数保存、JSONダウンロード・差分復元を追加。
- 型検査・Lint・ビルド成功。既存データテスト7件成功。PC/スマートフォンE2E4件成功。ローカルD1の保存、再読込、負数拒否、同一オリジン拒否、交換JSON Schema/hash、復元、重複拒否を確認。
- 画面: [PCカード管理](screenshots/d2-pc-inventory.png)、[スマートフォンカード管理](screenshots/d2-mobile-inventory.png)。
- 起動: pnpm db:seed → pnpm build → pnpm dev。http://127.0.0.1:8787。停止後 .wrangler/d2-final をバックアップ可能。実運用認証・リモート作成・公開は後続。
- 残課題: 未確認カードの印刷版確定と在庫割当、完全なカードマスター編集、異なるスナップショットの統合、D3の新規デッキ登録・複製・版管理・対戦登録、Safari実機でのD2確認。交換復元は同一マスターの所持情報のみ。JSバンドルサイズ警告あり。
- D2レビューまで停止。

# PokeTCGDashboard

React / TypeScript / Vite / Cloudflare Workers / D1。ルートで `pnpm build` → `pnpm dev`、http://127.0.0.1:8787 。初回環境の準備と検証は [ルートREADME](../README.md) を参照してください。

S13-Cは0014 migration・公開反映済みです。[公開検証](../PokeTCGSim/docs/S13_C_DEPLOYMENT.md)。実カード成績・所持・購入・レシピは既存領域、`/simulation` は専用保存・集計です。[Simulation操作](../PokeTCGSim/docs/S13_C_DASHBOARD.md)。既存Access認証を維持します。

今回の整理・mainマージで追加migrationや本番デプロイは行いません。クラウド人間対戦は未公開です。[旧履歴](../docs/history/DASHBOARD_README_HISTORY.md) / [次回開始位置](../HANDOVER.md)。

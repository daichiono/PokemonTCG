# Pokémon TCG Lab

ローカルSimulatorと、認証付きDashboardでデッキ版・対戦成績を管理するプロジェクトです。

- [Simulatorの起動・操作](PokeTCGSim/README.md)：手動対戦、AI観戦、保存版比較、教師記録、行動後Coaching。
- [Dashboardの起動・操作](PokeTCGDashboard/README.md)：実カード成績とSimulationを専用領域に分離。
- [次回の開始位置](HANDOVER.md)：クラウド実装は保留中。
- [開発制約](AGENTS.md)・[整理と回帰結果](docs/MAIN_INTEGRATION.md)。

## Dashboardをローカルで起動

Node.js 24、pnpm 11.25.0と既存依存環境を使用します。初回のみ `pnpm install --frozen-lockfile`、`pnpm db:seed`、`pnpm auth:setup` を実行します。既存DB・認証ファイルを消さずに `pnpm build` → `pnpm dev`。URLは http://127.0.0.1:8787 。終了はCtrl+C。

## 検証

`pnpm test`、`pnpm typecheck`、`pnpm lint`、`pnpm build`、`pnpm test:e2e`、`pnpm test:d3`、`pnpm test:d4`。Simulatorは既存Python環境で `python -m unittest discover -s PokeTCGSim/tests -v`。

正式仕様は [設計v3](PokemonTCG_Codex_Design_v3.md) と [AI設計v4](PokemonTCG_AI_Design_v4.md)。過去の進捗・旧操作例は [履歴](docs/history/ROOT_README_HISTORY.md) に退避しました。旧記述の「未実装」「レビュー待ち」は当時の状態です。完了済みの学習・研究runnerを再実行しないでください。

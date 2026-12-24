<!-- Historical record; current instructions are in root AGENTS.md / HANDOVER.md. Relative links rebased. -->

S13-Cは承認後に0014 migrationと本番公開を完了しました。既存データをバックアップ・隔離復元照合し、実カード54戦/8版と認証を保持しています。[公開検証](../../PokeTCGSim/docs/S13_C_DEPLOYMENT.md)。以下の本番未変更・公開保留は公開前の履歴です。

# 最新：S13-C Simulation専用ページ

`/simulation` でローカルSimulatorの「Dashboard用JSON」をプレビュー確認して取り込みます。実カード表・履歴・所持・購入・レシピへ書き込まず、既存の実戦集計にも合算しません。専用の不変スナップショット、条件ID/凍結条件の矛盾拒否、差/区間/指標/欠測/指紋/seed表示と再出力を実装しました。[操作と制限](../../PokeTCGSim/docs/S13_C_DASHBOARD.md)。

ローカル起動は従来の `db:seed`（追加0014を含む）→build→dev。今回のmigration/操作検証は隔離ローカルDBで行い、通常の永続化DBや公開D1は変更していません。公開反映はレビュー後の別作業です。旧交換1.1・実カードbackup1.2は維持し、Simulationは比較ごとの専用再出力で保存します。

単体25/25、型/Lint/build、認証/PWA/Simulation E2E6/6、管理E2E2/2成功。1比較20,000視点・payload8MiBの上限を超えた入力は切り詰めず拒否。S14以降は未着手です。以下は過去の記録。

# PokeTCGDashboard

Phase D4。ローカルD1を正本とするWorkers＋Reactアプリ。ルートで pnpm db:seed → pnpm build → pnpm dev。http://127.0.0.1:8787 。ローカルメンバー（アクセスキーは .wrangler/auth/credentials.local）でログイン。

ホーム、デッキ一覧/詳細、対戦記録、カード・所持管理、交換JSON、デッキ登録・複製・版管理、対戦登録・編集・取消、分析、ガイド、購入管理。Cloudflare公開は保留。詳細はルートREADMEと docs/D4_REVIEW.md。

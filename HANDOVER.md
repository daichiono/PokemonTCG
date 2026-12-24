# 引継ぎ：ローカル機能を維持してmainへ統合

2026-12-24、ユーザーはクラウド実装を次回へ延期し、整理・mainマージ・リモートpushを明示承認。クラウド対戦環境の実配備・課金・設定変更は別承認待ち。

ホームのスターミー非表示はユーザー承認後に公開済み。[公開検証](docs/HOME_STARMIE_DEPLOYMENT.md)。認証Secret/binding/runtime、既存DB21表の全行とschemaを維持。クラウド対戦の配備承認とは分離する。

## 次回はここから

1. [Cloudflare Free binding確認](PokeTCGSim/docs/S14_CLOUDFLARE_FREE_BINDING_CHECK.md)を読む。現契約Free/$0は管理画面確認済み、federated bindingのFree資格は未確定。Paid必須とも断定しない。登録・配備での試験は資源作成承認後。
2. [M2-B準備](PokeTCGSim/docs/S14_M2_B_PREPARATION.md)と[未実行配備計画](PokeTCGSim/docs/S14_M2_B_DEPLOYMENT_PLAN.md)から再開。東京min0/max1、初期10戦/月・6000要求、処理30k秒/月、原本6GiB/backup8GiB全期間、private download8GiB/月。control/入口はdisabled。
3. Linux実行、Google IAM/Cloudflare連携、実保存・復旧、実費、スマホGUIと教師export/importは未受入。クラウド資源・課金・OS・本番設定変更を事前承認する。月1000円目標、予算通知は課金停止ではない。

## 維持する状態

Simの版比較・詳細分析・人間記録・Coaching・収集支援GUIを維持。DashboardのS13-Cは公開済み、認証・0014・実カード54戦/8版を変更しない。mainへのpushで本番deployは実行しない。

正式AI A、C条件付き推薦、評価式・重み・カード効果r5・レシピ不変。教師原本不足のため学習未実行。実カード/Simulation/教師は分離。既存180DB/AI94を保持し、S12予算4955.549秒を維持。旧seed・完了runnerを再実行しない。

[今回の整理と検証](docs/MAIN_INTEGRATION.md)、[開発規約](AGENTS.md)、[過去の引継ぎ全文](docs/history/HANDOVER_HISTORY.md)。履歴内の未承認・main禁止は当時の状態で、最新の明示承認を優先する。

# 次回引継ぎ：S14-M2-B クラウド実装の再開

2026-12-24。ユーザーはホームのスターミー非表示の公開反映を確認済み。次回は **Cloudflare Freeでの認証経路確認と、最小配備計画の具体化（S14-M2-B-1）** から再開する。

**[現在の状態・残課題・作業順・必要承認の正本](PokeTCGSim/docs/S14_CLOUD_RESUME.md)**

- mainへ統合・push済み。Simの版比較/分析/教師記録/Coaching/収集支援GUI、Dashboardの実カード/Simulation分離は維持。
- ホーム更新db7cea3は公開済み。Worker version 6fc2a35a-cc5f-474b-b5ef-425261699c4a、認証Secret/binding/runtimeとDB21表不変を確認。公開時snapshotは6デッキ/8版、個別20＋過去35＝55戦。[公開検証](docs/HOME_STARMIE_DEPLOYMENT.md)。
- Cloud Run東京の最小APIと要求/保存枠はローカル実装済み。gateway未接続、quota D1/Google資源未作成、controlはdisabled。実Linux/実IAM/実保存・復旧/実費/スマホ画面・教師交換は未受入。
- 現契約Free/$0を確認済み、federated Cloud Run bindingのFree資格は未確定。Paid必須とも断定しない。資格不明は配備保留、Paid必須なら変更せず停止する。
- 初期10ゲーム予約/月・6000要求/月・30000処理秒/月、原本6GiB/backup8GiB全期間。通常203〜334円/月等は条件付き旧モデルで請求保証ではない。
- 資源作成・課金・IAM新設・本番gateway接続・OS変更は別承認待ち。今回のホーム公開承認はクラウド対戦配備へ流用しない。
- 正式AI A/C条件付き推薦・式/重み/効果r5/レシピ/既存認証不変。学習・追加研究なし。既存180DB/AI94、旧seed/保持成果、Laptop安全制約を維持する。

参照：[開発規約](AGENTS.md)、[main統合と回帰](docs/MAIN_INTEGRATION.md)、[Free確認](PokeTCGSim/docs/S14_CLOUDFLARE_FREE_BINDING_CHECK.md)、[M2-B準備](PokeTCGSim/docs/S14_M2_B_PREPARATION.md)、[未実行配備計画](PokeTCGSim/docs/S14_M2_B_DEPLOYMENT_PLAN.md)、[過去の引継ぎ全文](docs/history/HANDOVER_HISTORY.md)。履歴中のmain禁止・後続未承認等は当時の状態であり、最新ユーザー指示を優先する。

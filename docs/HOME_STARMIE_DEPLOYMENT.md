# ホームのスターミー非表示：公開反映

2026-12-24、ユーザーの公開承認に基づきdb7cea3を既存 [Dashboard](https://poketcg-lab.ameotoko.workers.dev/) に反映した。

- 現行version：6fc2a35a-cc5f-474b-b5ef-425261699c4a、配信率100%。旧version：d825a2c0-0c00-43e3-93d8-b0b8a3d7be65。
- ホームの対面表・勝率グラフ・注記からスターミーデッキを除外。該当デッキの対戦がある場合もホームの最新記録には出さない。デッキ一覧・詳細・対戦記録・集計データを削除しない。
- 変更された公開資産はindex.htmlとJS bundleの2件。Worker本体etagは一致、Secret6件を含むbindingとruntime設定も一致。既存Accessの設定変更は行っていない。
- --keep-varsで配備。DB migration/SQL書込/レシピ変更/Secret更新は実施していない。配備前後のD1 exportを隔離SQLiteへ復元し、integrity/foreign key成功、schemaと全21表の全行が一致した。
- 未認証6経路（ホーム、デッキ、snapshot、backup、Simulation画面/API）は前後同じAccessへ302。ログイン後の本番画面操作は未確認。ローカル同一buildのPC1440px/スマホ375px E2E4/4、Node31/31、型/Lint/build成功とは区別する。

[機械結果](HOME_STARMIE_DEPLOYMENT_RESULTS.json)。生SQL・認証設定の読取結果・配備ログは.wrangler/home-starmie-releaseに保持し、Gitには含めない。クラウド対戦環境の資源・課金・プラン・OS変更、学習は行っていない。

Worker rollbackが必要なら上記旧versionを指定する。DB復元は不要で、ユーザー更新を失う恐れがあるため自動実行しない。

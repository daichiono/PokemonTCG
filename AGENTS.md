# Pokémon TCG Lab 開発規約

## 現在の状態と承認

- S14-M2-B未配備準備まで承認済み。2026-12-24ユーザーは整理、mainマージ、リモートpushを明示承認。通常commit/push可。正式AIの昇格、タグ作成、追加学習・探索研究は承認されていない。
- SimとDashboardの動作、既存認証、AI・式・重み・ルールrevision5・登録レシピを維持する。実カード成績、Simulation、教師データを分離し、既存保存物との互換性を守る。
- 次回は[クラウド再開要約](PokeTCGSim/docs/S14_CLOUD_RESUME.md)のS14-M2-B-1（Free認証経路/最小配備計画）から再開。資源作成・課金・プラン変更・本番設定・OS変更は別途承認待ち。今回のmain pushをデプロイ承認と扱わない。
- Cloudflare Free/$0は管理画面確認済み。Cloud Run用federated bindingのFree資格/Paid必須は未確定。確認できるまで配備保留。Paidへ自動変更しない。

## 保存・再現・資源の保護

- 正式AI Aのまま、Cは対応レシピ限定の条件付き推薦。AI94ファイル、既存180DB、旧成果指紋を保持する。
- 研究/機能用seedは再利用しない。完了済み --run/resume、旧凍結audit、学習、GAを実行しない。追加0戦のreport/verifyを使う。旧ソースガードを緩和しない。
- S12累積4955.549/7200秒は不変。最大4worker/4096MiB/Below Normal、連続50分目安・10分冷却というLaptop制約を維持する。学習・大量Simulationは禁止中。
- dataと .wrangler 内には正本へのjunctionがある。再帰削除禁止。DB、教師原本、リプレイ、backup、保持zip、依存環境、認証情報を整理対象から除外する。
- 秘密、DB、非公開リプレイ、生ログをcommitしない。既存Accessを変更しない。クラウド入口/controlはdisabledを維持する。

## 参照

- [現在の引継ぎ](HANDOVER.md)、[整理・検証](docs/MAIN_INTEGRATION.md)。
- [S14-M2-B準備](PokeTCGSim/docs/S14_M2_B_PREPARATION.md)、[配備計画](PokeTCGSim/docs/S14_M2_B_DEPLOYMENT_PLAN.md)。
- [研究・承認・使用済みseedの全履歴](docs/history/DEVELOPMENT_HISTORY.md)。履歴中のmain禁止・後続工程未承認などは当時の制約であり、最新ユーザー指示を優先する。ただし保存指紋・seedの再利用禁止は引き続き有効。

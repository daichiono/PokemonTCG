# S14-C 模倣による行動評価補正：未学習の独立候補基盤

S14-B承認後の指示に基づき、既存要件と教師データの蓄積を確認した。作業フォルダー内で確認できた人間教師原本は0件。データ不足のためS14-Cの学習は実行せず、データ監査・分割・特徴抽出境界・未学習候補の管理までを実装した。学習済みAIや強さの改善を得たという成果ではない。

## 人間のプレイが必要

S14-Aの「人間の判断記録」で本人の同意を確認し、手動対戦または人間対AI練習の人間側の操作を記録する。AIが選んだ手、合成テスト、Simulation集計、Coachingの提案を人間の教師へ代用しない。人間が勝った対戦の全判断を最善手にも変換しない。

初期収集ではCoachingを見ずにプレイする。Coachingを要求するとS14-Bがその対戦の教師収集を停止し、支援後の未支援扱いを拒否する。助言前に記録された判断は保持される。監査も支援要求時刻以降の記録を除外する。時刻はローカル時計を前提とし、本人申告や実際の人間操作を第三者へ証明する署名/認証の仕組みではない。

Git対象外も含め作業フォルダーを調べるが、`.git`、`.wrangler`、依存パッケージ、テスト結果などのキャッシュ/保持checkoutを除外し、symlink/junctionを辿らない。別フォルダーに保存した原本は今回の0件確認に含まれない。CLIの `--root` または原本パスで明示的に確認できる。公開要約/本人許可観測JSONは原本の再実行検証情報が不足するため、学習入力にはしない。

## 読取監査

```powershell
python -m poketcgsim.cli imitation-inventory
python -m poketcgsim.cli imitation-audit --permit-private
python -m poketcgsim.cli imitation-audit human.ptcgteach.sqlite3 --permit-private
python -m poketcgsim.cli imitation-plan --permit-private --output candidate.ptcgimit.json
```

原本をread-onlyで開き、隔離SQLiteバックアップを作って既存S14-Aの形式・指紋・hash・合法候補・選択行動の再実行・許可観測を検証する。原本への書込やmigrationは行わない。監査中の原本更新を検出した場合は対象へ固定せず保留する。不正/復元不能なファイルがあればデータゲートを閉じる。監査集計には局面・手札・行動内容・個人名を出力しない。

対象は現行5 familyの `simulator_human` / `live_simulator` / `observed`。まずmainフェーズで2候補以上ある実選択に限定し、初期配置・必須1候補・検索などの内部選択、実カード欠測、全情報閲覧、同意撤回、訂正/誤操作/不明/除外レビュー、支援要求後を除く。レビューの代替手で元の実選択を置換しない。

同じ観測・本人・対戦での再選択/コピーは1件にまとめる。同じ境界に異なる選択が記録された場合、都合のよい方を選ばず双方を保留する。同一split_groupの隣接判断・両プレイヤー・分岐・別セッションは同じ集合へ置く。

## 学習用途への同意

従来の収集同意はローカル捕捉と明示出力の同意であり、模倣学習への利用許可として自動流用しない。今後、対象本人の人間由来・未支援記録という申告と研究利用許可を別のローカルmanifestで指定する。本人に許可を得ずに他人の対象を追加しない。申告を検証する本人認証ではない。

```json
{
  "schema": "s14c-training-consent-1",
  "grants": [{
    "session_id": "teaching-statusで確認した対象セッションID",
    "actor": 0,
    "source": "human_unassisted",
    "scope": "imitation-research",
    "granted": true,
    "at": "2026-12-24T00:00:00+00:00"
  }]
}
```

例の日時/IDをそのまま使わず、本人が許可した時点の情報で `consent.ptcgimit.json` に保存する。actorは0=P1、1=P2。両者を使う場合は各対象を別entryにする。`--consent-manifest consent.ptcgimit.json` で監査へ渡す。欠如/false/撤回した対象は利用せず、原本の収集同意も有効である必要がある。撤回後はmanifestを更新して監査・計画を作り直す。古い計画は継続使用しない。現時点では学習機能自体を提供していない。

## データゲート・分割

初期ゲートは有効な選択1000件・独立30対戦以上。train/validation/holdoutに20/5/5対戦以上、600/100/100選択以上を必要とする。現行5 family各3対戦以上、各分割にも各familyを最低1対戦含める。デッキをまとめて一時期だけ収集せず、収集時期が分割を跨いで重なった場合もゲートを閉じる。

対戦の最初の有効判断時刻で順序を固定し、末尾の各約1/6（最低5対戦）をvalidation/holdoutへ置く。全分岐を同じ対戦に保ち、各集合の実際の収集期間が重ならないことも確認する。30対戦未満では仮のtrain/holdoutへ小標本を割り振って準備完了と呼ばない。

これは工学的な最低目安であり、学習に十分な統計量、プレイヤー技能、構築への一般化、正式昇格を保証しない。既存正式ゲートは緩和せず、結果を見て本数や閾値を下げない。プレイヤー別保留や実カードとの差、学習済み候補の独立性能評価はS14-D/Eで別設計する。今回ゲート通過データはない。

## 独立候補の状態

新規 `imitation/` は既存agents/と分離した。基準は承認済みC `s11i-2a1e18957f71dfaf`。許可観測から既存Cの点数/要素ベクトルと既存の勝利/重大危険回避の適格集合を読取抽出する。式・係数・既存の安全処理は変更しない。将来の補正も合法集合・既存保護を守る契約とする。

候補IDは `s14c-untrained-*`、statusはuntrained、parametersはnull、inference_enabledはfalse。正式AI一覧やGUI/対戦runnerへ登録しない。未学習候補のchooseは明示エラーで、黙って基準AIとして実行しない。学習・損失最小化・補正推論・学習済みパラメーター保存の機能は今回は実装していない。データゲートが将来通過しても、それだけで学習/正式利用は開始しない。

個人用監査/同意/候補計画は `.ptcgimit.json`、専用領域は `data/imitation/` とし、Git/公開Dashboardへ自動送信しない。教師原本、Coaching支援履歴、Simulation、実カード成績とは別に保持する。正式A・既存式/重み・ルールrevision5・レシピ・認証設定・本番DB/Workerは不変。追加研究対戦・S14-D以降・main/タグ/正式昇格は実施せず、基盤のレビューを待つ。

## 検証結果

全体395/395（217.358秒、専用23件を含む）、Dashboard25/25、型/Lint成功。旧180DB/AI94ファイル・S14-A/B収集/Coaching/UIソースと形式は不変。 合成試験で同意の区別、原本byte不変、Coaching時刻、重複/相反ラベル、時期/対戦分離、旧Cの勝利/重大危険回避の適格集合、未学習候補の推論拒否を確認した。合成試験を人間教師として学習したものではない。

機械結果：[S14_C_DATA_AUDIT.json](../benchmarks/S14_C_DATA_AUDIT.json)、[S14_C_ACCEPTANCE.json](../benchmarks/S14_C_ACCEPTANCE.json)、[S14_C_VALIDATION.json](../benchmarks/S14_C_VALIDATION.json)。s14c_acceptance.pyは既定で追加0戦の監査/照合だけ、--writeはS14-Cの集計報告のみを更新する。旧S12/S13/S14-A/Bの凍結成果や完了済み実行を上書きしない。

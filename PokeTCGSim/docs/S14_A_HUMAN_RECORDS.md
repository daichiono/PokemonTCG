# S14-A 人間のプレイング記録・教師データ収集

S13-C公開承認後の指示に基づき、既存[S14要件](S14_DATA_COACHING_REQUIREMENTS.md)のローカル収集を実装した。人間の選択を「観測された選択」として記録する。最善手や勝敗からの正解ラベルは作らず、AIへの助言・学習・補正は行わない。

## 操作

手動対戦または人間対AI練習の「人間の判断記録」を開き、収集するP1/P2本人の同意をチェックして新規ファイルを指定する。既定は収集なし。AI側、全情報閲覧済みの履歴、閲覧だけのリプレイでは開始できない。開始後の操作だけを収集し、過去のリプレイを人間教師データへ変換しない。

停止後も判断ごとに保存済みのSQLiteは残る。同じ対戦のリプレイを保存・復元して「ここから対戦」に戻り、教師記録を開いて対象本人の同意を確認すれば収集を再開できる。異なる対戦・版・AI主体、撤回済み同意では再開を拒否する。巻戻しで同じ手を再選択しても別の判断IDを作り、元snapshot/親snapshotと分岐を保持する。

保存失敗時は対戦を維持して収集を停止し、未記録操作があることを表示する。復元できると推測して自動補完しない。検討時間は表示から送信までの経過（離席を含む）であり認知時間ではない。複数対象をまとめて選んだ操作の内部境界は個別検討時間を欠測とする。

## 保存・公開範囲

`.ptcgteach.sqlite3` は既存DB/実カード成績/Simulation結果とは別のローカルファイル。セッション・判断・対戦の分割グループ、入力由来、ルール/効果/AI/レシピ指紋、手番・先後、本人の許可観測、合法候補、選択、時刻・欠測、適用前後、分岐を保持する。山札順などの再実行原本はローカルに限定し、出力へ含めない。本人がそれまでに置いた既知トップ情報は選択時点までのprefixだけから記録する。後から分かったカードは観測へ追加しない。

検証原本には両者の手札・山札順・サイドを含む。Git対象外の専用拡張子を使い、ネットワーク・公開Dashboard・バックアップ1.2への自動送信/混入は行わない。OSのユーザー権限でファイルを管理する。暗号化や第三者改変への署名証明を提供するものではないため、共有フォルダーを避ける。APIキー、個人名、自由な個人メモは収集しない。

- 公開要約：手番、行動種別、分岐、ラベル・レビューだけ。手札、候補、選択カード/対象、レシピ、原本局面を除く。
- 本人許可観測版：本人手札・許可された検索情報・合法候補・実選択を含む。出力ごとの明示許可と有効な収集同意が必要。原本の相手手札・山札順・サイド・RNGは含めない。

既存ファイルは自動上書きしない。公開要約も個人識別情報を入力する場所ではない。収集を撤回すると以後の追記と本人許可観測版の出力を拒否する。すでに作成した出力やリプレイ原本は別ファイルなので、必要ならユーザーが削除する。

## CLI・レビュー

```powershell
python -m poketcgsim.cli teaching-status human.ptcgteach.sqlite3
python -m poketcgsim.cli teaching-verify human.ptcgteach.sqlite3
python -m poketcgsim.cli teaching-export human.ptcgteach.sqlite3 public.ptcgteach.json
python -m poketcgsim.cli teaching-export human.ptcgteach.sqlite3 private.ptcgteach.json --teacher --permit-private
python -m poketcgsim.cli teaching-review human.ptcgteach.sqlite3 <判断ID> --label self_review --reason uncertain --confidence low
python -m poketcgsim.cli teaching-review human.ptcgteach.sqlite3 <判断ID> --label corrected --reason misclick --alternative 0
python -m poketcgsim.cli teaching-review human.ptcgteach.sqlite3 <判断ID> --label exclude --reason missing_context
python -m poketcgsim.cli teaching-revoke human.ptcgteach.sqlite3
python -m poketcgsim.cli teaching-delete human.ptcgteach.sqlite3 --confirm-delete
```

候補番号は本人許可観測版の `legal_actions` の0始まり。本人レビュー/第三者レビュー/修正/除外を追記し、元の観測・選択を置換しない。レビュー主体は入力者の申告であり本人確認ではない。コメントは定型理由と不明・確信度で記録する。除外された判断は将来の学習候補にしない。実際の学習は未実装。

CLIの削除は指定した専用ファイルだけを削除する。復元不能になるので必要な出力を確認してから明示オプションを使う。OSが未使用領域からの完全消去を保証するものではない。

## 実カード由来・限界

```powershell
python -m poketcgsim.cli teaching-physical-missing physical.ptcgteach.sqlite3 --consent --actor 0 --turn 3 --first 0 --action-kind attack
```

この入力は別source `physical_manual` の構造化された事後記録であり、観測・合法候補・レシピ版・対象・再現範囲が不足する。欠測をnull/空集合として隔離し、教師候補にしない。完全な実カード局面入力/動画認識/実カード成績への関連付けは提供しない。Simulator内の同意済み人間操作が再実行できる教師候補の収集経路であり、現実の全プレイが記録可能になったという意味ではない。

同一対戦、隣接判断、巻戻し/分岐は共通 `split_group` に固定する。同じ初期局面・レシピでの再収集も保守的に同じ群になる。学習/検証分割やS14-D独立評価へそのまま混ぜず、収集時期・プレイヤー・版の保留も別途設計する。S14-B以降は承認待ち。

正式AI A・評価式・重み・ルールrevision5・レシピ・C条件付き推薦を維持する。新規強さ比較は0戦。Dashboardコード、認証設定、本番D1、公開Workerは変更しない。

## 検証結果

全体352/352（208.536秒、教師専用20件を含む）、Dashboard25/25、型/Lint成功。旧180DB/AI94ファイル不変。初回CLI文字コード1件はUTF-8環境統一後の全体再実行で解消。 合成局面での機能検証であり実ユーザーの教師データは収集していない。追加強さ比較0戦。最終回帰のUTF-8設定は子プロセスにも継承する。

機械結果：[S14_A_VALIDATION.json](../benchmarks/S14_A_VALIDATION.json)、[S14_A_ACCEPTANCE.json](../benchmarks/S14_A_ACCEPTANCE.json)。`s14a_acceptance.py` は既定で追加0戦の読取照合だけを行い、`--write` はS14-Aの機械報告だけを更新する。旧S12/S13の凍結成果や完了済み実行を上書きしない。

# S12：追加カードと登録版の参照確認

ユーザーがマキシマムベルト・ギリーの実装と版比較を承認。ルールrevision5で追加し、正式AI・評価式・重み・登録レシピを維持した。追加のGA・探索調整・カード選択の最適化はしていない。

## 公式根拠と処理

|対象|確認した効果・裁定|適用範囲|
|---|---|---|
|マキシマムベルト|攻撃したポケモンから相手バトル場のexへのワザダメージを50増やす|攻撃側の補正として弱点/抵抗力前に加算。ベンチ/ダメカンには加算せず、ジャミングタワー下では無効|
|ギリー|サポート/スタジアムを合計3枚まで検索。全部同じ分類も可。選択を公開して手札へ移し、山札を切る|0枚/途中終了/3枚確定、同一カードの再選択拒否、サポート使用制限、選択中の保存復元を維持|

根拠：[ベルト公式](https://www.pokemon-card.com/card-search/details.php/card/46820/regu/all)、[ベルトQ&A](https://www.pokemon-card.com/rules/faq/search.php?freeword=マキシマムベルト&regulation_faq_main_item1=all)、[ギリー公式](https://www.pokemon-card.com/card-search/details.php/card/50406/)、[ギリーQ&A](https://www.pokemon-card.com/rules/faq/search.php?freeword=ギリー&regulation_header_search_item1=all)。ギリーのQ&Aでは同分類3枚とレジェンドスタジアム片側の検索を確認した。片側を検索可能にする一般条件はstadium分類で、今回の水/ルカリオに新たなレジェンドカードを追加してはいない。

ダメージ0での計算終了も[公式Q&A](https://www.pokemon-card.com/rules/faq/search.php?page=575&regulation=all)の同種のダメージ加算裁定と照合した。コピー時はコピー元カードではなく、実際の攻撃ポケモンのどうぐを参照。対象選択する通常ダメージは対象がバトル場の場合だけ加算する。

新カード専用9テストで、ex/非ex、弱点/抵抗力、無効化、0ダメージ、コピー、ベンチ/ダメカン/対象選択攻撃、ギリーの分類/枚数/終了/使用時期/非公開境界/再生、4登録版のコンパイルを確認した。研究用Headlessも、旧レシピのCで共有版と同じ勝敗/終局hashになることを確認した。

## 登録レシピと物理印刷版を分ける

本番D1から指定4版のメタデータと採用カード項目だけをSELECTし、60枚・カードID/順序/枚数・登録hashを照合した。Dashboardや元のShared seedは更新していない。読み取った版は `benchmarks/s12-version-recipes.json` に固定した。

- 水1.1：追加ギリーの登録参照にあった[公式コードMRSyXS-LIzT8k-yyyMMM](https://www.pokemon-card.com/deck/confirm.html/deckID/MRSyXS-LIzT8k-yyyMMM/)を取得し、全60枚の名称・数量が登録版と一致した。公式の各印刷版IDも既存効果/新ギリーへコンパイルできた。
- ルカリオ2.2：親2.1の対応を維持し、追加のベルト/トウコ/グラビティーを公式同効果例へ対応。トウコ[48085](https://www.pokemon-card.com/card-search/details.php/card/48085/)と既存実装[49434](https://www.pokemon-card.com/card-search/details.php/card/49434/)、グラビティー[46661](https://www.pokemon-card.com/card-search/details.php/card/46661)と既存実装[48705](https://www.pokemon-card.com/card-search/details.php/card/48705/)を照合した。実行用参照は既存の同効果ハンドラを使う。新しい仮IDの所持印刷版は未確認、全体の公式コードもnull。IDの統合やカード枚数の変更はしていない。

版別参照は `Shared/rules/official-decks/lucario-v2.2.json` / `water-v1.1.json`。実行用の効果参照は、所持しているカードの印刷版が確定したという意味ではない。

## AI・保存物との境界

既存AI94 Pythonファイルのbyte hashとIDを維持。新カード専用の評価項目や重みは追加せず、ギリーは既存の汎用評価、ベルト付属先は既存のどうぐ評価を使う。共有評価器の打点推定へベルト50点を足していない。Fの既存経路実行は共有ルールの新効果を利用するが、起動条件・探索予算を変更していない。この差を構築比較の限界として記録する。

レシピ版キーをAIへそのまま渡すとwater/lucarioの既存方策名と異なるため、研究用Headlessのコピーで版キー→既存family名の対応だけを追加した。共有HeadlessとAIを変更せず、新旧同型で相手側の旧レシピを維持する。S13のDashboard連携や任意版選択UIは実装していない。

旧164DBは読取整合/byte不変、現revisionでの再開拒否を確認。revision4の98DBは保持した9a96aba＋byte同一ソースで条件照合した。既存66DBは以前の旧コード照合結果を保持し、今回もbyte不変と再開拒否を確認した。旧結果を新カード入り対戦の成績へ合算しない。

全体回帰291/291（213.828秒）、Dashboard18/18、型/Lint/build、375/1440px E2E4/4が成功。初回全体回帰の1件はrevision4固定の期待値のみで、期待5と旧4の拒否を追加して解消した。初回178.352秒も機能予約600秒に含めて計上する。

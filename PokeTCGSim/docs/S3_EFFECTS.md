# Phase S3 公式確認・実装台帳

実カードの印刷版は未確認。以下は公式カード検索で確認した効果の例で、実物の印刷版の確定を意味しない。基本エネルギーのみ、個別の妨害効果のない架空カードを用いたシナリオで検証する。

| 効果 | 公式カード例 | 状態 |
|---|---|---|
| ポケモンいれかえ | [M2 102/080](https://www.pokemon-card.com/card-search/details.php/card/48508) | 実装 |
| クラッシュハンマー | [SA 012/023](https://www.pokemon-card.com/card-search/details.php/card/37514) | 実装 |
| 夜のタンカ | [SV8 137/106](https://www.pokemon-card.com/card-search/details.php/card/46660) | 実装 |
| ハイパーボール | [SVC 014/021](https://www.pokemon-card.com/card-search/details.php/card/43106) | 実装 |
| ボスの指令 | [S12a 250/172](https://www.pokemon-card.com/card-search/details.php/card/42900) | 実装 |
| ジャッジマン | [SNPo 009/010](https://www.pokemon-card.com/card-search/details.php/card/31446) | 実装 |
| 夜のアカデミー | [SV6a 064/064](https://www.pokemon-card.com/card-search/details.php/card/45939) | 実装 |
| なかよしポフィン | [SV-P 244/SV-P](https://www.pokemon-card.com/card-search/details.php/card/47726) | 実装 |
| エネルギーつけかえ | [SA 011/023](https://www.pokemon-card.com/card-search/details.php/card/37537) | 実装 |
| リーリエの決心 | [MG 038/038](https://www.pokemon-card.com/card-search/details.php/card/50855) | 実装 |
| シアノ | [SV8 127/106](https://www.pokemon-card.com/card-search/details.php/card/46650) | 実装 |
| カースドボム | [サマヨール](https://www.pokemon-card.com/card-search/details.php/card/49895)・[ヨノワール](https://www.pokemon-card.com/card-search/details.php/card/46047) | 架空カード裁定シナリオ、実カード登録未対応 |

公式裁定検証：

- [FAQ 8488](https://www.pokemon-card.com/rules/faq/details.php?id=8488) に基づき、にげる制限中も入替を可能とする。
- [クラッシュハンマーQ&A](https://www.pokemon-card.com/rules/faq/search.php?freeword=クラッシュハンマー&page=2&regulation=all) に基づき、ベンチのエネルギーを選択可能。コインの表裏を検証。特殊エネルギー固有効果は未実装。
- [なかよしポフィンQ&A](https://www.pokemon-card.com/rules/faq/search.php?freeword=なかよしポフィン&regulation=all) とカード本文からベンチの空き枠を上限とする。
- [リーリエの決心Q&A](https://www.pokemon-card.com/rules/faq/search.php?freeword=リーリエの決心&regulation=all) とカード本文から山札・手札条件およびサイド残枚数を判定する。
- [サマヨールQ&A](https://www.pokemon-card.com/rules/faq/search.php?freeword=サマヨール&regulation=all) の両者最後のサイドと同時きぜつを4通りのベンチ状態で検証。

## 公式参照候補を確認した未実装カード

- [ヤドキング](https://www.pokemon-card.com/card-search/details.php/card/45978)：ワザコピー、ルール持ち除外。
- [イルカマン](https://www.pokemon-card.com/card-search/details.php/card/46882)・[イルカマンex](https://www.pokemon-card.com/card-search/details.php/card/47128)：ベンチ帰還時の選択、引き継ぎ、登場制限。
- [メガスターミーex](https://www.pokemon-card.com/card-search/details.php/card/50062)：複数対象攻撃・効果無視。
- [メガレックウザex](https://www.pokemon-card.com/card-search/details.php/card/50554)：登場時効果・指定タイプのエネルギー計数。タイプの記載は [公式商品ページ](https://www.pokemon-card.com/ex/m6/) で確認。
- [ドラパルトex](https://www.pokemon-card.com/card-search/details.php/card/46781)：ベンチのダメカン配分、きぜつ順。
- [マシマシラ](https://www.pokemon-card.com/card-search/details.php/card/49902)：悪エネルギー条件とダメカン移動。カードのアイコンは検索本文に表示されないため [公式商品ページ](https://www.pokemon-card.com/ex/sv6/) で悪エネルギー条件を確認。

その他の重点カード（キュレム、コノヨザル、メガルカリオZ、伝説の溶岩洞など）と各デッキの残る全効果は未確認または未実装。構築の配分・実カード情報の推測による実行を禁止したまま進める。

## 検証
Python単体28/28（S3追加9件）、Shared契約、Dashboard単体16/16、型検査・Lint・ビルド成功。既存の500kB超チャンク警告あり。固定seedのS2デモは29ステップ・73イベントで再実行一致。S3の完全対戦対応は0/5で受入条件未達。
- Dashboard D4認証/PWA PC・スマートフォンE2E 4/4成功。

## S3継続実装

共通効果に以下4種類を追加。架空カードによる保存・復元・裁定テストを含む。

| 効果 | 公式例 | 追加検証 |
|---|---|---|
| 暗号マニアの解読 | [SV8a 165/187](https://www.pokemon-card.com/card-search/details.php/card/46826) | 2枚を段階選択、山札上の指定順、選択の秘匿 |
| プライムキャッチャー | [SV8a 148/187](https://www.pokemon-card.com/card-search/details.php/card/46809/regu/all) | 相手の入替後に本人の入替、選択待ち |
| ポケパッド | [M3 103/080](https://www.pokemon-card.com/card-search/details.php/card/50070/regu/all) | ルール持ちを除外する検索 |
| スペシャルレッドカード | [M4 072/083](https://www.pokemon-card.com/card-search/details.php/card/50156/regu/DP) | 相手のサイド3枚以下、手札を山札下に戻して3枚引く |

### 10対面受入の開始条件

CLI matchup-readiness を追加。現行activeの5デッキのみから10対面を列挙し、各版の未確認カードIDと未実装効果を出力する。現状は10対面すべて開始不可。試合成功数0であり、受入テスト成功と見なさない。

特にヤドキングのコピー先「メタグロス」は同名でも複数のワザが存在する。例えば [M4 059/083](https://www.pokemon-card.com/card-search/details.php/card/50143/regu/all) と [SV8a系候補](https://www.pokemon-card.com/card-search/details.php/card/47047/regu/all) は異なるため、ユーザーのデッキコードまたはカード番号での識別が必要。公式情報で候補の効果を確認することと、実際のレシピ内の版確定を区別する。

保存形式 s3-state-2。新規選択待ちの選択順を保存し、旧形式を拒否。Python単体31/31成功。S3全10対面受入は未完了。

## S3対象変更・公式データ照合
ユーザーの指示により、イルカマンの構築完了までヤドキング・メガルカリオZ・メガレックウザ・ドラパルトの4デッキ6対面をS3の当面の受入対象とする。公式コード4件を Shared/rules/official-decks に保管。全4デッキ240枚が既存レシピの名称・枚数集計と一致。公式の68種類のカード詳細ページからID、カード名、HP、進化段階、タイプ、にげる、ワザ・特性名、ワザコストと表示打点を抽出した（Shared/rules/official-card-metadata.json）。カード原文の全効果実装・裁定レビューを完了したことは意味しない。

追加実装：[ぼうけんのランタン](https://www.pokemon-card.com/card-search/details.php/card/50402/) と [アカマツ](https://www.pokemon-card.com/card-search/details.php/card/49412/) の異なるタイプの基本エネルギー選択、山札シャッフル、手札と付属先への振り分け。夜のタンカとエネルギーつけかえでは特殊エネルギーを対象外にした。架空カードシナリオの保存復元テストを追加。Python単体32/32成功。

matchup-readiness は公式参照4件の版・名称別枚数の一致を検証し、6対面を列挙。全対面の効果実装と完全対戦ランナーは未完了、成功0/6。

## イルカマン公式コード追加
ac8cGa-oKBhmV-x8Dx88 を公式デッキページで確認。water-v1.0の26項目・60枚が一致した。公式デッキ参照は現行5デッキ・300枚、公式カード属性は81種類。S3受入対象を全10対面へ復帰する。単体32/32成功、完全対戦は0/10で実装を継続する。

## S3継続：実カード定義への接続
公式コードの実印刷版に対応した共通トレーナーズのID別名を追加（本文同等確認済み12 ID）。実デッキのカードIDを直接展開して対戦開始する compile_deck / start_official_match を追加し、未実装カードを含む場合は開始前に拒否する。

公式基本エネルギー6タイプ、ドラメシヤ（46779）、ヒトデマン（49653）、ドロンチ（46780）を実行可能な定義として登録。色指定の攻撃コスト、複数ワザ、弱点×2・抵抗力30の基礎処理、ドロンチのていさつしれい（各個体1番1回、上2枚から選択、残りは下）を実装。選択中のみ本人に候補を公開。保存形式 s3-state-4。実カード定義の改変を拒否する。

参考：[ドラメシヤ](https://www.pokemon-card.com/card-search/details.php/card/46779/)・[ヒトデマン](https://www.pokemon-card.com/card-search/details.php/card/49653/)・[ドロンチ](https://www.pokemon-card.com/card-search/details.php/card/46780/)。公式カード詳細の確認済み情報のみ使用。

単体34/34成功。現行5デッキ10対面はすべて未対応カードを含むため開始拒否を検証（完全対戦成功0/10）。S3進行中。

## S3継続：個別カード効果
- [リオル](https://www.pokemon-card.com/card-search/details.php/card/43761/) の反動20、[ナミイルカ](https://www.pokemon-card.com/card-search/details.php/card/46705/) の次ターン攻撃制限を追加。
- [ヨマワル](https://www.pokemon-card.com/card-search/details.php/card/45893/)、[サマヨール](https://www.pokemon-card.com/card-search/details.php/card/46726/)、[ヨノワール](https://www.pokemon-card.com/card-search/details.php/card/48596/) を実カード登録。カースドボム、最大3枚のベンチ復帰、にげる制限、反動を含む同時きぜつ処理を実装・検証。
- [メガルカリオZex](https://www.pokemon-card.com/card-search/details.php/card/50912/) のハドウシーカー、ダンシングフィストのex加算、[マグネット鋼エネルギー](https://www.pokemon-card.com/card-search/details.php/card/50167/) の鋼タイプにげる軽減を追加。
- [メガレックウザex](https://www.pokemon-card.com/card-search/details.php/card/50396/) のベンチ登場時の選択処理・基本エネルギー付属・場の炎雷エネルギー計数攻撃を追加。
- [ヒカリ](https://www.pokemon-card.com/card-search/details.php/card/50852/)、[トウコ](https://www.pokemon-card.com/card-search/details.php/card/49434/)、[ワンダーパッチ](https://www.pokemon-card.com/card-search/details.php/card/48299/) の選択処理を追加。
- Python単体40/40、Shared fixture、Dashboard単体16/16、型検査・Lint・ビルド成功（既存チャンク警告）、PC/スマートフォンE2E 4/4成功。保存形式 s3-state-5。
- 公式ID未実装数：イルカマン13、ヤドキング13、ルカリオ7、レックウザ9、ドラパルト11（共通カード重複あり）。完全対戦0/10、S3継続中。特性無効・複雑な効果の相互作用の追加検証が必要。

## S3継続・初の実デッキ対面
- [イルカマン](https://www.pokemon-card.com/card-search/details.php/card/46706/)／[イルカマンex](https://www.pokemon-card.com/card-search/details.php/card/48932/) の変身、登場制限、進化元・ダメカン・付属保持、[なみのりビーチ](https://www.pokemon-card.com/card-search/details.php/card/47858/) の入替。公式Q&Aで進化元保持を確認。
- [ノコッチ](https://www.pokemon-card.com/card-search/details.php/card/47086/)・[ノココッチ](https://www.pokemon-card.com/card-search/details.php/card/45203/) の検索・入替・ドロー帰還、ヤドン2種類の回復・回収、ふしぎなアメの進化制限を実装。
- [ドラパルトex](https://www.pokemon-card.com/card-search/details.php/card/48656/)・[メガスターミーex](https://www.pokemon-card.com/card-search/details.php/card/49654/) の複数対象ワザ、[伝説の溶岩洞](https://www.pokemon-card.com/card-search/details.php/card/50411/) の左右セット・特性無効と交換時の2枚トラッシュを追加。公式Q&Aで同側2枚不可を確認。
- アンフェアスタンプ、ジプソ、メイのはげまし、からておうの稽古、コルニの本気、アセロラのいたずら、ジャミングタワー、グラビティーマウンテン、ヒーローマント、ふうせん、ニャースex、バブル水、ミュウexを追加。連続する最大HP変化、エネルギー・ワザコピー条件を実装。相互作用と特殊状態の全網羅は未完了。
- 公式カード属性の印刷HP・にげる・ワザ名とコストの照合テストを追加。Python単体48/48成功。保存形式s3-state-8。
- 固定seed 42・行動seed 81でメガルカリオZ同型を211ステップ、39ターンで完走。イルカマン対メガルカリオZは先攻後攻各1戦、63ステップ24ターン / 55ステップ13ターンで完走し全ステップの状態・イベント再実行が一致。全10対面の限定スモーク成功1/10、残9対面は未対応カードのため開始不可。効果・裁定の全網羅完了を意味しない。

### ドラパルト対応と通し動作の拡大
- [スボミー](https://www.pokemon-card.com/card-search/details.php/card/46662/) のグッズ制限、[ファイヤー](https://www.pokemon-card.com/card-search/details.php/card/48354/) のex加算、[マシマシラ](https://www.pokemon-card.com/card-search/details.php/card/46736/) のダメカン移動・こんらん、[キチキギスex](https://www.pokemon-card.com/card-search/details.php/card/49205/) の被きぜつ後ドローと対象攻撃、[危ない廃墟](https://www.pokemon-card.com/card-search/details.php/card/47796/) のベンチ登場ダメカンを追加。こんらんによる攻撃判定とバブル水の回復・防止を接続。保存形式s3-state-9。
- 公式デッキIDの未実装項目が0になったのはイルカマン・ルカリオ・ドラパルトの3デッキ。固定seedで以下の3対面の先攻後攻各1戦、計6戦が終了し、全行動のスナップショット復元再実行が一致。

| 対面 | 先攻側を交替した実行ステップ数 | 結果 |
|---|---|---|
| イルカマン対ルカリオ | 63 / 55 | 終了 |
| イルカマン対ドラパルト | 16 / 48 | 終了 |
| ルカリオ対ドラパルト | 16 / 118 | 終了 |

Python単体48/48成功。全10対面の限定スモーク3/10成功。残7対面はヤドキング・レックウザ未対応カードのため開始不可。裁定相互作用の網羅検証は継続する。

## S3 受入スモーク完了・レビュー待ち

- レックウザ系残カード：[メガガルーラex](https://www.pokemon-card.com/card-search/details.php/card/47847/)、[ヒビキのホウオウex](https://www.pokemon-card.com/card-search/details.php/card/48543/)、[テツノイバラex](https://www.pokemon-card.com/card-search/details.php/card/48998/)、[ラティアスex](https://www.pokemon-card.com/card-search/details.php/card/49524/)、[ファイアローex](https://www.pokemon-card.com/card-search/details.php/card/50400/) のドロー、コイン、エネルギー付属、回復、特性無効、にげる軽減、手札からの2進化登場、サーチを実装。
- ヤドキング系残カード：[ヤドキング](https://www.pokemon-card.com/card-search/details.php/card/45978/)、[キュレム](https://www.pokemon-card.com/card-search/details.php/card/45922/)、[コノヨザル](https://www.pokemon-card.com/card-search/details.php/card/46402/)、[パーモット](https://www.pokemon-card.com/card-search/details.php/card/48374/)、[メタグロス](https://www.pokemon-card.com/card-search/details.php/card/50143/)、[テレパス超エネルギー](https://www.pokemon-card.com/card-search/details.php/card/49712/)、[ブーメランエネルギー](https://www.pokemon-card.com/card-search/details.php/card/49454/) のコピー選択、複数対象、同時きぜつ、コスト処理・エネルギー効果を追加。 [メタリックハンマーのコピー裁定](https://www.pokemon-card.com/rules/faq/search.php?freeword=メタグロス%20ひらめきチャレンジ&regulation_faq_main_item1=XY) に基づき鋼エネルギー0でも追加ダメージを選べるケースを検証。
- 公式ID81件を現行5レシピに対応。公式ID50411の左右は2種の定義として扱う。カード名・枚数制限の確認、未対応印刷版の拒否を維持。旧水は対象外。
- 対面スモークはseed42・行動seed81固定、先攻後攻各1回、全20戦終了。各行動の状態・イベント復元再実行一致。

| 対面 | 先攻・後攻入替ステップ | 結果 |
|---|---:|---|
| イルカマン・ヤドキング | 163 / 31 | 成功 |
| イルカマン・ルカリオ | 63 / 55 | 成功 |
| イルカマン・レックウザ | 37 / 117 | 成功 |
| イルカマン・ドラパルト | 16 / 48 | 成功 |
| ヤドキング・ルカリオ | 236 / 176 | 成功 |
| ヤドキング・レックウザ | 173 / 170 | 成功 |
| ヤドキング・ドラパルト | 158 / 180 | 成功 |
| ルカリオ・レックウザ | 68 / 234 | 成功 |
| ルカリオ・ドラパルト | 16 / 118 | 成功 |
| レックウザ・ドラパルト | 75 / 140 | 成功 |

テスト結果：Python単体49/49、Shared fixture成功、Dashboard単体16/16・型検査・Lint・ビルド、PC/スマートフォンE2E4/4成功。ビルドに既存チャンク警告あり。保存形式s3-state-11。

受入の通し動作確認は10/10達成。固定seedの20戦はすべてのカード効果・裁定の交差組み合わせを網羅するものではない。個別効果と競技レギュレーション全体の精度は今後の人間による盤面確認・裁定追加の対象。キュレムのアンチプラズマは対象5レシピにアクロマ関連カードが存在しないため対象範囲外。GUI、AI戦術、本格的な勝率推定は後続Phase。S4への移行はレビュー承認後。

# Shared契約 v1.0.0

## 今回固定する最小契約

`schemas/dashboard-seed.schema.json` はJSON Schema 2020-12でseedの構造を定義します。追加フィールドは拒否し、IDは文字列、未知はnull。カードはレシピ内スロット単位の `provisional:<deck>:<category>:<index>` 仮IDです。名称の一致だけで異版を統合しません。仮IDは効果確認済みの論理IDではありません。現在のseed IDを再採番しないでください。レシピ順を変える場合は参照移行が必要です。

版IDは `<deck>-v<version>`。確定版は不変。親版・内容ハッシュは現段階null（将来の交換前に定義して計算）。レシピの「確定」は60枚構築の確認を意味し、カード効果やルール適合の確認とは独立です。現行版への実戦紐付けは不明なのでnullです。

`scripts/seed.mjs` は仕様からの初回移行・再現用、`scripts/contracts.mjs` はスキーマ・fixture再生成用です。通常のアプリ実行やテストでは生成せず、保存済みファイルを検証します。変更は生成結果の差分と仕様を照合します。

## 交換envelopeと互換性

`schemas/exchange.schema.json` は `schema_version/export_id/created_at/source/payload/content_hash` を必須とします。現在はsource=`dashboard-fixture`、payloadはseed形式のみ。将来の実運用exportやsimulation resultは対応スキーマを追加し、これを実運用交換と取り違えません。

- UTF-8、BOMなし。日時はUTC ISO8601（末尾Z）。提供されていない実戦日時はnull。
- v1.0.0のみ受入。未知のメジャーを含め異なる版は拒否。マイナー追加の互換規約は拡張時に定義。
- content_hashは**payloadだけ**の正規化UTF-8バイト列にSHA-256、`sha256:<hex小文字>`。署名や認証の代用ではありません。
- 正規化v1：オブジェクトのキーはASCII識別子に限定し辞書順、配列順維持、空白なし、文字列はJSONエスケープ・非ASCIIをそのままUTF-8化、Unicode正規化なし。値はnull/boolean/文字列/安全な整数（±(2^53−1)）/配列/オブジェクトのみ。浮動小数・NaN・重複JSONキーは禁止。割合は将来の交換時に固定精度整数か規約を別途追加。現スキーマに小数値はありません。
- `canonical-payload.txt` は同一バイト列の期待値。JSのAjvとPython jsonschemaで同じfixtureを検証し、round-tripとハッシュの一致をテスト。
- fixtureのcreated_atはfixture作成基準値であり、実戦日時ではありません。

## 将来の正規化モデル（設計のみ）

| 契約 | 役割と必須の境界 |
|---|---|
| card_definition | 不変論理ID、名称、カテゴリ、タイプ、HP、進化元、弱点/抵抗/逃げる、特性/ワザ/原文、確認状態、出典URL/確認日。異効果は別ID。未知はnull。仮ID解決時は対応表を用いて参照を移行し監査する |
| card_printing | printing_id → definition_id、セット/番号/レギュレーション。再録の効果一致を確認後のみ論理IDを共有 |
| effect_definition | effect_id、definition_id、trigger、条件、cost、target、順序、構造化パラメータ、handler_key、effect_revision、実装状態。原文を実行コードと分離。未対応を無効果扱いせず拒否 |
| inventory / allocation | printing_id、所持数/未到着/保留数（未知null）。割当は別。5デッキ同時構築と組替えモードを区別。購入済みレシピから全所持数を推定しない |
| deck_version | 不変版ID、deck_id、parent_version_id、ruleset_id、recipe items、状態、内容ハッシュ。確定版は複製して更新。旧水と新水を別deck_idにする |
| ruleset | ID/revision、適用日、公式ルール・裁定の出典、許容レギュレーション、ハウスルール、旧カード許容設定。未確認rulesetで対戦開始不可 |
| match | 実戦専用。デッキ/版、勝者、先後、日時、任意のターン数/初回攻撃/エネ貼り失敗/ボム回数、要因とreported/inferred。未知null |
| simulation_run | 実戦と別テーブル。run_id、入力snapshot hash、ruleset/engine/AI版、seed、試行数、先後別、勝敗/引分/未完了、信頼区間、エラー、所要時間。再現条件を一緒に保存 |
| replay / branch / decision | 下記とSim設計を参照。実戦テーブルにシミュレーションを混在させない |

## 観戦・巻き戻し・介入を支える契約

- GameStateはschema/engine/ruleset revision、カードdefinition IDと実物instance_id、所有者、全ゾーンと順序、付属関係、ダメカン、状態異常、ターン/フェーズ、使用制限、継続効果、処理キュー、選択待ち、勝敗、RNG状態を含む。
- Actionはaction_id、actor、type、対象instance ID、選択パラメータ。完全状態で合法性を検証、AIにはobservationと許可選択だけを渡す。複雑な選択は段階化。
- Eventはevent_id、action_id、sequence、type、変更内容、可視範囲。公開ログは観測者別に秘匿処理。
- Snapshotはdecision boundaryの完全状態＋engine RNG＋AI RNGを別々に保存、state_hashで復元を照合。1 stepは確定行動/必須選択の確定、内部自動解決はsubstep。介入は合法な判断境界のみ。
- Replayはschema/engine/ruleset/card/effect/deck/AIの各版と設定、seed、初期状態、行動/イベント、snapshot参照、branches、結果。互換性のない再実行は拒否。
- Branchはbranch_id、parent_branch_id、fork_step、親snapshot hash、分岐後のaction log、操作主体、非公開情報閲覧済みフラグ。本線は不変、分岐削除は確認付き。
- Decisionは選択したaction ID、候補合法手、評価済み/未評価、score、実ロジック由来のreason codes/要素、必要なら試行数/推定値/不確実性。評価スコアを勝率と称しない。
- Image assetはprinting_idに対するローカルキャッシュ参照と利用条件/出典。画像欠落は代替表示、非公開情報の権限はUI/AI/logすべてで一貫させる。

これらの実行スキーマはS2以降、公式ルール確認と実装例を揃えて別のschema revisionとして追加します。今回、空のエンジン型や実装は作成していません。

## 将来のインポート手順

ファイルサイズ/UTF-8/重複キー/整数/版/JSON Schema/内容hash/参照整合性/60枚を検証 → export_id重複確認 → 差分プレビュー → ユーザー明示承認 → 単一DBトランザクション → audit_log。失敗時は全体ロールバック。既存export_idは再登録しない。確定版の同じID・異なる内容は競合として拒否し、勝手に上書きしない。

Sharedは稼働DBではありません。Dashboardからの明示スナップショットをSim SQLiteへ取り込み、Simは実戦や確定レシピを上書きしません。初期はファイル交換のみで双方向同期なし。認証・revision検査・競合解決を定義するまで自動同期を開始しません。

## D2 交換形式 v1.1.0
local-exchange.schema.json を追加。source=dashboard-local、payloadは既存スナップショットに inventory を追加し、版のcontent_hashを計算済みとする。同じ正規化方式を使用。v1.0.0のfixtureは維持。ローカル復元は既存マスター/レシピ/対戦の内容一致を要求し、所持情報だけ差分を提示し明示承認後に一括更新する。異なるスナップショットのデッキ・実戦のマージはD3以降。

## D3
現行版交換1.1のスキーマを準備中・下書き・系統・日付に対応。完全バックアップ1.2.0は全版、取消履歴、ガイド、購入、監査を含むアーカイブ専用。Shared/schemas/dashboard-backup.md参照。ゲーム実行用のカード効果・印刷版解決は後続。

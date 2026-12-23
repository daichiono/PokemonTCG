# S11-J1B：判断のレビュー例

合成の実カード局面、旧Gの再現、明示した比較器の反例、実対戦の例を分ける。仮想経路の利益を実際の勝率改善とは扱わない。実行は毎回先頭1手のみ。相手手札・非公開サイドの内容は表示しない。

## 1. public-protection

例の種類：actual_policy_on_synthetic_fixture
解釈：public lethal threat retreat is an estimate, not a solved strategy
本人バトル場：メガレックウザex／既知の本人手札：
相手の公開バトル場：ノコッチ
Bの選択：にげる
起動理由：探索不要
最終選択：にげる／上書き：False／理由：ordinary_baseline_decision
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索0遷移。利益が比較できなければB維持。

## 2. attach-attack

例の種類：actual_policy_on_synthetic_fixture
解釈：two-action legal route
本人バトル場：イルカマンex／既知の本人手札：基本水エネルギー
相手の公開バトル場：メガレックウザex
Bの選択：エネルギー手貼り
起動理由：探索不要
最終選択：エネルギー手貼り／上書き：False／理由：ordinary_baseline_decision
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索0遷移。利益が比較できなければB維持。

## 3. evolve-attach-win

例の種類：actual_policy_on_synthetic_fixture
解釈：ordering determined by engine legality
本人バトル場：リオル／既知の本人手札：メガルカリオZex, 基本鋼エネルギー
相手の公開バトル場：メガレックウザex
Bの選択：エネルギー手貼り
起動理由：T1_possible_win, T2_known_attack_route
最終選択：エネルギー手貼り／上書き：False／理由：baseline_certified_win
基準経路：エネルギー手貼り → 進化 → ワザ → サイドを取る → サイドを取る → サイドを取る
終端：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 240, "energy_delta": 1, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "lost_main": [], "known_hand_value_spent": 0, "public_lethal_risk": false}
共通サンプル2件で確認。終端の本人の場：メガルカリオZex（バトル場） 被ダメージ0・エネルギー2枚
代替経路：進化 → エネルギー手貼り → ワザ → サイドを取る → サイドを取る → サイドを取る
終端：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 240, "energy_delta": 1, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "lost_main": [], "known_hand_value_spent": 0, "public_lethal_risk": false}
共通サンプル2件で確認。終端の本人の場：メガルカリオZex（バトル場） 被ダメージ0・エネルギー2枚
探索30遷移。利益が比較できなければB維持。

## 4. acceleration-win

例の種類：actual_policy_on_synthetic_fixture
解釈：known attachment and acceleration combine into a public win
本人バトル場：メガレックウザex／既知の本人手札：基本炎エネルギー, 基本炎エネルギー, 基本炎エネルギー
相手の公開バトル場：メガルカリオZex
Bの選択：エネルギー手貼り
起動理由：T1_possible_win, T2_known_attack_route
最終選択：エネルギー手貼り／上書き：False／理由：baseline_certified_win
基準経路：エネルギー手貼り → こんじきのほのお → ワザ → サイドを取る → サイドを取る → サイドを取る
終端：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 250, "energy_delta": 3, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "lost_main": [], "known_hand_value_spent": 0, "public_lethal_risk": false}
共通サンプル2件で確認。終端の本人の場：メガレックウザex（バトル場） 被ダメージ0・エネルギー3枚／ヒビキのホウオウex（ベンチ） 被ダメージ0・エネルギー2枚
代替経路：エネルギー手貼り → こんじきのほのお → ワザ → サイドを取る → サイドを取る → サイドを取る
終端：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 250, "energy_delta": 3, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "lost_main": [], "known_hand_value_spent": 0, "public_lethal_risk": false}
共通サンプル2件で確認。終端の本人の場：メガレックウザex（バトル場） 被ダメージ0・エネルギー3枚／ヒビキのホウオウex（ベンチ） 被ダメージ0・エネルギー2枚
探索42遷移。利益が比較できなければB維持。

## 5. ability-win

例の種類：actual_policy_on_synthetic_fixture
解釈：public forced prize counts; no unknown prize identities used
本人バトル場：メガルカリオZex／既知の本人手札：
相手の公開バトル場：メガレックウザex
Bの選択：カースドボム
起動理由：探索不要
最終選択：カースドボム／上書き：False／理由：baseline_immediate_win
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索0遷移。利益が比較できなければB維持。

## 6. unknown-draw

例の種類：actual_policy_on_synthetic_fixture
解釈：conditional acquisition; replan after actual result
本人バトル場：ドロンチ／既知の本人手札：
相手の公開バトル場：メガレックウザex
Bの選択：ていさつしれい
起動理由：探索不要
最終選択：ていさつしれい／上書き：False／理由：ordinary_baseline_decision
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索0遷移。利益が比較できなければB維持。

## 7. goal-maintenance

例の種類：actual_policy_on_synthetic_fixture
解釈：same attack goal across successive actual observations
本人バトル場：イルカマンex／既知の本人手札：基本水エネルギー
相手の公開バトル場：メガレックウザex
Bの選択：エネルギー手貼り
起動理由：探索不要
最終選択：エネルギー手貼り／上書き：False／理由：ordinary_baseline_decision
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索0遷移。利益が比較できなければB維持。

## 8. followup-before-weak-attack

例の種類：actual_policy_on_synthetic_fixture
解釈：tactical hypothesis: developing a main attacker can outweigh a token attack
本人バトル場：ノコッチ／既知の本人手札：基本鋼エネルギー
相手の公開バトル場：メガレックウザex
Bの選択：エネルギー手貼り
起動理由：T1_possible_win
最終選択：エネルギー手貼り／上書き：False／理由：baseline_incomparable
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索20遷移。利益が比較できなければB維持。

## 9. node-fallback

例の種類：actual_policy_on_synthetic_fixture
解釈：deliberate one-transition budget; legal auxiliary fallback
本人バトル場：リオル／既知の本人手札：メガルカリオZex, 基本鋼エネルギー
相手の公開バトル場：メガレックウザex
Bの選択：エネルギー手貼り
起動理由：T1_possible_win, T2_known_attack_route
最終選択：エネルギー手貼り／上書き：False／理由：node_budget_incomplete
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索1遷移。利益が比較できなければB維持。

## 10. sampler-fallback

例の種類：actual_policy_on_synthetic_fixture
解釈：deliberately missing reconstruction adapter
本人バトル場：リオル／既知の本人手札：メガルカリオZex, 基本鋼エネルギー
相手の公開バトル場：メガレックウザex
Bの選択：エネルギー手貼り
起動理由：T1_possible_win, T2_known_attack_route
最終選択：エネルギー手貼り／上書き：False／理由：sampler_unavailable
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索0遷移。利益が比較できなければB維持。

## 11. G-rayquaza-step10

例の種類：reused_old_trajectory
解釈：旧経路の同一観測で比較。最適戦術の証明ではない。
Bの選択：番を終わる
起動理由：探索不要
最終選択：番を終わる／上書き：False／理由：first_turn
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索0遷移。利益が比較できなければB維持。

## 12. gate-certified-win

例の種類：injected_comparator_feature_contrast
解釈：Gate unit contrast only. Not a real B error, no counterfactual win-rate claim.
比較器だけの人工的な特徴量対照。自然なBのミス/強さ向上として数えない。
基準：{"terminal": true, "win": false, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": false, "damage": 240, "energy_delta": 1, "energy_spent": 0, "hand_attachment_used": true, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "active_route": true, "own_field": {"0:0": {"card": "official:50912", "evolution": 2, "energy": ["0:54", "0:55"], "damage": 0, "active": true}}, "lost_field": [], "lost_main": [], "known_hand_value_spent": 0, "hand_delta": 1, "deck_delta": 0, "discard_delta": 0, "public_lethal_risk": false, "action_count": 6}
代替：{"terminal": true, "win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": false, "damage": 240, "energy_delta": 1, "energy_spent": 0, "hand_attachment_used": true, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "active_route": true, "own_field": {"0:0": {"card": "official:50912", "evolution": 2, "energy": ["0:54", "0:55"], "damage": 0, "active": true}}, "lost_field": [], "lost_main": [], "known_hand_value_spent": 0, "hand_delta": 1, "deck_delta": 0, "discard_delta": 0, "public_lethal_risk": false, "action_count": 6}
承認・理由：[True, 'WIN_NOW']

## 13. gate-immediate-loss-avoidance

例の種類：injected_comparator_feature_contrast
解釈：Gate unit contrast only. Not a real B error, no counterfactual win-rate claim.
比較器だけの人工的な特徴量対照。自然なBのミス/強さ向上として数えない。
基準：{"terminal": true, "win": false, "loss": true, "prizes_taken": 3, "prizes_given": 0, "attacked": false, "damage": 240, "energy_delta": 1, "energy_spent": 0, "hand_attachment_used": true, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "active_route": true, "own_field": {"0:0": {"card": "official:50912", "evolution": 2, "energy": ["0:54", "0:55"], "damage": 0, "active": true}}, "lost_field": [], "lost_main": [], "known_hand_value_spent": 0, "hand_delta": 1, "deck_delta": 0, "discard_delta": 0, "public_lethal_risk": false, "action_count": 6}
代替：{"terminal": true, "win": false, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": false, "damage": 240, "energy_delta": 1, "energy_spent": 0, "hand_attachment_used": true, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "active_route": true, "own_field": {"0:0": {"card": "official:50912", "evolution": 2, "energy": ["0:54", "0:55"], "damage": 0, "active": true}}, "lost_field": [], "lost_main": [], "known_hand_value_spent": 0, "hand_delta": 1, "deck_delta": 0, "discard_delta": 0, "public_lethal_risk": false, "action_count": 6}
承認・理由：[True, 'AVOID_CRITICAL_LOSS']

## 14. gate-excess-resource-rejected

例の種類：injected_comparator_feature_contrast
解釈：Gate unit contrast only. Not a real B error, no counterfactual win-rate claim.
比較器だけの人工的な特徴量対照。自然なBのミス/強さ向上として数えない。
基準：{"terminal": true, "win": false, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": false, "damage": 240, "energy_delta": 1, "energy_spent": 0, "hand_attachment_used": true, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "active_route": true, "own_field": {"0:0": {"card": "official:50912", "evolution": 2, "energy": ["0:54", "0:55"], "damage": 0, "active": true}}, "lost_field": [], "lost_main": [], "known_hand_value_spent": 0, "hand_delta": 1, "deck_delta": 0, "discard_delta": 0, "public_lethal_risk": false, "action_count": 6}
代替：{"terminal": true, "win": false, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 240, "energy_delta": -2, "energy_spent": 0, "hand_attachment_used": true, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "active_route": true, "own_field": {"0:0": {"card": "official:50912", "evolution": 2, "energy": ["0:54", "0:55"], "damage": 0, "active": true}}, "lost_field": [], "lost_main": [], "known_hand_value_spent": 0, "hand_delta": 1, "deck_delta": 0, "discard_delta": 0, "public_lethal_risk": false, "action_count": 6}
承認・理由：[False, 'excess_resource_cost']

## 15. gate-clear-attack

例の種類：injected_comparator_feature_contrast
解釈：Gate unit contrast only. Not a real B error, no counterfactual win-rate claim.
比較器だけの人工的な特徴量対照。自然なBのミス/強さ向上として数えない。
基準：{"terminal": true, "win": false, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": false, "damage": 240, "energy_delta": 1, "energy_spent": 0, "hand_attachment_used": true, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "active_route": true, "own_field": {"0:0": {"card": "official:50912", "evolution": 2, "energy": ["0:54", "0:55"], "damage": 0, "active": true}}, "lost_field": [], "lost_main": [], "known_hand_value_spent": 0, "hand_delta": 1, "deck_delta": 0, "discard_delta": 0, "public_lethal_risk": false, "action_count": 6}
代替：{"terminal": true, "win": false, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 240, "energy_delta": 1, "energy_spent": 0, "hand_attachment_used": true, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "active_route": true, "own_field": {"0:0": {"card": "official:50912", "evolution": 2, "energy": ["0:54", "0:55"], "damage": 0, "active": true}}, "lost_field": [], "lost_main": [], "known_hand_value_spent": 0, "hand_delta": 1, "deck_delta": 0, "discard_delta": 0, "public_lethal_risk": false, "action_count": 6}
承認・理由：[True, 'ATTACK_NOW']

## 16. expired-plan-return

例の種類：injected_previous_intention
解釈：Invalid old intent is never forced; B executes.
Bの選択：エネルギー手貼り
起動理由：探索不要
最終選択：エネルギー手貼り／上書き：False／理由：disabled
基準経路：比較未完了/対象なし。
代替経路：比較未完了/対象なし。
探索0遷移。利益が比較できなければB維持。

## 17. Shadowの仮想承認

デッキ：イルカマン、seed 1344300、step 91、番9。
Bの選択：エネルギー手貼り／実際の先頭手：エネルギー手貼り
理由：shadow_WIN_NOW。ShadowならBの経路を変更していない。
基準経路：比較未完了/対象なし。
代替経路：エネルギー手貼り → ボスの指令 → ワザ → ベンチ対象を選択 → サイドを取る → サイドを取る
終端：{"win": true, "loss": false, "prizes_taken": 2, "prizes_given": 0, "attacked": true, "damage": 170, "energy_delta": 1, "energy_spent": 0, "supporter_used": true, "retreat_used": false, "main_ready": 0, "followup_ready": 0, "lost_main": [], "known_hand_value_spent": 22, "public_lethal_risk": false}
共通サンプル2件で確認。終端の本人の場：メガスターミーex（バトル場） 被ダメージ200・エネルギー1枚／ノココッチ（ベンチ） 被ダメージ0・エネルギー1枚／ニャースex（ベンチ） 被ダメージ0・エネルギー0枚／イルカマン（ベンチ） 被ダメージ10・エネルギー0枚／ナミイルカ（ベンチ） 被ダメージ0・エネルギー1枚
基準が比較不能で代替が全サンプル終局勝利の場合は、終局勝利を上回る結果がないことを用いる限定例外。Bが後の未知情報から勝てなかったという証明ではない。
上書き後の対戦勝利を、この1手の因果的な勝因とは断定しない。

## 18. Shadowの仮想承認

デッキ：イルカマン、seed 1344300、step 92、番9。
Bの選択：ボスの指令／実際の先頭手：ボスの指令
理由：shadow_WIN_NOW。ShadowならBの経路を変更していない。
基準経路：比較未完了/対象なし。
代替経路：ボスの指令 → ワザ → ベンチ対象を選択 → サイドを取る → サイドを取る
終端：{"win": true, "loss": false, "prizes_taken": 2, "prizes_given": 0, "attacked": true, "damage": 170, "energy_delta": 0, "energy_spent": 0, "supporter_used": true, "retreat_used": false, "main_ready": 0, "followup_ready": 0, "lost_main": [], "known_hand_value_spent": 22, "public_lethal_risk": false}
共通サンプル2件で確認。終端の本人の場：メガスターミーex（バトル場） 被ダメージ200・エネルギー1枚／ノココッチ（ベンチ） 被ダメージ0・エネルギー1枚／ニャースex（ベンチ） 被ダメージ0・エネルギー0枚／イルカマン（ベンチ） 被ダメージ10・エネルギー1枚／ナミイルカ（ベンチ） 被ダメージ0・エネルギー0枚
基準が比較不能で代替が全サンプル終局勝利の場合は、終局勝利を上回る結果がないことを用いる限定例外。Bが後の未知情報から勝てなかったという証明ではない。
上書き後の対戦勝利を、この1手の因果的な勝因とは断定しない。

## 19. 独立対戦で実際に上書き

デッキ：ドラパルト、seed 1545000、step 137、番12。
Bの選択：ワザ／実際の先頭手：進化
理由：WIN_NOW。ShadowならBの経路を変更していない。
基準経路：比較未完了/対象なし。
代替経路：進化 → にげる → ワザ → サイドを取る
終端：{"win": true, "loss": false, "prizes_taken": 1, "prizes_given": 0, "attacked": true, "damage": 70, "energy_delta": -1, "energy_spent": 1, "supporter_used": false, "retreat_used": true, "main_ready": 2, "followup_ready": 1, "lost_main": [], "known_hand_value_spent": 0, "public_lethal_risk": false}
共通サンプル2件で確認。終端の本人の場：ドラパルトex（バトル場） 被ダメージ0・エネルギー1枚／ニャースex（ベンチ） 被ダメージ20・エネルギー0枚／ドラパルトex（ベンチ） 被ダメージ20・エネルギー0枚／マシマシラ（ベンチ） 被ダメージ20・エネルギー0枚／ドラパルトex（ベンチ） 被ダメージ160・エネルギー1枚
基準が比較不能で代替が全サンプル終局勝利の場合は、終局勝利を上回る結果がないことを用いる限定例外。Bが後の未知情報から勝てなかったという証明ではない。
上書き後の対戦勝利を、この1手の因果的な勝因とは断定しない。

## 20. 独立対戦で実際に上書き

デッキ：ドラパルト、seed 1545000、step 136、番12。
Bの選択：ボスの指令／実際の先頭手：進化
理由：WIN_NOW。ShadowならBの経路を変更していない。
基準経路：比較未完了/対象なし。
代替経路：進化 → ボスの指令 → にげる → ワザ → サイドを取る
終端：{"win": true, "loss": false, "prizes_taken": 1, "prizes_given": 0, "attacked": true, "damage": 70, "energy_delta": -1, "energy_spent": 1, "supporter_used": true, "retreat_used": true, "main_ready": 2, "followup_ready": 1, "lost_main": [], "known_hand_value_spent": 22, "public_lethal_risk": false}
共通サンプル2件で確認。終端の本人の場：ドラパルトex（バトル場） 被ダメージ0・エネルギー1枚／ニャースex（ベンチ） 被ダメージ20・エネルギー0枚／ドラパルトex（ベンチ） 被ダメージ20・エネルギー0枚／マシマシラ（ベンチ） 被ダメージ20・エネルギー0枚／ドラパルトex（ベンチ） 被ダメージ160・エネルギー1枚
基準が比較不能で代替が全サンプル終局勝利の場合は、終局勝利を上回る結果がないことを用いる限定例外。Bが後の未知情報から勝てなかったという証明ではない。
上書き後の対戦勝利を、この1手の因果的な勝因とは断定しない。

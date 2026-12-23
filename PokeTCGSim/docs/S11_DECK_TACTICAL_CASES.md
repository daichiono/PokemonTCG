# S11-J2：レビュー用のデッキ固有経路

固定レシピの実カードから作った5局面。ノード予算のみの機能確認と、200ms付きの強さ比較は分ける。各予定列は共有エンジンで全手を実行して勝者0を確認したが、B/D1より強いことの証明とはしない。サイド内容やシャッフル後の順番を経路に利用しない。

## 1. イルカマン — water-known-transform

観測phase：mighty_choice
前提：[{"kind": "WATER_CHANGE", "name": "イルカマン：チェンジ・再配置・攻撃", "targets": ["0:6"], "prerequisites": {"targets": {"0:6": {"evolution_required": true, "desired_definition": "official:48932", "entered_turn": 0, "evolved_turn": 0, "current_turn": 3, "evolution_timing_legal": false, "known_evolution_cards": ["0:10", "0:12", "0:13", "0:9"], "missing_colors": {}, "missing_energy": 0, "attachment_used": false, "active": false, "goods_locked": false, "retreat_cost": 1, "needs_benching": false, "attack_lock": false, "conditions": [], "ability_enabled": true, "known_acquisition": [], "known_energy_cards": [], "known_card_locations": {"0:10": "public_not_known_obtainable", "0:12": "public_not_known_obtainable", "0:13": "public_not_known_obtainable", "0:9": "public_not_known_obtainable"}, "legal_acceleration": []}}, "own_choice_visible": true, "legal_moves": [], "finish_possible": true}, "conditional": false}]
Bの先頭手：イルカマンexを選択
Eの実行先頭手：イルカマンexを選択
判断：baseline_certified_win／上書き False
基準の完了経路：P1 イルカマンexを選択 → P1 ポケモンいれかえ → P1 ワザ → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 250, "energy_delta": 0, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 0, "followup_ready": 0, "public_lethal_risk": false}
探索で確認した経路：P1 イルカマンexを選択 → P1 ポケモンいれかえ → P1 ワザ → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 250, "energy_delta": 0, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 0, "followup_ready": 0, "public_lethal_risk": false}
基準の途中列・停止点：{"path": [{"actor": 0, "kind": "mighty_choice", "target": null, "card": "0:13", "payment": []}, {"actor": 0, "kind": "switch", "target": "0:6", "card": "0:33", "payment": []}, {"actor": 0, "kind": "attack", "target": null, "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}], "stop": "public_prize_boundary"}
未知境界で止めた前半列：[{"path": [{"actor": 0, "kind": "mighty_choice", "target": null, "card": null, "payment": []}], "stop": "unknown_information", "certified": false}]
同じ先頭手ならBを維持する。公開のサイド枚数で終局を判定し、未知の取得カードは使わない。

## 2. ヤドキング — slowking-known-academy

観測phase：main
前提：[{"kind": "SLOWKING_COPY", "name": "ヤドキング：既知トップ・コピー攻撃", "targets": ["0:9"], "prerequisites": {"known_top": [], "known_copy_hand": ["0:12"], "academy_legal": true, "copy_revealed": false, "finish_possible": true}, "conditional": false}]
Bの先頭手：夜のアカデミー
Eの実行先頭手：夜のアカデミー
判断：baseline_certified_win／上書き False
基準の完了経路：P1 夜のアカデミー → P1 ワザ → P1 コピーするワザ → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 130, "energy_delta": 0, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 0, "followup_ready": 0, "public_lethal_risk": false}
探索で確認した経路：P1 夜のアカデミー → P1 ワザ → P1 コピーするワザ → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 130, "energy_delta": 0, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 0, "followup_ready": 0, "public_lethal_risk": false}
基準の途中列・停止点：{"path": [{"actor": 0, "kind": "academy", "target": null, "card": "0:12", "payment": []}, {"actor": 0, "kind": "attack", "target": null, "card": null, "payment": []}, {"actor": 0, "kind": "copy_attack", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}], "stop": "public_prize_boundary"}
未知境界で止めた前半列：[{"path": [{"actor": 0, "kind": "attack", "target": null, "card": null, "payment": []}], "stop": "unknown_information", "certified": false}]
同じ先頭手ならBを維持する。公開のサイド枚数で終局を判定し、未知の取得カードは使わない。

## 3. メガルカリオZ — lucario-bomb-before-attack

観測phase：main
前提：[{"kind": "LUCARIO_BOMB_ATTACK", "name": "ルカリオ：進化・ボム後の攻撃", "targets": ["0:0"], "prerequisites": {"attackers": {"0:0": {"evolution_required": false, "desired_definition": "official:50912", "entered_turn": 0, "evolved_turn": 0, "current_turn": 3, "evolution_timing_legal": false, "known_evolution_cards": ["0:3"], "missing_colors": {}, "missing_energy": 0, "attachment_used": false, "active": true, "goods_locked": false, "retreat_cost": 2, "needs_benching": false, "attack_lock": false, "conditions": [], "ability_enabled": true, "known_acquisition": [], "known_energy_cards": [], "known_card_locations": {"0:3": "public_not_known_obtainable"}, "legal_acceleration": []}}, "bomb_sources": ["0:11"], "opponent_prizes": 6, "finish_possible": false}, "conditional": false}]
Bの先頭手：カースドボム
Eの実行先頭手：カースドボム
判断：baseline_first_action_retained／上書き False
基準の完了経路：比較未完了。
探索で確認した経路：P1 カースドボム → P1 サイドを取る → P1 サイドを取る → P2 サイドを取る → P1 ワザ → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 5, "prizes_given": 1, "attacked": true, "damage": 370, "energy_delta": 0, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "public_lethal_risk": false}
基準の途中列・停止点：{"path": [{"actor": 0, "kind": "bomb", "target": "1:13", "card": "0:11", "payment": []}, {"actor": 0, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}, {"actor": 1, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}], "stop": "public_prize_boundary"}
未知境界で止めた前半列：[{"path": [{"actor": 0, "kind": "attack", "target": null, "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}], "stop": "opponent_choice", "certified": false}, {"path": [{"actor": 0, "kind": "hadou_seeker", "target": "0:0", "card": null, "payment": []}], "stop": "unknown_information", "certified": false}]
同じ先頭手ならBを維持する。公開のサイド枚数で終局を判定し、未知の取得カードは使わない。

## 4. メガレックウザ — rayquaza-known-acceleration

観測phase：main
前提：[{"kind": "RAYQUAZA_ENERGY", "name": "レックウザ：色条件・加速・移動", "targets": ["0:0"], "prerequisites": {"attackers": {"0:0": {"evolution_required": false, "desired_definition": "official:50396", "entered_turn": 0, "evolved_turn": 0, "current_turn": 3, "evolution_timing_legal": false, "known_evolution_cards": [], "missing_colors": {}, "missing_energy": 1, "attachment_used": false, "active": true, "goods_locked": false, "retreat_cost": 2, "needs_benching": false, "attack_lock": false, "conditions": [], "ability_enabled": true, "known_acquisition": ["golden_flame"], "known_energy_cards": ["0:45", "0:49", "0:50"], "known_card_locations": {}, "legal_acceleration": ["golden_flame"]}}, "known_fire": 3, "public_accelerators": ["0:13"], "finish_possible": true}, "conditional": false}]
Bの先頭手：エネルギー手貼り
Eの実行先頭手：エネルギー手貼り
判断：baseline_certified_win／上書き False
基準の完了経路：P1 エネルギー手貼り → P1 こんじきのほのお → P1 ワザ → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 250, "energy_delta": 3, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "public_lethal_risk": false}
探索で確認した経路：P1 エネルギー手貼り → P1 こんじきのほのお → P1 ワザ → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": true, "damage": 250, "energy_delta": 3, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "public_lethal_risk": false}
基準の途中列・停止点：{"path": [{"actor": 0, "kind": "attach", "target": "0:0", "card": "0:49", "payment": []}, {"actor": 0, "kind": "golden_flame", "target": "0:13", "card": "0:13", "payment": ["0:45", "0:50"]}, {"actor": 0, "kind": "attack", "target": null, "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "prize", "target": "0", "card": null, "payment": []}], "stop": "public_prize_boundary"}
未知境界で止めた前半列：[]
同じ先頭手ならBを維持する。公開のサイド枚数で終局を判定し、未知の取得カードは使わない。

## 5. ドラパルト — dragapult-counter-distribution

観測phase：phantom_counters
前提：[{"kind": "DRAGAPULT_COUNTERS", "name": "ドラパルト：進化・打点とダメカン配分", "targets": ["0:3"], "prerequisites": {"counter_phase": true, "public_targets": [["1:16", -130], ["1:0", 10], ["1:1", 20]], "adrena_sources": [], "finish_possible": true}, "conditional": false}]
Bの先頭手：ダメカンを1個のせる
Eの実行先頭手：ダメカンを1個のせる
判断：baseline_certified_win／上書き False
基準の完了経路：P1 ダメカンを1個のせる → P1 ダメカンを1個のせる → P1 ダメカンを1個のせる → P1 ダメカンを1個のせる → P1 ダメカンを1個のせる → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": false, "damage": 50, "energy_delta": 0, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "public_lethal_risk": false}
探索で確認した経路：P1 ダメカンを1個のせる → P1 ダメカンを1個のせる → P1 ダメカンを1個のせる → P1 ダメカンを1個のせる → P1 ダメカンを1個のせる → P1 サイドを取る → P1 サイドを取る → P1 サイドを取る
共通サンプル2件の終端評価：{"win": true, "loss": false, "prizes_taken": 3, "prizes_given": 0, "attacked": false, "damage": 50, "energy_delta": 0, "energy_spent": 0, "supporter_used": false, "retreat_used": false, "main_ready": 1, "followup_ready": 0, "public_lethal_risk": false}
基準の途中列・停止点：{"path": [{"actor": 0, "kind": "phantom_counters", "target": "1:0", "card": null, "payment": []}, {"actor": 0, "kind": "phantom_counters", "target": "1:1", "card": null, "payment": []}, {"actor": 0, "kind": "phantom_counters", "target": "1:1", "card": null, "payment": []}, {"actor": 0, "kind": "phantom_counters", "target": "1:0", "card": null, "payment": []}, {"actor": 0, "kind": "phantom_counters", "target": "1:1", "card": null, "payment": []}, {"actor": 0, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}, {"actor": 0, "kind": "bomb_prize", "target": "0", "card": null, "payment": []}], "stop": "public_prize_boundary"}
未知境界で止めた前半列：[]
同じ先頭手ならBを維持する。公開のサイド枚数で終局を判定し、未知の取得カードは使わない。

## 反例と同値確認

同じfixtureの取得サイドの内容を変えた試験、チェンジ後の順番とRNGを変えた試験、未知のコピートップ、予算不足、Shadow、plugins無効を専用試験で確認。未知のコピーを都合のよいカードと仮定した成功例は作らない。
plugins無効の5デッキ全ゲームは、同じノード予算のD1と終局hashが一致。機能用seed1644200〜1644207は独立評価へ使わない。

## 6. 独立対戦の上書き例 — メガルカリオZ

seed 1844000、step 87、番7。理由WIN_NOW。
Bの先頭手：にげあしドロー
実際の先頭手：夜のタンカ
代替列：夜のタンカ → 進化 → カースドボム → サイドを取る → ワザ → サイドを取る → サイドを取る → サイドを取る
基準の比較：未知/地平線等で未完了。代替の終局勝利のみを根拠とする限定例外。
対戦全体への因果的寄与は未確定。強さ改善の件数として機能例と合算しない。

## 7. 独立対戦の上書き例 — メガルカリオZ

seed 1844000、step 108、番12。理由WIN_NOW。
Bの先頭手：にげる
実際の先頭手：カースドボム
代替列：カースドボム → サイドを取る → カースドボム → サイドを取る → ワザ → サイドを取る → サイドを取る
基準の比較：未知/地平線等で未完了。代替の終局勝利のみを根拠とする限定例外。
対戦全体への因果的寄与は未確定。強さ改善の件数として機能例と合算しない。

## 8. 独立対戦の上書き例 — イルカマン

seed 1844001、step 72、番7。理由WIN_NOW。
Bの先頭手：エネルギー手貼り
実際の先頭手：なみのりビーチ
代替列：なみのりビーチ → ワザ → サイドを取る → サイドを取る
基準の比較：未知/地平線等で未完了。代替の終局勝利のみを根拠とする限定例外。
対戦全体への因果的寄与は未確定。強さ改善の件数として機能例と合算しない。

## 9. 独立対戦の上書き例 — メガルカリオZ

seed 1844001、step 54、番8。理由WIN_NOW。
Bの先頭手：ワザ
実際の先頭手：夜のタンカ
代替列：夜のタンカ → 進化 → カースドボム → サイドを取る → サイドを取る → ワザ → サイドを取る
基準の比較：未知/地平線等で未完了。代替の終局勝利のみを根拠とする限定例外。
対戦全体への因果的寄与は未確定。強さ改善の件数として機能例と合算しない。

## 10. 独立対戦の上書き例 — メガルカリオZ

seed 1844001、step 56、番8。理由WIN_NOW。
Bの先頭手：カースドボム
実際の先頭手：カースドボム
代替列：カースドボム → サイドを取る → サイドを取る → ワザ → サイドを取る
基準の比較：未知/地平線等で未完了。代替の終局勝利のみを根拠とする限定例外。
対戦全体への因果的寄与は未確定。強さ改善の件数として機能例と合算しない。

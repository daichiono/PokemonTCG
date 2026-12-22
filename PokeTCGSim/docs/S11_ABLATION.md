# S11-I1：戦術評価のアブレーション・感度分析

承認状態の更新：S11-I1はユーザー承認済み。次工程I2も実施完了し、結果は [S11_MULTIPLIER_GA.md](S11_MULTIPLIER_GA.md)。以下はI1実施時の分析記録。

S11-Hはユーザー承認済み。I1のみ実施。Hの式・ID、S9重み、正式AI、Baseline、ルール、固定レシピを維持し、GAは実行していない。

<!-- i1-summary -->
## エグゼクティブサマリー

18,960戦・54構成評価を完了。引分217、未完了0、異常0。Hの式・既存ID・S9重みは不変。0%と100%は両基準で各254観測に一致し、全0%対戦でもH安全処理による基準行動との差は0件。ただし人工的な反例では安全処理の差があり、0%は厳密には「H安全処理付き基準」と定義する。

- focus-real_followup-25: 独立確認で基準比+2.99pt、95% seed区間[+0.90, +4.86]。H100%比は+0.69pt、区間[-0.14, +1.60]。
- global-50: 独立確認で基準比+2.29pt、95% seed区間[-0.42, +5.21]。H100%比は+0.00pt、区間[-1.88, +1.67]。

全H100%の独立確認は基準比+2.29ptで区間は0を含む。全項目を弱めれば一律に改善するという結果ではない。real_followup25%は有望なI2初期個体だが、H100%への上積みの確証・最適倍率・全デッキ改善・正式昇格は未確認。I2/I3は未着手。
<!-- /i1-summary -->

## 実験条件と解釈

同型込み15対面×先後2×候補配置2＝1seed・1相手あたり60戦。同型は一つのデッキに4戦/seed、非同型は各デッキに2戦ずつ（対面全体4戦）の寄与で、S11-Fと同じ集計。各デッキは12戦/seed/相手。分母は予定対戦数で引分は勝利に加点しない。
screen=814000〜814001、compare=824000〜824003、confirm=834000〜834007、formal=844000〜844003。screenの相手は8baのみ、後続はBaseline・正式・8ba。将来のI2/S12予約は計画JSON参照。
区間は対戦を独立扱いせずseedブロックのペアbootstrap 2,000回。2/4/8ブロックでは尾部・モデル誤差を十分表せない。多数比較の未調整の記述的区間で、下限が正でも確定した改善・正式昇格の証拠とは呼ばない。
## 段階別の結果

### screen

| 構成 | 戦数 | 勝率 | 基準差pt | 95% seed区間pt | 未完了 | 判断ms |
|---|---:|---:|---:|---|---:|---:|
| zero | 120 | 49.17% | +0.00 | [+0.00, +0.00] | 0 | 0.97 |
| full | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 0.92 |
| groups-C | 120 | 49.17% | +0.00 | [+0.00, +0.00] | 0 | 1.71 |
| groups-B | 120 | 47.50% | -1.67 | [-3.33, +0.00] | 0 | 1.59 |
| groups-BC | 120 | 47.50% | -1.67 | [-3.33, +0.00] | 0 | 1.52 |
| groups-A | 120 | 48.33% | -0.83 | [-3.33, +1.67] | 0 | 1.71 |
| groups-AC | 120 | 48.33% | -0.83 | [-3.33, +1.67] | 0 | 1.64 |
| groups-AB | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 1.68 |
| only-post_energy | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 1.55 |
| without-post_energy | 120 | 47.50% | -1.67 | [-5.00, +1.67] | 0 | 1.51 |
| only-route_preservation | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 1.14 |
| without-route_preservation | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 1.07 |
| only-real_followup | 120 | 47.50% | -1.67 | [-3.33, +0.00] | 0 | 0.99 |
| without-real_followup | 120 | 49.17% | +0.00 | [-3.33, +3.33] | 0 | 1.01 |
| only-copy_route | 120 | 49.17% | +0.00 | [-1.67, +1.67] | 0 | 0.97 |
| without-copy_route | 120 | 49.17% | +0.00 | [-1.67, +1.67] | 0 | 1.36 |
| only-public_bomb | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 1.18 |
| without-public_bomb | 120 | 49.17% | +0.00 | [-1.67, +1.67] | 0 | 1.27 |
| only-bomb_sequence | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 0.98 |
| without-bomb_sequence | 120 | 47.50% | -1.67 | [-3.33, +0.00] | 0 | 1.00 |
| only-public_acceleration | 120 | 49.17% | +0.00 | [+0.00, +0.00] | 0 | 1.04 |
| without-public_acceleration | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 0.92 |
| only-deck_horizon | 120 | 49.17% | +0.00 | [+0.00, +0.00] | 0 | 0.86 |
| without-deck_horizon | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 0.97 |
| only-disruption_exit | 120 | 49.17% | +0.00 | [+0.00, +0.00] | 0 | 0.88 |
| without-disruption_exit | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 1.16 |
| global-25 | 120 | 49.17% | +0.00 | [-1.67, +1.67] | 0 | 1.11 |
| global-50 | 120 | 53.33% | +4.17 | [+3.33, +5.00] | 0 | 1.02 |
| global-75 | 120 | 49.17% | +0.00 | [+0.00, +0.00] | 0 | 1.13 |
| global-150 | 120 | 46.67% | -2.50 | [-3.33, -1.67] | 0 | 1.03 |
| focus-post_energy-25 | 120 | 45.83% | -3.33 | [-5.00, -1.67] | 0 | 0.90 |
| focus-post_energy-50 | 120 | 47.50% | -1.67 | [-1.67, -1.67] | 0 | 0.97 |
| focus-post_energy-75 | 120 | 48.33% | -0.83 | [-1.67, +0.00] | 0 | 0.92 |
| focus-post_energy-150 | 120 | 47.50% | -1.67 | [-3.33, +0.00] | 0 | 0.89 |
| focus-real_followup-25 | 120 | 50.00% | +0.83 | [-3.33, +5.00] | 0 | 0.89 |
| focus-real_followup-50 | 120 | 47.50% | -1.67 | [-5.00, +1.67] | 0 | 0.90 |
| focus-real_followup-75 | 120 | 47.50% | -1.67 | [-3.33, +0.00] | 0 | 0.89 |
| focus-real_followup-150 | 120 | 47.50% | -1.67 | [-1.67, -1.67] | 0 | 0.88 |

### compare

| 構成 | 戦数 | 勝率 | 基準差pt | 95% seed区間pt | 未完了 | 判断ms |
|---|---:|---:|---:|---|---:|---:|
| zero | 720 | 52.22% | +0.00 | [+0.00, +0.00] | 0 | 0.86 |
| full | 720 | 58.33% | +6.11 | [+2.36, +9.44] | 0 | 0.88 |
| global-50 | 720 | 54.03% | +1.81 | [-0.69, +3.89] | 0 | 0.89 |
| focus-real_followup-25 | 720 | 57.22% | +5.00 | [+1.53, +8.06] | 0 | 0.88 |
| groups-C | 720 | 52.22% | +0.00 | [+0.00, +0.00] | 0 | 0.87 |
| only-copy_route | 720 | 53.75% | +1.53 | [-0.56, +3.61] | 0 | 0.86 |
| only-deck_horizon | 720 | 52.22% | +0.00 | [+0.00, +0.00] | 0 | 0.86 |
| only-disruption_exit | 720 | 52.22% | +0.00 | [+0.00, +0.00] | 0 | 0.86 |

### confirm

| 構成 | 戦数 | 勝率 | 基準差pt | 95% seed区間pt | 未完了 | 判断ms |
|---|---:|---:|---:|---|---:|---:|
| zero | 1440 | 54.93% | +0.00 | [+0.00, +0.00] | 0 | 0.86 |
| full | 1440 | 57.22% | +2.29 | [-0.49, +4.51] | 0 | 0.98 |
| focus-real_followup-25 | 1440 | 57.92% | +2.99 | [+0.90, +4.86] | 0 | 0.95 |
| global-50 | 1440 | 57.22% | +2.29 | [-0.42, +5.21] | 0 | 1.45 |

### formal

| 構成 | 戦数 | 勝率 | 基準差pt | 95% seed区間pt | 未完了 | 判断ms |
|---|---:|---:|---:|---|---:|---:|
| zero | 720 | 52.22% | +0.00 | [+0.00, +0.00] | 0 | 1.47 |
| full | 720 | 54.31% | +2.08 | [-1.11, +4.44] | 0 | 0.90 |
| focus-real_followup-25 | 720 | 55.00% | +2.78 | [+1.39, +5.00] | 0 | 0.97 |
| global-50 | 720 | 54.44% | +2.22 | [-0.83, +6.11] | 0 | 0.81 |

## デッキ別・対面別・先後・固定相手

全構成のデッキ5種・対面15組・先後・相手別の勝率差と区間は `benchmarks/S11_ABLATION_RESULTS.json` の各comparisonに保持する。

### 独立確認：focus-real_followup-25

| デッキ | 勝率 | 基準差pt | 95% seed区間pt |
|---|---:|---:|---|
| water | 63.54% | +4.51 | [-1.04, +9.38] |
| slowking | 37.50% | -0.35 | [-5.90, +4.17] |
| lucario | 63.54% | +2.43 | [-2.78, +7.64] |
| rayquaza | 60.76% | +4.51 | [+0.00, +9.03] |
| dragapult | 64.24% | +3.82 | [-3.12, +10.07] |

### 独立確認：global-50

| デッキ | 勝率 | 基準差pt | 95% seed区間pt |
|---|---:|---:|---|
| water | 63.19% | +4.17 | [-2.78, +10.42] |
| slowking | 38.54% | +0.69 | [-4.51, +5.21] |
| lucario | 63.19% | +2.08 | [-2.08, +6.94] |
| rayquaza | 60.76% | +4.51 | [+0.00, +9.38] |
| dragapult | 60.42% | -0.00 | [-6.60, +6.25] |

## 戦術指標・重複評価

各構成とデッキ別に、初回通常攻撃・コピー/主力準備/進化/主力攻撃の観測時期、通常攻撃なし、合法攻撃が存在した自分番の割合、後続準備、退避回数、準備喪失の固定H素点による代理指標、山札切れ敗北、基準との同一観測行動不一致、項目別符号/点数分布を保存した。未観測の時期はnull/欠測であり、攻撃できた試合だけの平均と区別する。
ギガインパクト制限後の次自分番攻撃、ボム後同一番の通常攻撃、妨害攻撃/主力攻撃、ダメカン/ボム後のサイド取得も計測。終局reasonと最終の自分の攻撃種別は文脈として保持する。能力勝利/通常攻撃勝利の厳密な因果分類は未計測であり、reason名だけで推定しない。通常攻撃なしを失策とはしない。
合法攻撃番の分母は少なくとも1回main判断を観測した自分番。準備喪失はraw route_preservation<=−70またはpost_energy<0であり真の最適性ラベルではない。後続は凍結Hのactual_followups定義。試合中の観測を足し合わせた比率で、ゲームごとの単純平均ではない。
選択手と全候補の分布は別保存。全候補分布は非0だけを数え、0件数はcandidate_evaluationsとの差。co-occurrenceと符号・実例を示すが、相関だけで価値の重複や因果関係を断定しない。

- compare/zero: 通常攻撃なし9.17%、合法攻撃番49.10%、基準行動不一致0.00%、新点優勢0.00%。
- compare/full: 通常攻撃なし5.42%、合法攻撃番54.87%、基準行動不一致4.68%、新点優勢0.17%。
- confirm/focus-real_followup-25: 通常攻撃なし5.76%、合法攻撃番56.19%、基準行動不一致3.79%、新点優勢0.19%。
- confirm/global-50: 通常攻撃なし5.56%、合法攻撃番56.23%、基準行動不一致2.51%、新点優勢0.05%。

## 計算資源

全18,960戦、累積監視時間11.68分/90分。CPU平均41.44%・最大88.04%、Jobピーク299.99MiB。温度取得不能。CPU使用率で熱的安全を保証しない。4GiB Job制限、Below Normal、pilot2worker→最大4worker。OS/BIOS/ファン設定は不変。

## 限界と次工程

第3段階の候補は第2段階後に凍結し、確認結果で倍率を選び直していない。正式ベースへの移植も同じ凍結倍率。I1の独立確認はS12の正式最終と別であり、今回のseedは以後の変更後モデルの独立最終へ再利用しない。
Hの評価式に見つかった構造上の問題は診断と修正案に留める。I2の初期集団・探索範囲は別文書に記録し、I2/I3・GA・正式採用・タグ・mainマージは開始しない。






## 補足分析

### グループの相互作用と防御過多仮説

以下は同じ2seedの差の差。A×BはμAB−μA−μB+μ0。比較構成の単純な勝率差とは別で、少数seedの記述的な交互作用である。

| 交互作用 | 差pt | 95% seed区間pt |
|---|---:|---|
| A*B | +1.67 | [+1.67, +1.67] |
| A*C | +0.00 | [+0.00, +0.00] |
| B*C | +0.00 | [+0.00, +0.00] |
| A*B*C | +0.00 | [+0.00, +0.00] |

A+Bの攻撃可能番57.1%・通常攻撃なし7.5%に対し、Aのみ57.6%/6.7%、基準54.5%/10.0%。A+Bが基準より一律に防御過多という証拠はない。一方、Aのみより攻撃なしが増える差はあり、攻撃速度だけで良否を断定しない。

### 個別追加・除外の読み方

単独追加は基準との差、除外は**H100%との差**。除外が正なら、その2seedでは項目を外した方が良かったという意味。効果は他項目に依存し、永久削除の根拠にしない。

| 項目 | 単独追加−基準pt | 除外−H100%pt | 除外95%区間pt |
|---|---:|---:|---|
| post_energy | -0.83 | -0.83 | [-5.00, +3.33] |
| route_preservation | -0.83 | +0.00 | [+0.00, +0.00] |
| real_followup | -1.67 | +0.83 | [-1.67, +3.33] |
| copy_route | +0.00 | +0.83 | [-1.67, +3.33] |
| public_bomb | -0.83 | +0.83 | [+0.00, +1.67] |
| bomb_sequence | -0.83 | -0.83 | [-1.67, +0.00] |
| public_acceleration | +0.00 | +0.00 | [+0.00, +0.00] |
| deck_horizon | +0.00 | +0.00 | [+0.00, +0.00] |
| disruption_exit | +0.00 | +0.00 | [+0.00, +0.00] |

感度を追加したのは事前ルールで選んだpost_energyとreal_followup。両項目の0%（without）、25/50/75/100/150%（full-context）の6点を測った。route_preservationとcopy_routeは単独/除外と共通倍率の評価であり、個別の中間倍率は未測定。

### 評価点の重複と構造上の留保

倍率0%はそのコードの数値寄与を0にする。H内部で他項目の概念を参照する条件分岐まで消す実験ではない。したがってグループは数値項目の分解であり、独立した戦術知識の分解ではない。

- energy/route duplicate: Rayquaza612018 Step10: base15, post_energy -70, route_preservation -140 and -70; common preparation loss appears in three terms。修正案: separate paid-energy loss, immediate attack availability and positioning value; cap/avoid duplicated future-loss penalties after approval。

- group conceptual coupling: route_preservation protected branch calls public_danger (bomb+acceleration) even if B multipliers are zero。修正案: distinguish independent numeric-factor ablation from removal of threat knowledge; separate threat inputs in a future approved formula revision。

- public_bomb label conflation: MOVES protected bonus +45 is emitted under public_bomb even for ordinary attack or acceleration danger。修正案: future generic protection feature and separate bomb-specific increment; current H unchanged。

- readiness overlap: energy transfer/attachment may receive post_energy, real_followup, copy_route and retained energy/readiness/followup simultaneously。修正案: retain separate milestone explanations and inspect marginal contribution rather than inferring duplicate usefulness from correlation。

- one-attachment route approximation: active_route considers current active and one known attachment, not a full switch/attachment plan。修正案: future short legal path validation; do not silently correct H during I1。

同じ価値の二重計上と、別の成立条件への適切な加点は区別する。全候補の同時出現数と具体例は以下。これらの式はI1で変更していない。

| 組合せ | 全候補の同時出現数 |
|---|---:|
| post_energy*route_preservation | 50719 |
| post_energy*real_followup | 21487 |
| route_preservation*public_bomb | 2742 |
| real_followup*copy_route | 360 |
| public_bomb*bomb_sequence | 0 |

public_bombとbomb_sequenceは現在の式で適用行動の種類が分かれ、同一候補での同時出現は0。それでも連続した判断・盤面を通じた相互作用はあり、無相互作用の証明ではない。

具体例（独立確認後の説明用抽出で、再選定には使わない）：

- candidate:post_energy*route_preservation: seed834000 Step7 retreat、既存6点、新項目{'post_energy': -35, 'route_preservation': -140}。
- candidate:post_energy*real_followup: seed834000 Step48 surfing_beach、既存307点、新項目{'post_energy': 65, 'public_bomb': 45, 'real_followup': -25}。
- candidate:route_preservation*public_bomb: seed834000 Step94 surfing_beach、既存208点、新項目{'route_preservation': -90, 'public_bomb': 45, 'real_followup': 25}。
- deck_horizon*base_draw: seed834000 Step206 lillie、既存270点、新項目{'deck_horizon': -80}。
- candidate:real_followup*copy_route: seed834000 Step83 attach、既存264点、新項目{'post_energy': 35, 'real_followup': 25, 'copy_route': 20}。

### 問題局面と対照ケース

全100%は正式/作業親ベースとも各254観測で既存Hと全候補・採用手が一致。全0%も両基準の同じ観測で採用手一致。全0%実対戦の安全処理差も0件だが、人工的反例ではH安全処理の有無で差が出るため一般同値は主張しない。倍率の符号反転は禁止し、各Factorを既存S9と同じ四捨五入規約で個別に整数化する。

| Rayquaza Step10倍率 | にげる点 | 選択 |
|---:|---:|---|
| 0% | 15 | retreat |
| 25% | -56 | end_turn |
| 50% | -125 | end_turn |
| 75% | -196 | end_turn |
| 100% | -265 | end_turn |
| 150% | -405 | end_turn |

25%ですでに番終了へ変わる局所例だが、その倍率が全体で最適とはならない。

| 対照 | 0/25/50/75/100/150%の選択 |
|---|---|
| protect-retreat | retreat / retreat / retreat / retreat / retreat / retreat |
| public-protection-retreat | retreat / retreat / retreat / retreat / retreat / retreat |
| draw-needed | scouting_orders / scouting_orders / scouting_orders / scouting_orders / scouting_orders / scouting_orders |
| draw-reserve | scouting_orders / scouting_orders / attack / attack / attack / attack |
| disruption-stay | attack / attack / attack / attack / attack / attack |
| disruption-to-main | retreat / retreat / retreat / retreat / retreat / retreat |
| fatal-bomb | hadou_seeker / hadou_seeker / hadou_seeker / hadou_seeker / hadou_seeker / hadou_seeker |
| winning-bomb | bomb / bomb / bomb / bomb / bomb / bomb |

全fixtureで60枚のカード保存・状態整合性と合法手を検証。保護対照は未知手貼りを加えない公開打点で、生存差を確認した。ドロー抑制の初回fixtureは実際には攻撃不能だったため、主力に正しい色を付けてベンチにドロー役を置く対照へ訂正し、初回JSONも保存した。ボム勝利対照も競合する即時攻撃を除いてボムだけの即時勝利を確認した。これは検証fixtureの修正であり、H式・本実験・独立選抜は不変。

### 活性の小さい項目と追加検証

独立確認H100%の全候補の非0点は、public_acceleration312件、deck_horizon16件、disruption_exit1,090件。正負分布はJSONに保持する。Cグループや個別項目で勝率/状態が変わらない条件があり、今回の短い固定対戦では識別力が低い。山札終盤・妨害移行・公開加速の専用fixtureで意味を残し、項目を永久削除しない。

### 統計・計測の注意

JSONに追加のseedクラスタt区間も併記した（n=2/4/8、df=1/3/7）。主解析のbootstrapや事前選抜を置き換えず、多重比較未調整・選抜の上振れ・小標本を明示する。探索段階の正の区間だけで有効性を確定しない。
全0%でも特徴量計算自体は行うため、その判断時間は素のS9基準AIの速度ではない。行動一致率の分母には強制選択も含む。準備喪失や後続はHの近似を使う代理指標で、勝敗とは独立の最適性ラベルではない。未観測の時期はobserved=0/mean_turn=nullで示す。
能力勝利と通常攻撃勝利の厳密な最終原因、ダメカン/ボムによるサイドの厳密な因果帰属は未計測。共有きぜつ処理のreason名や直近の自分の行動だけでは、相手の自己きぜつ・選択待ちを区別し切れない。counter_or_bomb_prizesは直近行動との関連を数える暫定代理値であり、確定した取得原因として比較しない。I2前に両者の公開イベント由来の原因IDを引き継ぐ計測を追加する案とし、I1の勝敗・条件は変更しない。
連続計算は約11.7分で50分に達せず、冷却休止は0回。CPU85%以上は一時的で6サンプル継続の停止条件には達しなかった。温度は取得しておらず、熱的安全性の達成は確認できない。
報告・回帰試験の処理時間は対戦Jobの累積700.67秒とは別。90分を使い切る追加実験は行わない。

### 検証・保存・再実行

Simulator全体158/158と、後から追加した停止再開/並列一致・seedクラスタ集計の2試験を含むI1専用7/7が成功（ユニーク160件）。Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。H/S9/Baseline/ルール/効果/Sharedに差分なし。
オフライン検証は172DBのquick_check、全条件セル・版・seed、前段階だけに基づく選抜順、正式ベース移植の同倍率、H ID、90分枠を照合した。結果digestは s11-i1-verification.json に保存。新規対戦は0。
ローカル正本は PokeTCGSim/data/training_runs/s11-i1-ablation/。study-state.json=finished、operations.json.active=false。生DB・詳細ログ・ローカルAI設定・非公開リプレイはGit除外。完了後の--run再開・追加学習は行わない。
既存Python環境で PYTHONPATH=PokeTCGSim/src;.python-deps を設定し、以下で新規対戦なしに確認/再集計できる。

```powershell
python PokeTCGSim/benchmarks/s11_ablation_verify.py
python PokeTCGSim/benchmarks/s11_ablation.py --report
python PokeTCGSim/benchmarks/s11_ablation_interpret.py
```

回帰スクリプト s11_ablation_regression.py は旧5敗戦の再現と対照fixtureを実行するため、単なる閲覧には保存済みJSONを使う。途中停止の未完了実験を再開する場合だけ --prepare --run でソース/設定を照合し、元の累積予算と未処理IDを維持する。
新cloneでは生DBやAI設定実体は復元されない。設定の復元は結果JSON/初期集団のbase_parametersを既存S9 register_parametersで元IDへ戻し、ablation.register(settings)の返却ID一致を確認する。旧基準/H/ablationソースが異なれば拒否する。既使用seedで新しい独立評価を作らない。

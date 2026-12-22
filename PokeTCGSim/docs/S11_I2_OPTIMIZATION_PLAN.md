# S11-I2 評価関数再最適化計画（完了・レビュー待ち）

実行結果：S11-I1はユーザー承認済み。S11-I2は集団6・子6・3世代、共通9倍率のみのGAを完了しレビュー待ち。47,520戦、世代内生成18体＋初期補充1体、作業親更新0回。学習後親は開始親s11i-2a1e18957f71dfaf（real_followup25%、他100%）のままで、追加学習による改善は確認できない。独立24seedでは0%対照比+1.67pt、H100%比+0.37pt（後者の95%区間は0を含む）。正式AI・Baseline・H式/安全処理/旧ID・S9重み・ルール・固定レシピは不変。I3/S12・正式昇格・タグ・mainマージは未実施。 詳細は [S11_MULTIPLIER_GA.md](S11_MULTIPLIER_GA.md)。

ユーザーがS11-I1を承認し、I2開始を指示。以下のI1提案に基づきGAを実施する。正式昇格・予算増枠・I3/S12/S13は未承認。今回の確定条件は先頭の追記を優先。

## I2開始時の確定条件

集団6・子6・3世代。初期5構成＋optimizer_seed913025の範囲内変異1体。学習4seed/世代914000〜914011、検証8seed/世代924000〜924023、独立24seed934000〜934023。独立では学習親・開始親・0%・H100%の4役を凍結し、追加学習効果を開始親と直接比較する。この対照追加により上限を51,840戦とする。同一版が同じsplitの複数役に現れた場合は実対戦を共有する。独立結果から候補を選び直さない。

S11-Eのtournament2・mixed交叉75%・変異1〜3gene±25/50・elite2を新9gene契約へ接続。block交叉はHのA/B/C群を単位とし、旧S9のcommon/deckブロックを誤用しない。検証ゲートは既存accepted関数を無変更で呼ぶ。Hの式を変更せず倍率で探索する。

資源上限90分・4worker・4096MiB・Below Normal。pilot2workerの最初の学習720戦を再利用。推定時間はpilot速度の1.5倍を4workerの保守値として開始前に照合。温度は取得不能。計画JSONがソース/レシピ指紋と既使用DB seed監査を保存する。

## 初期集団

`benchmarks/s11-i2-initial-population.json` に実測済みの0%（S11-F作業親相当・H固定安全処理付き）、H100%、候補比較へ進めたアブレーション、共通50%、real_followup25%を保存した。候補の適格性はscreen/compareに基づき、独立確認結果で遺伝子を変更していない。
主な初期個体はreal_followup25%（他8項目100%）、共通50%、0%、全100%、copy_route単独。前者は基準比の改善がI1独立確認と正式ベースの別seedでも見られたが、H100%との差は未確定。全100%・0%も対照として残し、単一の勝者へ収束させない。Cのみ/deck_horizon単独/disruption_exit単独は比較用4seedで基準と全状態ハッシュが同じで、保存するが行動の多様性を増したとは数えない。集団6にする場合の6体目はI2開始後に許可された新規生成と適格性確認で補う案で、I1では生成しない。

## 項目別の推奨

初期主個体は実測済みreal_followup25%構成。下表は初期主個体と探索範囲の提案であり、新しい未検証の合成個体を正式採用するものではない。低活性項目も永久削除せず、限定探索/固定対照を選べるようにする。

| 項目 | I2対象 | 初期主個体% | 範囲% | 共通/デッキと追加検証 |
|---|---|---:|---|---|
| post_energy | 優先 | 100 | 0–150 | 共通。routeと同じ準備喪失の重複、供給元/先、色と支払後の対照を維持 |
| route_preservation | 優先 | 100 | 0–100 | 共通。25%でも局所退避を抑制するが個別中間倍率は未測。保護/交代を失わないこと |
| real_followup | 優先 | 25 | 0–100 | 共通。post/copyと重複し得る。0/25/50/100を初期に分散 |
| copy_route | 優先 | 100 | 0–150 | H内でヤドキングに限定済み。compareの単独追加が+1.53pt、全体CIは0を含む。追加のデッキ別geneを重ねない |
| public_bomb | 条件付き | 100 | 0–100 | 共通。ただし通常打点の保護ボーナスも含むため命名/分岐の問題を認識 |
| public_acceleration | 低活性・限定探索 | 100 | 0–100 | 共通。公開加速源の専用対照を追加、0固定対照と比較。手札所持を断定しない |
| bomb_sequence | 条件付き | 100 | 0–150 | 共通。ボム系と終局勝利の役割を分離し、安全処理は固定 |
| deck_horizon | 低活性・限定探索 | 100 | 0–100 | 共通。必要ドロー/枯渇の対照は維持。長期戦を別検証し永久削除しない |
| disruption_exit | 低活性・限定探索 | 100 | 0–100 | H内でドラパルトに限定済み。主力移行/妨害維持を確認、0固定対照を残す |

最初は共通9geneのみとし、既存S9重みは固定する。copy/disruptionは既にデッキ限定であり、さらに全デッキ×9geneへ拡大しない。デッキ別のpost/route/real補正は独立した根拠・予算・検証seedを設けて次の比較とする。

I2前の計測補強案として、両者の公開イベントをまたぐサイド取得/終局の原因IDを保持する。I1の終局reasonや直近自行動だけから能力勝利を断定しない。

## 相互作用・式の修正案

- energy/route duplicate: separate paid-energy loss, immediate attack availability and positioning value; cap/avoid duplicated future-loss penalties after approval。I1では修正していない。
- group conceptual coupling: distinguish independent numeric-factor ablation from removal of threat knowledge; separate threat inputs in a future approved formula revision。I1では修正していない。
- public_bomb label conflation: future generic protection feature and separate bomb-specific increment; current H unchanged。I1では修正していない。
- readiness overlap: retain separate milestone explanations and inspect marginal contribution rather than inferring duplicate usefulness from correlation。I1では修正していない。
- one-attachment route approximation: future short legal path validation; do not silently correct H during I1。I1では修正していない。

同じ価値の重複を倍率で補償するのか、意味を分離した別版の式へ改めるのかをユーザーの次指示で決める。無断で式を変更したGAを走らせない。

## 採用基準と実験規模案

既存S11-Eの集団/交叉/エリート/多様性と停止再開を利用する案。ただし新9gene契約の接続・試験はI2で別途必要。完走、正の差、seedブロック区間下限正、デッキ/相手別10pt超退行なしの既存ゲートを緩和しない。正式AI昇格はS12の別評価とする。
小さい案は集団6・子6・最大3世代、学習4seed/世代、検証8seed/世代、独立確認24seed。固定3相手・15対面・先後/配置均等なら学習25,920＋検証8,640＋3者独立12,960＝47,520戦。I1の速度を強さや将来速度の保証にせず、再pilotで予算を決める。予算不足時は候補/世代を事前に減らし、対面/先後を欠かさない。
I2学習914000系・検証924000系、S12正式最終1014000系は予約だけで未使用。I2自身の独立24seed（例934000系）は開始前に既使用範囲と照合して別途予約する。I1の814000/824000/834000/844000系と単体815000、F/G/Hの使用済み範囲を流用しない。
I2で評価器/設定を凍結してからI3の探索比較へ進む。探索予算を揃え、I1主実験へ探索AIを後付けしない。

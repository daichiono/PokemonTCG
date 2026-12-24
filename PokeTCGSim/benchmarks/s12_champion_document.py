"""Render the reviewed-scope S12 recommendation from zero-match final reports."""
from pathlib import Path
from s12_final import ROOT, BENCH, read
from s12_atomic import write_json


def pct(value):
    return f'{100*value:.2f}%'


def prefix(path, text):
    marker = '<!-- S12-FINAL-HISTORY -->'
    old = path.read_text(encoding='utf-8')
    if marker in old:
        old = old.split(marker,1)[1].lstrip('\n')
    path.write_text(text.rstrip()+'\n\n'+marker+'\n\n'+old,encoding='utf-8')


def main():
    result=read(BENCH/'S12_FINAL_RESULTS.json'); extra=read(BENCH/'S12_FINAL_SUPPLEMENT.json')
    validation=read(BENCH/'S12_FINAL_VALIDATION.json')
    candidates=result['candidates']; resource=result['resource']
    primary=result['additional_same_opponent_comparisons']['F_minus_C']
    direct=result['direct_common_opponent_duels']['F_vs_C']
    ratio=candidates['F']['decision_ms']['mean']/candidates['C']['decision_ms']['mean']
    decision={'schema':'s12-champion-recommendation-1','status':'review_required',
              'simulation_champion':{'role':'C','version':candidates['C']['version']},
              'validation_champion':{'role':'C','version':candidates['C']['version']},
              'scope':'conditional recommendation for the five supported frozen recipes; arbitrary construction-version sensitivity unverified',
              'F_additional_score_gain_confirmed_in_this_final_mix':True,
              'F_gain_pt':primary['complete_case_delta_pt'],
              'F_gain_95pct_pt':primary['complete_case_seed_95pct_pt'],
              'F_mean_decision_cost_ratio_to_C':ratio,
              'rationale':'F has a small positive score gain, but about 5.9x mean decision cost, no extra known synthetic wins, and no demonstrated construction-change validation benefit. Recommend C for both uses; retain F as optional research comparator.',
              'formal_promotion':False,'official_AI_changed':False,
              'full_S12_complete':False,'remaining_gate':'actual recipe-version comparison blocked by unsupported card effects/references; user review required',
              'existing_promotion_criteria_relaxed':False,'main_merged':False,'tag_created':False}
    write_json(BENCH/'S12_FINAL_DECISION.json',decision)
    latest=read(BENCH/'S12_CHAMPION_RESULTS.json')
    latest.update(schema='s12-champion-final-review-1',status='independent_recommendation_complete_recipe_comparison_blocked_review_required',
                  champion_selected=True,selection_scope='recommendation only; no formal adoption',champion_recommendations=decision,
                  formal_promotion=False,independent_seeds_consumed=list(range(1014000,1014024)),
                  new_independent_final_games=11520,new_strength_matches=15420,
                  performance_reproducibility_game_executions=1440,
                  new_strength_match_count_scope='S12 saved pilot60 + screening3840 + independent11520; excludes speed/repro1440 and functional tests; uncommitted old screening repeats excluded',
                  tactical_match_metrics={'stage':'independent_final','file':'S12_FINAL_SUPPLEMENT.json',
                                          'construction_change_sensitivity':None},
                  screening_validation=read(BENCH/'S12_SCREENING_VALIDATION.json'),validation=validation,
                  final_source_manifest='s12-final-plan.json',report_label_correction='s12-final-report-label-amendment.json')
    write_json(BENCH/'S12_CHAMPION_RESULTS.json',latest)
    table=['|AI|勝/敗/分（各5,760視点）|勝率|得点率|Aとの差pt・95%区間|平均/P95 ms|',
           '|---|---:|---:|---:|---|---:|']
    for role,c in candidates.items():
        o=c['overall']; d=c['versus_A_same_opponent_conditions']; lo,hi=d['complete_case_seed_95pct_pt']
        table.append(f"|{role}|{o['wins']}/{o['losses']}/{o['draws']}|{pct(o['win_rate'])}|{pct(o['score_rate'])}|{d['complete_case_delta_pt']:+.2f} [{lo:+.2f}, {hi:+.2f}]|{c['decision_ms']['mean']:.3f}/{c['decision_ms']['p95']:.3f}|")
    decks=['|デッキ|A|B|C|F|','|---|---:|---:|---:|---:|']
    for deck in ('water','slowking','lucario','rayquaza','dragapult'):
        decks.append('|'+deck+'|'+'|'.join(pct(candidates[r]['by_deck'][deck]['score_rate']) for r in ('A','B','C','F'))+'|')
    matchups=['|対面|A|B|C|F|','|---|---:|---:|---:|---:|']
    for matchup in candidates['A']['by_matchup']:
        matchups.append('|'+matchup+'|'+'|'.join(pct(candidates[r]['by_matchup'][matchup]['score_rate']) for r in ('A','B','C','F'))+'|')
    speed=['|worker|同一480戦・秒|戦/分|100戦・秒|1,000戦・秒|10,000戦・秒|','|---:|---:|---:|---:|---:|---:|']
    for w,v in result['stability_speed']['workers'].items():
        speed.append(f"|{w}|{v['session_seconds']:.3f}|{v['games_per_minute']:.2f}|"+'|'.join(f"{v['estimated_seconds'][str(n)]:.2f}" for n in (100,1000,10000))+'|')
    human=['|実カードの条件（各1戦）|実カードのA側結果|C/CのA側得点率|F/FのA側得点率|','|---|---|---:|---:|']
    for row in extra['real_card_reference_comparison']:
        h=row['human_condition']; sim=row['simulation']
        human.append(f"|{h['version_a_id']} / {h['version_b_id']}・先攻{h['first_side']}|{'勝' if h['winner_side']=='A' else '敗'}|{pct(sim['C']['score_rate'])}|{pct(sim['F']['score_rate'])}|")
    lo,hi=primary['complete_case_seed_95pct_pt']; cumulative=resource['cumulative_seconds']
    doc=f'''# S12後半：独立最終評価・Champion推薦

**Simulation Champion、Validation ChampionともCを条件付き推薦する。正式AIは変更していない。** 独立評価と推薦は完了したが、実在する構築変更の対戦比較は未対応カードのため未達。S12全体を無条件の完了とはせず、ユーザーレビューを待つ。

Fは共通相手でCより **{primary['complete_case_delta_pt']:+.2f}ポイント**（95%対応seed区間 **{lo:+.2f}〜{hi:+.2f}**）高い。小幅な正の上積みは確認でき、ゼロや同等と断定しない。ただし平均判断コスト約{ratio:.2f}倍、合成既知勝利はC/Fとも6/6、構築差をより正しく評価する追加価値は未確認。今回は両用途にCを推薦し、Fは任意の補助比較候補として保持する。重要な構築変更でも、未対応レシピをC/Fへ渡して結論を出してよいという推薦ではない。

## 凍結と完了範囲

候補/共通固定相手A/B/C/F、既存の固定5版、revision4、15対面（同型5を含む）、先後・AI配置均等。独立seed1014000〜1014023は既存4,198DBとの重複を監査してから使用した。Baselineは安定性の問題、DはF同等の前半成績と高コストから主要候補外。正式AI・旧候補ID・式・重み・探索設定・ルール・レシピを変更していない。

開始前に[計画](S12_CHAMPION_PLAN.md)、`s12-final-plan.json`、速度試験後の`s12-final-scope.json`へ24seed・**11,520実戦/23,040候補視点**を凍結。全11,520戦完走、引分{result['physical_draws']}、未完了0、対戦エラー0。各候補5,760視点、先攻/後攻各2,880、各デッキ1,152視点。自己対戦の両視点や共有相手を独立の実戦として加算しない。

独立開始前の時間予測は余裕係数1.6込み1,440秒、実測は{resource['final_session_seconds']:.3f}秒。結果による追加seed・本数変更・係数調整はしなかった。独立用24seedは今後の変更後AIの新独立へ再利用禁止。1014024〜1014999は今回未使用。

## 共通相手の独立結果

{chr(10).join(table)}

得点率は（勝＋0.5×分）/完走、勝率は勝/完走。差の区間は対応する24seedブロック平均をbootstrap2,000回、固定分析乱数91217で算出した。主要比較はF−C。A/B等の副次比較とデッキ/対面探索は多重比較未調整。前半とは共通相手が異なるため、絶対得点率の低下を性能退行と解釈しない。

C/F直接はF **{direct['wins']}勝{direct['losses']}敗{direct['draws']}分**（1,440戦）、F得点率{pct(direct['score_rate'])}、95%seed区間{pct(direct['seed_block_score_rate_95pct'][0])}〜{pct(direct['seed_block_score_rate_95pct'][1])}。共通相手比較の区間と直接対戦の区間を混同しない。F/Cの対応終局hash一致は{primary['terminal_state_hash_agreement']}/5,760で、同一行動経路の証明ではない。

勝率だけの差も`S12_FINAL_SUPPLEMENT.json`へ保存。C−Aは+6.08pt [4.11, 7.93]、F−Cは+0.26pt [0.12, 0.43]。B−Aの勝率区間は0を含み、得点率区間の正値で勝率の優位性へ読み替えない。

## デッキ・対面別（得点率）

各デッキ1,152視点。デッキ性能とAI技能を分離できる実験ではなく、構築変更の評価能力の証明でもない。

{chr(10).join(decks)}

FのCに対する上積みはルカリオ・レックウザ・水で小さく、ヤドキングとドラパルトの得点率差は0。C/Fともヤドキングの絶対得点率は低い。個別対面の有意性や均一な技能を主張しない。

{chr(10).join(matchups)}

既存のマリガン・初進化・通常攻撃操作・初直接ダメージ攻撃をデッキ別に`S12_FINAL_SUPPLEMENT.json`へ保存。未成立率と成立時の平均global turnを併記。非ダメージ効果の有効性、色別不足、後続準備や因果的事故率は未測定。構築前後の戦術指標差は算出できていない。

## 安定性・速度・再現性

同じ480条件（seed3344000、16実AI配置×15対面×先後）を1/2/4workerで各1回、計1,440戦。強さの独立集計に混ぜない。

{chr(10).join(speed)}

起動/保存を含む実時間からの単純比例推定で、同じ機械・相手構成・負荷に限定する。特に100戦の起動固定費やseedごとの戦術分岐でずれる。24seedの独立実測からの4worker推定も機械結果throughputへ別保存し、単一seedの推定を保証にしない。

2/4workerとも1workerに対し勝敗・終局hashが480/480一致。Fを含む210条件も一致し、実時間停止を含む比較条件はそれぞれ34/33件で全hash一致。停止呼出は1/2/4workerで52/47/47と変化した。今回の終局再現性は確認できたが、全行動経路や任意負荷での再現性を保証しない。

独立Fの時間停止は1,504/18,056起動（8.33%）。既存200msは協調停止であり、観測構築を含む判断最大はF387.912ms、C212.103ms。OSのスケジューリング等も含む壁時計外れ値を、厳密な200ms期限の達成や新たなルール不具合と解釈しない。

Windowsの削除共有なしハンドルによる置換拒否を再現し、benchmark専用`s12_atomic.py`で最長2秒の限定再試行を実装。解除後の成功と期限切れ時の旧JSON保持をテストした。旧runner/AI/Batch identity/DB形式は不変。今回4sessionは保存失敗による停止0、再試行回数自体は未計測。前半3件の原因がこの読取ハンドルだったと断定はしない。

## 実在する版比較と実カード参考

本番D1を必要なレシピ版・カードと匿名勝敗集計だけで読み、8版の60枚/hashと固定入力の一致を確認した。ルカリオ2.1→2.2（追加5/削除5）はマキシマムベルト未実装、水1.0→1.1はギリーofficial:50406未実装で、両新版の版単位公式参照もない。既存の実行拒否を維持し、対戦比較は0戦。カード効果を追加したり他カードへ置換したりしていない。C/Fによる構築差・初動/進化/攻撃成立の前後差は**未検証**。別承認で未対応効果と版参照を整備した後に、未使用の新しい比較条件を凍結する必要がある。

本番の個別19戦＋旧集計35戦＝54戦。版と先後が揃う12戦のうち、固定入力両版に一致するのは次の4戦。各Simulationは同じ両レシピ・先後の24seedで、両プレイヤーをCまたはFにした参考値。人間の技能・全ルール条件・対戦日時を統制できず、校正や構築効果の検証には使わない。旧35戦の版や先後を推定しない。

{chr(10).join(human)}

## 推薦と正式昇格の区別

Simulation：C（s11i-2a1e18957f71dfaf）。Validation：C（同じ版）。高速性、対象内の完走、既知戦術、Cに対するFの小幅上積みと追加費用、構築感度未確認を合わせた条件付き提案であり、自動採用ではない。Fは重要な局面の任意対照として保存するが、独立した評価観を保証しない。

旧正式昇格基準を維持した。C/Fの対A勝率差区間・直接対A・大幅なデッキ退行回避等は参考照合したが、独立のBaseline非退行は未確認、前半は旧optimizerの検証splitの代替ではない。全ゲートを通過したとはしない。正式AIはA、main・タグ・製品既定AIの変更はない。

## 検証・資源・再集計

Simulator {validation['simulator']['passed']}/{validation['simulator']['passed']}（{validation['simulator']['seconds']:.3f}秒）、Dashboard18/18、型/Lint/build、375/1440px E2E4/4成功。公開勝敗マスク11,520件から集計を再計算、149凍結ソースと分析指紋を照合。旧100DBのbyte hash不変、新64DB（速度48＋独立16）の条件・整合性を確認。旧66DBは保持した旧コードで照合し、現ルールでの再開拒否も確認した。

S12累積は継承1,946.157＋今回機能予約600＋対戦session1,018.532＝**{cumulative:.3f}/7,200秒（{cumulative/60:.2f}分）**。残り{(7200-cumulative)/60:.2f}分。今回独立{resource['final_session_seconds']:.3f}秒、速度231.875秒。最大4worker/4096MiB Job/Below Normal、連続50分未満、温度未取得。Job peak{resource['sampled_job_peak_commit_mib']:.2f}MiB、worker peak RSS{resource['max_worker_peak_rss_mib']:.2f}MiB。全DB finished、operations.active=false。

完了済み--runや旧screening auditを再実行しない。追加0戦の手順は `s12_final_report.py` → `s12_final_supplement.py` → `s12_final_verify.py --local` → `s12_champion_document.py`。公開成果だけなら`s12_final_verify.py --archive`で集計/指紋を照合できる。既存ソースの混在改行は通常checkoutで変わることがあるため、157ファイルのbyte同一ソースを`reproduction/s12-final-frozen-sources.zip`へ保存し、manifestで149凍結ソース等を検査する。実行用に復元する場合は隔離したcheckoutだけへ展開し、現在の作業コピーや旧DBを変更しない。ローカルDB・隠れ状態・個別ログ・依存物・キャッシュはGitへ含めない。ラベルのみの報告ソース訂正は旧ソースと`s12-final-report-label-amendment.json`を保存し、数値計算は変更していない。

S13/S14/S15は[要件](S13_SIMULATION_REQUIREMENTS.md)と[S14教師データ/Coaching](S14_DATA_COACHING_REQUIREMENTS.md)へ反映しただけで、実装していない。

## 前半・初回監査の履歴（最新は上記）
'''
    prefix(ROOT/'docs/S12_CHAMPION.md',doc)
    limitations=f'''# S12 AIの限界：独立評価後

最新：24seed/11,520戦を完走し、対応済み固定5版ではSimulation/ValidationともCを条件付き推薦。正式AIは据え置き。詳細 [最終報告](S12_CHAMPION.md)。

- Fの得点率上積みは+0.21pt [0.10,0.33]で確認できるが、平均判断コスト約{ratio:.2f}倍。直接F/Cは713勝709敗18分、F得点率50.14%。統計的な小差と費用に見合う検証価値を分ける。
- C/Fの評価式系統は共通。別AIだから独立の評価観になるとは限らない。合成既知勝利は両方6/6で、網羅的な最善手証明ではない。
- ヤドキングの低い得点率を含め、構築の強さとAI技能を分離できていない。デッキ/対面の副次解析は多重比較未調整。
- 本番の実在新版ルカリオ2.2（Max Belt）、水1.1（ギリー50406）は未対応効果と版参照不足で比較できない。両用途の推薦は任意構築の評価妥当性を認証しない。S12全体の無条件完了や正式昇格にはしない。
- 実カードは54戦中、両固定版/先後が揃う4戦だけ参考表示。人間の技能・ルール・日時は統制できず、AIとの一致や因果的構築差は判断不能。
- 同じ480条件の1/2/4workerは終局hash/勝敗一致。ただしFの実時間停止呼出は52/47/47で変化し、全経路・任意負荷での決定性は保証できない。200msは協調停止で、F判断最大387.912msを観測。
- 速度は同じ機械/相手構成/負荷に限る。単一seedのworker試験、24seedの独立実測を別表示し、10,000戦推定を保証値にしない。温度未取得。
- progress置換への修正はbenchmark専用。実Windows共有拒否→解除と旧JSON保持は確認したが、元3件の原因を断定せず、永久拒否は期限付きで停止する。製品全体へ導入したものではない。
- 初動/進化/通常攻撃操作/直接ダメージ攻撃は定義した範囲のみ。効果攻撃の有効性、色別不足、後続準備、事故や敗因の因果分類は未確認。
- 旧正式昇格基準のBaseline非退行は独立未確認。別相手や得点率を代入して通過扱いせず、正式変更は別レビュー。

## 前半・過去の限界記録（最新は上記）
'''
    prefix(ROOT/'docs/S12_AI_LIMITATIONS.md',limitations)
    print('DOCUMENTED C/C recommendation, construction comparison blocked, review required')


if __name__=='__main__':
    main()

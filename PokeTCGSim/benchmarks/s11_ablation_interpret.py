"""Post-hoc interpretation only. Does not choose or execute study candidates."""
from hashlib import sha256
from pathlib import Path
import re
from statistics import mean, stdev
from math import sqrt

from poketcgsim.agents.optimize import write_json
from s11_ablation import BASE, OPPONENTS, LOCAL, ROOT, BENCH
from s11_ablation_analysis import read, load_records, comparison, ci


def main():
    path = BENCH/'S11_ABLATION_RESULTS.json'
    result = read(path)
    ev = result['evaluations']
    for v in ev.values():
        for key in ('wins','losses','draws','incomplete','errors'):
            v['summary'].setdefault(key,0)
        for t in [v['tactical'], *v['tactical_by_deck'].values()]:
            for event in ('main_ready_turn','main_evolution_turn','main_attack_turn','copy_attack_turn','disruption_attack_turn'):
                t['first_events'].setdefault(event, {'observed':0,'mean_turn':None})
    chosen = result['selections']['confirm']['selected']
    reg = read(BENCH/'s11-i1-regression.json')
    proof = read(BENCH/'s11-i1-verification.json')
    supplement = {'post_hoc_interpretation': True, 'selection_unchanged': True,
        'source_sha256': sha256(Path(__file__).read_bytes()).hexdigest(), 'group_interactions': {},
        'individual_remove_vs_full': {}, 'confirm_vs_h': {}, 'cluster_t_intervals': {}}
    def pt(v): return f'{100*(0 if abs(v)<1e-12 else v):+.2f}'
    def interval(c): return '['+', '.join(pt(x) for x in c)+']' if c else '未計測'
    def records(split, label): return load_records(LOCAL/split, label, (BASE,) if split=='screen' else OPPONENTS)
    for label in chosen:
        c = comparison(records('confirm',label), records('confirm','full'))['all']
        supplement['confirm_vs_h'][label] = c
    # Additional small-sample t intervals are descriptive; no new selection test.
    critical = {2:12.7062,4:3.18245,8:2.36462}
    for k,v in ev.items():
        vals = list(v['comparison']['all']['seed_deltas'].values())
        n = len(vals); half=critical[n]*stdev(vals)/sqrt(n)
        supplement['cluster_t_intervals'][k] = [max(-1,mean(vals)-half),min(1,mean(vals)+half)]
    rates = {}
    for label in ('zero','groups-A','groups-B','groups-C','groups-AB','groups-AC','groups-BC','full'):
        d = {}
        for r in records('screen',label):
            d.setdefault(r['seed'],[]).append(int(r['completed'] and r['winner']==r['side']))
        rates[label] = {k:mean(v) for k,v in d.items()}
    masks = {'A*B': {'groups-AB':1,'groups-A':-1,'groups-B':-1,'zero':1},
             'A*C': {'groups-AC':1,'groups-A':-1,'groups-C':-1,'zero':1},
             'B*C': {'groups-BC':1,'groups-B':-1,'groups-C':-1,'zero':1},
             'A*B*C': {'full':1,'groups-AB':-1,'groups-AC':-1,'groups-BC':-1,'groups-A':1,'groups-B':1,'groups-C':1,'zero':-1}}
    for name,mask in masks.items():
        values = [sum(sign*rates[label][s] for label,sign in mask.items()) for s in sorted(rates['zero'])]
        supplement['group_interactions'][name] = {'delta':mean(values),'seed_bootstrap_95':ci(values)}
    full_records=records('screen','full')
    for code in result['settings']['zero']['settings']['multipliers']:
        supplement['individual_remove_vs_full'][code] = comparison(records('screen','without-'+code),full_records)['all']
    structural = [
        {'item':'energy/route duplicate', 'evidence':'Rayquaza612018 Step10: base15, post_energy -70, route_preservation -140 and -70; common preparation loss appears in three terms',
         'proposal':'separate paid-energy loss, immediate attack availability and positioning value; cap/avoid duplicated future-loss penalties after approval'},
        {'item':'group conceptual coupling', 'evidence':'route_preservation protected branch calls public_danger (bomb+acceleration) even if B multipliers are zero',
         'proposal':'distinguish independent numeric-factor ablation from removal of threat knowledge; separate threat inputs in a future approved formula revision'},
        {'item':'public_bomb label conflation', 'evidence':'MOVES protected bonus +45 is emitted under public_bomb even for ordinary attack or acceleration danger',
         'proposal':'future generic protection feature and separate bomb-specific increment; current H unchanged'},
        {'item':'readiness overlap', 'evidence':'energy transfer/attachment may receive post_energy, real_followup, copy_route and retained energy/readiness/followup simultaneously',
         'proposal':'retain separate milestone explanations and inspect marginal contribution rather than inferring duplicate usefulness from correlation'},
        {'item':'one-attachment route approximation', 'evidence':'active_route considers current active and one known attachment, not a full switch/attachment plan',
         'proposal':'future short legal path validation; do not silently correct H during I1'}]
    supplement['structural_findings'] = structural
    result.update(regression=reg, verification=proof, interpretation=supplement)
    result['measurement_caveats'] = {
        'strict_ability_vs_normal_attack_win_cause': None,
        'strict_counter_damage_prize_cause': None,
        'reason': 'Terminal reason can name a shared resolver. Last own offensive action is context, not a complete causal attribution across both players and mandatory choices.',
        'counter_or_bomb_prizes': 'proxy association with last own offensive action; not verified causal count',
        'first_events_absent': 'observed=0 and mean_turn=null; no invented turn',
        'action_disagreement_denominator': 'all candidate decisions, including forced choices'}
    write_json(path,result)
    # Initial pool eligibility uses comparison/screening, never confirmation wins.
    pool = read(BENCH/'s11-i2-initial-population.json')
    pool['profiles']['global-50'] = result['settings']['global-50']
    pool['selection_note'] = 'zero/full controls, all comparison-stage selected profiles, tested common-50 sensitivity; no confirmation-based genotype changes'
    pool['raw_parent_reference'] = BASE
    pool['h_reference'] = result['plan']['h_versions'][1]
    pool['preferred_initial_labels'] = ['zero','full','focus-real_followup-25','global-50','only-copy_route']
    pool['behaviorally_redundant_on_compare'] = [label for label in ('groups-C','only-deck_horizon','only-disruption_exit')
        if ev['compare/'+label]['outcome_digest'] == ev['compare/zero']['outcome_digest']]
    write_json(BENCH/'s11-i2-initial-population.json',pool)
    report_path=ROOT/'docs/S11_ABLATION.md'
    doc=report_path.read_text(encoding='utf-8').split('## 補足分析')[0]
    doc=doc.replace('同型は各デッキ4戦/seed、非同型は各2戦の寄与で、S11-Fと同じ集計。',
        '同型は一つのデッキに4戦/seed、非同型は各デッキに2戦ずつ（対面全体4戦）の寄与で、S11-Fと同じ集計。')
    doc=doc.replace('能力処理による終局はterminal reasonで示し、通常攻撃なしを失策とはしない。',
        '終局reasonと最終の自分の攻撃種別は文脈として保持する。能力勝利/通常攻撃勝利の厳密な因果分類は未計測であり、reason名だけで推定しない。通常攻撃なしを失策とはしない。')
    doc=re.sub(r'<!-- i1-summary -->.*?<!-- /i1-summary -->\n','',doc,flags=re.S)
    summary=['<!-- i1-summary -->','## エグゼクティブサマリー','',
        '18,960戦・54構成評価を完了。引分217、未完了0、異常0。Hの式・既存ID・S9重みは不変。0%と100%は両基準で各254観測に一致し、全0%対戦でもH安全処理による基準行動との差は0件。ただし人工的な反例では安全処理の差があり、0%は厳密には「H安全処理付き基準」と定義する。','']
    for label in chosen:
        c=ev['confirm/'+label]['comparison']['all']; h=supplement['confirm_vs_h'][label]
        summary.append(f"- {label}: 独立確認で基準比{pt(c['delta'])}pt、95% seed区間{interval(c['delta_95_seed_bootstrap'])}。H100%比は{pt(h['delta'])}pt、区間{interval(h['delta_95_seed_bootstrap'])}。")
    summary += ['','全H100%の独立確認は基準比+2.29ptで区間は0を含む。全項目を弱めれば一律に改善するという結果ではない。real_followup25%は有望なI2初期個体だが、H100%への上積みの確証・最適倍率・全デッキ改善・正式昇格は未確認。I2/I3は未着手。','<!-- /i1-summary -->','','']
    pos=doc.index('## 実験条件')
    doc=doc[:pos]+'\n'.join(summary)+doc[pos:]
    lines=['## 補足分析','', '### グループの相互作用と防御過多仮説','',
        '以下は同じ2seedの差の差。A×BはμAB−μA−μB+μ0。比較構成の単純な勝率差とは別で、少数seedの記述的な交互作用である。', '',
        '| 交互作用 | 差pt | 95% seed区間pt |','|---|---:|---|']
    for k,v in supplement['group_interactions'].items(): lines.append(f"| {k} | {pt(v['delta'])} | {interval(v['seed_bootstrap_95'])} |")
    lines += ['', 'A+Bの攻撃可能番57.1%・通常攻撃なし7.5%に対し、Aのみ57.6%/6.7%、基準54.5%/10.0%。A+Bが基準より一律に防御過多という証拠はない。一方、Aのみより攻撃なしが増える差はあり、攻撃速度だけで良否を断定しない。', '',
        '### 個別追加・除外の読み方','',
        '単独追加は基準との差、除外は**H100%との差**。除外が正なら、その2seedでは項目を外した方が良かったという意味。効果は他項目に依存し、永久削除の根拠にしない。','',
        '| 項目 | 単独追加−基準pt | 除外−H100%pt | 除外95%区間pt |','|---|---:|---:|---|']
    for code,c in supplement['individual_remove_vs_full'].items():
        single=ev['screen/only-'+code]['comparison']['all']['delta']
        lines.append(f"| {code} | {pt(single)} | {pt(c['delta'])} | {interval(c['delta_95_seed_bootstrap'])} |")
    lines += ['', '感度を追加したのは事前ルールで選んだpost_energyとreal_followup。両項目の0%（without）、25/50/75/100/150%（full-context）の6点を測った。route_preservationとcopy_routeは単独/除外と共通倍率の評価であり、個別の中間倍率は未測定。','',
        '### 評価点の重複と構造上の留保','',
        '倍率0%はそのコードの数値寄与を0にする。H内部で他項目の概念を参照する条件分岐まで消す実験ではない。したがってグループは数値項目の分解であり、独立した戦術知識の分解ではない。']
    for finding in structural: lines += ['','- '+finding['item']+': '+finding['evidence']+'。修正案: '+finding['proposal']+'。']
    t=ev['confirm/full']['tactical']
    lines += ['','同じ価値の二重計上と、別の成立条件への適切な加点は区別する。全候補の同時出現数と具体例は以下。これらの式はI1で変更していない。','',
        '| 組合せ | 全候補の同時出現数 |','|---|---:|']
    for pair in ('post_energy*route_preservation','post_energy*real_followup','route_preservation*public_bomb','real_followup*copy_route','public_bomb*bomb_sequence'):
        lines.append(f"| {pair} | {t['candidate_overlap'].get(pair,0)} |")
    lines += ['', 'public_bombとbomb_sequenceは現在の式で適用行動の種類が分かれ、同一候補での同時出現は0。それでも連続した判断・盤面を通じた相互作用はあり、無相互作用の証明ではない。', '',
        '具体例（独立確認後の説明用抽出で、再選定には使わない）：','']
    for name,example in t['examples'].items():
        if name.startswith('candidate:') or name=='deck_horizon*base_draw': lines.append(f"- {name}: seed{example['seed']} Step{example['step']} {example['kind']}、既存{example['base_score']}点、新項目{example['new']}。")
    lines += ['', '### 問題局面と対照ケース','',
        '全100%は正式/作業親ベースとも各254観測で既存Hと全候補・採用手が一致。全0%も両基準の同じ観測で採用手一致。全0%実対戦の安全処理差も0件だが、人工的反例ではH安全処理の有無で差が出るため一般同値は主張しない。倍率の符号反転は禁止し、各Factorを既存S9と同じ四捨五入規約で個別に整数化する。','',
        '| Rayquaza Step10倍率 | にげる点 | 選択 |','|---:|---:|---|']
    for r in reg['rayquaza_step10']: lines.append(f"| {r['percent']}% | {r['retreat_score']} | {r['selected']} |")
    lines += ['', '25%ですでに番終了へ変わる局所例だが、その倍率が全体で最適とはならない。','',
        '| 対照 | 0/25/50/75/100/150%の選択 |','|---|---|']
    for c in reg['contrasts']: lines.append(f"| {c['label']} | {' / '.join(r['selected'] for r in c['rows'])} |")
    lines += ['', '全fixtureで60枚のカード保存・状態整合性と合法手を検証。保護対照は未知手貼りを加えない公開打点で、生存差を確認した。ドロー抑制の初回fixtureは実際には攻撃不能だったため、主力に正しい色を付けてベンチにドロー役を置く対照へ訂正し、初回JSONも保存した。ボム勝利対照も競合する即時攻撃を除いてボムだけの即時勝利を確認した。これは検証fixtureの修正であり、H式・本実験・独立選抜は不変。', '',
        '### 活性の小さい項目と追加検証','',
        '独立確認H100%の全候補の非0点は、public_acceleration312件、deck_horizon16件、disruption_exit1,090件。正負分布はJSONに保持する。Cグループや個別項目で勝率/状態が変わらない条件があり、今回の短い固定対戦では識別力が低い。山札終盤・妨害移行・公開加速の専用fixtureで意味を残し、項目を永久削除しない。', '',
        '### 統計・計測の注意','',
        'JSONに追加のseedクラスタt区間も併記した（n=2/4/8、df=1/3/7）。主解析のbootstrapや事前選抜を置き換えず、多重比較未調整・選抜の上振れ・小標本を明示する。探索段階の正の区間だけで有効性を確定しない。',
        '全0%でも特徴量計算自体は行うため、その判断時間は素のS9基準AIの速度ではない。行動一致率の分母には強制選択も含む。準備喪失や後続はHの近似を使う代理指標で、勝敗とは独立の最適性ラベルではない。未観測の時期はobserved=0/mean_turn=nullで示す。',
        '能力勝利と通常攻撃勝利の厳密な最終原因、ダメカン/ボムによるサイドの厳密な因果帰属は未計測。共有きぜつ処理のreason名や直近の自分の行動だけでは、相手の自己きぜつ・選択待ちを区別し切れない。counter_or_bomb_prizesは直近行動との関連を数える暫定代理値であり、確定した取得原因として比較しない。I2前に両者の公開イベント由来の原因IDを引き継ぐ計測を追加する案とし、I1の勝敗・条件は変更しない。',
        '連続計算は約11.7分で50分に達せず、冷却休止は0回。CPU85%以上は一時的で6サンプル継続の停止条件には達しなかった。温度は取得しておらず、熱的安全性の達成は確認できない。',
        '報告・回帰試験の処理時間は対戦Jobの累積700.67秒とは別。90分を使い切る追加実験は行わない。', '',
        '### 検証・保存・再実行', '',
        'Simulator全体158/158と、後から追加した停止再開/並列一致・seedクラスタ集計の2試験を含むI1専用7/7が成功（ユニーク160件）。Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。H/S9/Baseline/ルール/効果/Sharedに差分なし。',
        'オフライン検証は172DBのquick_check、全条件セル・版・seed、前段階だけに基づく選抜順、正式ベース移植の同倍率、H ID、90分枠を照合した。結果digestは s11-i1-verification.json に保存。新規対戦は0。',
        'ローカル正本は PokeTCGSim/data/training_runs/s11-i1-ablation/。study-state.json=finished、operations.json.active=false。生DB・詳細ログ・ローカルAI設定・非公開リプレイはGit除外。完了後の--run再開・追加学習は行わない。',
        '既存Python環境で PYTHONPATH=PokeTCGSim/src;.python-deps を設定し、以下で新規対戦なしに確認/再集計できる。', '',
        '```powershell',
        'python PokeTCGSim/benchmarks/s11_ablation_verify.py',
        'python PokeTCGSim/benchmarks/s11_ablation.py --report',
        'python PokeTCGSim/benchmarks/s11_ablation_interpret.py',
        '```', '',
        '回帰スクリプト s11_ablation_regression.py は旧5敗戦の再現と対照fixtureを実行するため、単なる閲覧には保存済みJSONを使う。途中停止の未完了実験を再開する場合だけ --prepare --run でソース/設定を照合し、元の累積予算と未処理IDを維持する。',
        '新cloneでは生DBやAI設定実体は復元されない。設定の復元は結果JSON/初期集団のbase_parametersを既存S9 register_parametersで元IDへ戻し、ablation.register(settings)の返却ID一致を確認する。旧基準/H/ablationソースが異なれば拒否する。既使用seedで新しい独立評価を作らない。']
    report_path.write_text(doc+'\n'+'\n'.join(lines)+'\n',encoding='utf-8')
    plan_lines=['# S11-I2 評価関数再最適化への提案（未実施）','',
        'S11-I1の分析に基づく次工程の提案。I2の開始・GA実行・採用・予算増枠は未承認であり、この文書の作成では実行しない。I3の探索再評価、S12正式選定、S13構築も未着手。','',
        '## 初期集団','',
        '`benchmarks/s11-i2-initial-population.json` に実測済みの0%（S11-F作業親相当・H固定安全処理付き）、H100%、候補比較へ進めたアブレーション、共通50%、real_followup25%を保存した。候補の適格性はscreen/compareに基づき、独立確認結果で遺伝子を変更していない。',
        '主な初期個体はreal_followup25%（他8項目100%）、共通50%、0%、全100%、copy_route単独。前者は基準比の改善がI1独立確認と正式ベースの別seedでも見られたが、H100%との差は未確定。全100%・0%も対照として残し、単一の勝者へ収束させない。Cのみ/deck_horizon単独/disruption_exit単独は比較用4seedで基準と全状態ハッシュが同じで、保存するが行動の多様性を増したとは数えない。集団6にする場合の6体目はI2開始後に許可された新規生成と適格性確認で補う案で、I1では生成しない。','',
        '## 項目別の推奨','',
        '初期主個体は実測済みreal_followup25%構成。下表は初期主個体と探索範囲の提案であり、新しい未検証の合成個体を正式採用するものではない。低活性項目も永久削除せず、限定探索/固定対照を選べるようにする。','',
        '| 項目 | I2対象 | 初期主個体% | 範囲% | 共通/デッキと追加検証 |','|---|---|---:|---|---|',
        '| post_energy | 優先 | 100 | 0–150 | 共通。routeと同じ準備喪失の重複、供給元/先、色と支払後の対照を維持 |',
        '| route_preservation | 優先 | 100 | 0–100 | 共通。25%でも局所退避を抑制するが個別中間倍率は未測。保護/交代を失わないこと |',
        '| real_followup | 優先 | 25 | 0–100 | 共通。post/copyと重複し得る。0/25/50/100を初期に分散 |',
        '| copy_route | 優先 | 100 | 0–150 | H内でヤドキングに限定済み。compareの単独追加が+1.53pt、全体CIは0を含む。追加のデッキ別geneを重ねない |',
        '| public_bomb | 条件付き | 100 | 0–100 | 共通。ただし通常打点の保護ボーナスも含むため命名/分岐の問題を認識 |',
        '| public_acceleration | 低活性・限定探索 | 100 | 0–100 | 共通。公開加速源の専用対照を追加、0固定対照と比較。手札所持を断定しない |',
        '| bomb_sequence | 条件付き | 100 | 0–150 | 共通。ボム系と終局勝利の役割を分離し、安全処理は固定 |',
        '| deck_horizon | 低活性・限定探索 | 100 | 0–100 | 共通。必要ドロー/枯渇の対照は維持。長期戦を別検証し永久削除しない |',
        '| disruption_exit | 低活性・限定探索 | 100 | 0–100 | H内でドラパルトに限定済み。主力移行/妨害維持を確認、0固定対照を残す |','',
        '最初は共通9geneのみとし、既存S9重みは固定する。copy/disruptionは既にデッキ限定であり、さらに全デッキ×9geneへ拡大しない。デッキ別のpost/route/real補正は独立した根拠・予算・検証seedを設けて次の比較とする。','',
        'I2前の計測補強案として、両者の公開イベントをまたぐサイド取得/終局の原因IDを保持する。I1の終局reasonや直近自行動だけから能力勝利を断定しない。','',
        '## 相互作用・式の修正案','']
    for f in structural: plan_lines.append('- '+f['item']+': '+f['proposal']+'。I1では修正していない。')
    plan_lines += ['','同じ価値の重複を倍率で補償するのか、意味を分離した別版の式へ改めるのかをユーザーの次指示で決める。無断で式を変更したGAを走らせない。','',
        '## 採用基準と実験規模案','',
        '既存S11-Eの集団/交叉/エリート/多様性と停止再開を利用する案。ただし新9gene契約の接続・試験はI2で別途必要。完走、正の差、seedブロック区間下限正、デッキ/相手別10pt超退行なしの既存ゲートを緩和しない。正式AI昇格はS12の別評価とする。',
        '小さい案は集団6・子6・最大3世代、学習4seed/世代、検証8seed/世代、独立確認24seed。固定3相手・15対面・先後/配置均等なら学習25,920＋検証8,640＋3者独立12,960＝47,520戦。I1の速度を強さや将来速度の保証にせず、再pilotで予算を決める。予算不足時は候補/世代を事前に減らし、対面/先後を欠かさない。',
        'I2学習914000系・検証924000系、S12正式最終1014000系は予約だけで未使用。I2自身の独立24seed（例934000系）は開始前に既使用範囲と照合して別途予約する。I1の814000/824000/834000/844000系と単体815000、F/G/Hの使用済み範囲を流用しない。',
        'I2で評価器/設定を凍結してからI3の探索比較へ進む。探索予算を揃え、I1主実験へ探索AIを後付けしない。']
    (ROOT/'docs/S11_I2_OPTIMIZATION_PLAN.md').write_text('\n'.join(plan_lines)+'\n',encoding='utf-8')
    print('INTERPRETED; no games and no changed study selection',flush=True)


if __name__ == '__main__': main()

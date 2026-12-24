"""Human report from frozen study output; never runs games or selects AI."""
from hashlib import sha256
import json
from pathlib import Path

from poketcgsim.agents.optimize import write_json
from s11_planner_study import ROOT,BENCH,read


def case_document(result):
    from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS
    from poketcgsim.ui.session import ACTION_NAMES
    from poketcgsim.agents.planner.goals import NAMES
    metadata={f"official:{c['official_id']}":c['name'] for c in read(DEFAULT_SCHEMAS.parent/'rules/official-card-metadata.json')['cards']}
    names={'G-rayquaza-step10':'既存レックウザStep10：準備を壊さず番終了',
        'public-protection':'主力保護：退避が必要な対照', 'attach-attack':'手貼りから攻撃',
        'evolve-attach-win':'進化・手貼りを経由する勝利','acceleration-win':'手貼り・こんじきのほのおから勝利',
        'ability-win':'通常攻撃を使わない能力勝利','unknown-draw':'未知カードの確認後に再計画',
        'goal-maintenance':'複数判断にわたる攻撃目標の維持','followup-before-weak-attack':'弱い攻撃より主力の準備を選ぶ仮説例',
        'node-fallback':'意図的な予算不足で補助評価へ復帰','sampler-fallback':'意図的なサンプラー欠如で補助評価へ復帰'}
    reason_names={'initial_goal':'初期の目標選択','observed_goal_achieved':'前の目標の達成を観測',
        'new_information_after_conditional_action':'条件付き行動の結果が分かったため再計画',
        'target_or_route_unavailable':'対象や経路が利用できず再計画',
        'goal_valid_replan_from_new_observation':'同じ目標を維持して合法経路を再確認'}
    def reason(text):
        for code,name in reason_names.items(): text=text.replace(code,name)
        return text.replace('; selected alternative feasible goal','。別の実行可能な目標を選択')
    def field(p): return 'なし' if p is None else f"{p['pokemon']}（被ダメージ{p['damage']}、エネルギー：{'・'.join(p['energy']) or 'なし'}）"
    def requirements(pre):
        values=[]
        if pre.get('evolution_required'): values.append('進化が必要／現在の進化合法手：'+('あり' if pre.get('evolution_timing_legal') else 'なし'))
        if pre.get('missing_energy'): values.append('不足エネルギー'+str(pre['missing_energy'])+'枚 '+str(pre.get('missing_colors',{})))
        if pre and not pre.get('active'): values.append('バトル場への移動')
        if pre.get('attack_lock'): values.append('ワザ使用制限の解除')
        if pre.get('needs_benching'): values.append('手札から場へ出す')
        if pre: values.append('手貼り'+('使用済み' if pre.get('attachment_used') else '未使用'))
        return '／'.join(values) or '予定列の合法性と目標の達成述語を検証'
    proof=result.get('case_verification',{}); routes={x['label']:x for x in proof.get('cases',[])}
    lines=['# S11-J1：レビュー用の計画例','',
        'Bと同じ補助評価器を使う凍結済みCの11例。本人の観測・手札と公開盤面のみを記載し、相手手札や非公開サイドを表示しない。実対戦では予定列の先頭1手だけ実行し、再観測する。別途、合成10例は保存列の全手を共有エンジンで検証した。最適戦術・勝率改善の証明とは扱わない。','']
    for index,case in enumerate(result['cases']['cases'],1):
        lines+=['## '+str(index)+'. '+names[case['label']],'']
        if case['label']=='G-rayquaza-step10': lines+=['旧敗戦の経路上での判断比較。元経路はハッシュ一致で再現したが、変更後の対戦全体の勝敗はこの例だけでは判定しない。','']
        for n,row in enumerate(case['steps'],1):
            o=row['observed']; r=row['decision']; g=r.get('goal') or {}; pre=r.get('missing',{})
            if not pre:
                targets={a['target'] for a in r['plan'] if a['kind'] in ('attach','evolve','rare_candy','retreat')}
                pre=next((x['prerequisites'] for x in r['goals'] if x['kind']=='ATTACK_NOW' and x['target'] in targets),{})
            lines+=['### 判断 '+str(n),'',f"本人：P{o['actor']+1}／番{o['turn']}／phase {o['phase']}",
                '本人バトル場：'+field(o['own_active']),'本人ベンチ：'+'／'.join(field(p) for p in o['own_bench']),
                '本人手札：'+('・'.join(o['own_hand']) or 'なし'),
                '相手の公開バトル場：'+field(o['opponent_active']),
                '相手の公開ベンチ：'+('／'.join(field(p) for p in o['opponent_bench']) or 'なし'),
                '相手手札は枚数'+str(o['opponent_hand_count'])+'枚のみ。内容・サイド位置は未確認。','',
                '**目標：** '+g.get('name','補助評価器へフォールバック'),
                '**必要条件：** '+requirements(pre),
                '**予定列：** '+(' → '.join('P'+str(a['actor']+1)+' '+ACTION_NAMES.get(a['kind'],a['kind']) for a in r['plan']) or '計画なし'),
                '**計画の区別：** '+('未知情報で止めて再計画。強制サイド枚数だけで決まる勝敗はカード内容を使わず検証。' if r['conditional'] else '既知情報上の合法経路。'),
                '**実行した先頭手：** '+ACTION_NAMES.get(row['selected'],row['selected'])+'／実行後phase '+str(row['actual_after_phase']),
                '**維持・変更理由：** '+reason(r['change_reason']),
                '**失敗・fallback：** '+str(r['failure'] or 'なし')+'／'+('あり' if r['fallback'] else 'なし'),
                f"探索{r['nodes']}遷移、判断{1000*r['seconds']:.2f}ms。",'']
        if case['label'] in routes:
            p=routes[case['label']]
            lines+=['全列の追加検証：'+('fallbackのため予定列なし。先頭手の合法性は元ケースで確認。' if p['fallback_no_plan'] else
                f"{p['legal_actions']}手すべて合法。実fixture上の終点phase {p['actual_phase']}、勝者 {('P'+str(p['actual_winner']+1)) if p['actual_winner'] is not None else '未終局/引分'}。"),'']
    probe=proof.get('replanning_probe')
    if probe:
        lines+=['## 12. 条件付き攻撃仮説の不成立と目標変更（再計画器の対照試験）','',
            'この例だけは、以前のATTACK_NOW目標を意図的に与えた機能試験。Cが自律的に選んだ旧目標や、実対戦の成功例として数えない。未知カードの確認を経る未成立の攻撃仮説を継続しないことを調べる。',
            '本人はドロンチ、手札なし。合法な「'+ACTION_NAMES.get(probe['legal_effect'],probe['legal_effect'])+'」を実行。',
            '新たに本人が確認した候補：'+'・'.join(metadata.get(c,c) for c in probe['newly_observed_definitions']),
            '新しい観測phase：'+probe['phase_after']+'。新目標：'+NAMES.get(probe['new_goal'],str(probe['new_goal'])),
            '変更理由：'+reason(probe['reason']),
            '実際のカード効果と観測更新を使うが、目標の注入を含む対照であり、自然な対戦中の発生頻度は本比較の集計と分離する。','']
    (ROOT/'docs/S11_TACTICAL_PLANNER_CASES.md').write_text('\n'.join(lines).rstrip()+'\n',encoding='utf-8')


def main():
    result=read(BENCH/'S11_TACTICAL_PLANNER_RESULTS.json')
    phase=result['phases']['comparison']; direct=phase['C_vs_B_direct']; common=phase['C_vs_B_common_A']['all']
    c=phase['roles']['C']; b=phase['roles']['B']; planning=c['planning']; resources=result['resources']
    deck_names={'water':'イルカマン','slowking':'ヤドキング','lucario':'メガルカリオZ','rayquaza':'メガレックウザ','dragapult':'ドラパルト'}
    def interval(values): return '['+', '.join(f'{100*v:+.2f}' for v in values)+']'
    def pct(value): return '未計測' if value is None else f'{100*value:.2f}%'
    def number(value): return '未計測' if value is None else f'{value:.2f}'
    path=ROOT/'docs/S11_TACTICAL_PLANNER.md'
    existing=path.read_text(encoding='utf-8')
    section_start=existing.index('## アーキテクチャ')
    ending='## 実施済み機能確認' if '## 実施済み機能確認' in existing[section_start:] else '## 機能・保存・GUI確認'
    architecture=existing[section_start:existing.index(ending,section_start)].rstrip()
    architecture=architecture.replace('時間以外の計画記録の改変を拒否する。',
        '記録された探索量を前提に、選択・計画の再計算整合性を検証する。記録そのものの真正性を保証するものではない。')
    if direct['net_win_margin_95'][0]>0 and common['delta_95_seed_bootstrap'][0]>0:
        conclusion='今回の固定条件ではB/C直接対戦と同じA相手の比較に正の差を観測した。少数seed・固定対面に限る結果で、正式昇格や他条件への一般化は行わない。'
    elif direct['net_win_margin_95'][1]<0 or common['delta_95_seed_bootstrap'][1]<0:
        conclusion='今回の比較ではCの優位を確認できず、Bより不利な差も観測した。目標・合法経路・再計画の基盤実装と対戦上の強さは区別し、結果を見た設定変更や追加seedは行わない。'
    else:
        conclusion='今回の少数seed比較では、計画機能による明確な勝率改善を確認できない。基盤の機能確認を勝率向上の証明とは扱わず、結果を見た設定変更や追加seedは行わない。'
    lines=['# S11-J1：目標指向型戦術プランナー','',
        f"J1の実装・検証を完了しレビュー待ち。新規比較{result['total_games']:,}戦、独立{result['scope']['count']}seed、引分{result['outcomes']['draws']}、未完了{result['outcomes']['incomplete']}、異常{result['outcomes']['errors']}。",'',conclusion,'',
        '正式AI・Baseline・F/H/I保存候補・既存評価式/重み・既存探索本体・ルール・固定レシピは維持。GA追加最適化を停止し、I3は保留。J2以降・正式昇格・タグ・mainマージは実施しない。','',
        '## 比較条件','',
        'A：正式AI `'+result['plan']['versions']['A']+'`。B：ユーザー指定のI2開始親 `'+result['plan']['versions']['B']+'`（real_followup25%、他100%、8ba基準）。C：同じBを補助評価器とする独立研究候補 `'+result['plan']['versions']['C']+'`。設定とソースをpilot前に凍結し、B/Cの補助評価器設定一致を確認した。','',
        'AB/AC/BCの3組×同型込み15対面×先後2×AI配置2＝180戦/seed。各AI組の同型は4戦、非同型は2戦/seedの寄与で旧集計と同じ。ABは1seed60戦、AC/BCも各60戦。AIごとの全体勝率は異なる相手2種との混合集計なので、単純な順位付けに使わない。',
        f"pilotは1144000〜1144001の2seed・360戦（2worker）。独立は1244000〜{1244000+result['scope']['count']-1}の{result['scope']['count']}seed（最大4worker）。pilot速度だけで比較範囲を事前確定し、勝率で変更していない。過去の独立最終seedとS12予約1014000系は使用しない。",'',
        '区間は対戦を独立サンプルとせずseedブロックbootstrap2,000回。記述的・多数比較未調整で、モデル誤差や相手構成の変更を含まない。勝率の分母に引分を含む。直接対戦の純勝敗差は(C勝−B勝)/対戦数で、引分は差0。共通A相手は同じseed/デッキ/先後/配置をペア比較する。','',
        '## 独立比較','',
        '| 組 | AI | 勝 | 敗 | 引分 | 戦数 | 勝率 |','|---|---|---:|---:|---:|---:|---:|']
    for duel,roles in phase['duels'].items():
        for role,s in roles.items():
            lines.append(f"| {duel} | {role} | {s.get('wins',0)} | {s.get('losses',0)} | {s.get('draws',0)} | {s['games']} | {pct(s['win_rate'])} |")
    lines+=['',f"B/C直接対戦：C勝率{pct(direct['summary']['win_rate'])}、純勝敗差{100*direct['net_win_margin']:+.2f}pt、95% seed区間{interval(direct['net_win_margin_95'])}pt。",'',
        f"同じA相手のC−B勝率差：{100*common['delta']:+.2f}pt、95% seed区間{interval(common['delta_95_seed_bootstrap'])}pt。",'',
        '## デッキ別・先後・対面','',
        '| デッキ | C混合勝率 | 同じA相手のC−B差pt（95%） | C主力攻撃成立率 | C準備損失行動 | C後続準備ターン割合 |',
        '|---|---:|---|---:|---:|---:|']
    for deck,v in c['by_deck'].items():
        comparison=phase['C_vs_B_common_A']['deck:'+deck]
        lines.append(f"| {deck_names[deck]} | {pct(v['summary']['win_rate'])} | {100*comparison['delta']:+.2f} {interval(comparison['delta_95_seed_bootstrap'])} | {pct(v['planning']['main_attack_established_rate'])} | {v['tactical']['counts'].get('preparation_loss_actions',0)} | {pct(v['tactical']['followup_ready_turn_fraction'])} |")
    lines+=['','全15対面・先後・同じA相手のデッキ別/対面別区間、A/B/Cの戦術指標は機械結果に保存。主力・準備・脅威は既存Hの近似も用いる。攻撃開始の旧first_attackはattack操作（コピー開始を含む）の指標で、必ずしも実ダメージの最初のターンではない。','',
        '## 計画と実行後の達成','',
        f"探索対象判断に対する計画生成率{pct(planning['generated_plan_rate'])}、全判断のfallback率{pct(planning['fallback_rate_all_decisions'])}、目標変更率{pct(planning['goal_change_rate'])}、計画変更率{pct(planning['plan_change_rate'])}。成功までの平均本人行動数{number(planning['mean_successful_actions'])}。",'',
        'モデル内の達成予測は実績に数えない。本人の実行後観測の述語で判定し、途中の強制選択等で補助評価を使った成功をfallback関与として分ける。目標変更率は明示目標を切り替えた判断率で、fallbackや番終了による失効は別のexpired/abandoned件数にも記録する。','',
        '| 目標 | 選択判断数 | 開始エピソード | plannerのみ成功 | fallback関与成功 | plannerのみ達成率 |','|---|---:|---:|---:|---:|---:|']
    for goal,count in planning['selected_goals'].items():
        attempted=planning['started_episodes'].get(goal,0)
        lines.append(f"| {goal} | {count} | {attempted} | {planning['planner_only_success'].get(goal,0)} | {planning['fallback_assisted_success'].get(goal,0)} | {pct(planning['by_goal_actual_rate'].get(goal,{}).get('planner_only_rate'))} |")
    lines+=['', '低価値目標を含む分布：'+json.dumps(planning['low_value_goals'],ensure_ascii=False)+'。獲得/番終了だけを繰り返して達成率を高める評価はしない。目標ごとの件数と実際の対戦成績を併記する。',
        '', 'fallback理由：'+json.dumps(planning['fallback_reasons'],ensure_ascii=False),'',
        '## 比較から見えた弱点','',
        f"計画付き判断{sum(planning['selected_goals'].values()):,}回のうち、手札改善は{planning['selected_goals'].get('IMPROVE_HAND',0):,}回（{pct(planning['selected_goals'].get('IMPROVE_HAND',0)/sum(planning['selected_goals'].values()))}）、番終了は{planning['selected_goals'].get('END_TURN_SAFELY',0):,}回。次番攻撃準備は{planning['selected_goals'].get('PREPARE_NEXT_ATTACK',0)}回に留まる。育成の達成は進化やエネルギー不足の部分改善も含み、攻撃成立や勝利を保証しない。高い育成達成率だけでは実戦効果を説明できない。",'',
        '同じA相手に限定した戦術指標（BとCは各480戦、同じ初期条件。行動後の状態は異なる）：','',
        '| 指標 | B | C |','|---|---:|---:|']
    same=phase['common_A_tactical']
    for label,key in [('通常攻撃なし割合','normal_attack_missing_fraction'),('後続準備ターン割合','followup_ready_turn_fraction')]:
        lines.append(f"| {label} | {pct(same['B'][key])} | {pct(same['C'][key])} |")
    lines.append(f"| 初回attack操作の平均番 | {number(same['B']['first_normal_attack_turn_observed'])} | {number(same['C']['first_normal_attack_turn_observed'])} |")
    for label,key in [('準備損失行動数','preparation_loss_actions'),('にげる回数','retreats')]:
        lines.append(f"| {label} | {same['B']['counts'].get(key,0)} | {same['C']['counts'].get(key,0)} |")
    lines+=['',
        'これらは悪化と整合する観測であり、特定の目標が敗因であることの因果分解ではない。経路評価は終端1手の補助評価点も使うため、経路全体の位置・資源コストを取り切れない。手札価値の改善と攻撃への接続、部分育成と実際の攻撃可能性の違いを次のレビュー対象にする。今回の設定は修正しない。',
        'TAKE_PRIZES/WIN_NOWの多くがfallback関与になるのは、カード内容不明の強制サイド取得を補助評価へ渡す保守的分類も含む。計画の寄与がないと断定できず、plannerのみ成功率だけでも強さを評価しない。',
        f"探索対象判断の時間安全停止は{planning['fallback_reasons'].get('time_safety',0):,}回。再構成・遷移の原子的処理を途中中断しないため最大判断時間は500msを超えた。対戦継続はできたが、GUI応答性には改善余地がある。",'',
        '## 判断時間と計算資源','',
        f"Cのプランナー内判断時間：平均{number(planning['decision_ms']['mean'])}ms、中央値{number(planning['decision_ms']['median'])}ms、P95 {number(planning['decision_ms']['p95'])}ms、最大{number(planning['decision_ms']['max'])}ms。観測/dispatchを含むHeadless平均は{number(c['tactical']['mean_decision_ms'])}ms。BのHeadless平均は{number(b['tactical']['mean_decision_ms'])}ms。",'',
        '時間分布は強制選択を含むCの全判断が対象。非強制判断だけの中央値/P95は今回の計測形式では分離しておらず、全判断平均を複雑な探索判断の速度保証とはしない。',
        f"Cの平均探索{number(planning['mean_nodes_per_decision'])}遷移、最大{planning['max_nodes_per_decision']}遷移/判断。安全時間停止はfallback理由time_safetyとして計測。原子的処理を中断しないため500ms付近の超過があり得る。平均100ms以下は目標値で、実測値から判定する。",'',
        f"pilot/独立の累積計算{resources['seconds']:.2f}秒（{resources['seconds']/60:.2f}分）/3600秒。CPU平均{resources['cpu_mean']:.2f}%・最大{resources['cpu_max']:.2f}%、Jobピーク{resources['job_peak_mib']:.2f}MiB、最低利用可能{resources['minimum_available_mib']:.0f}MiB。最大4worker・4096MiB Job・Below Normal。温度未取得、CPUから熱的安全を保証しない。OS/BIOS/ファン設定は変更しない。",'',
        'セッション記録：'+json.dumps(resources['sessions'],ensure_ascii=False),'',architecture,
        '## 機能・保存・GUI確認','',
        'Simulator全体188/188、J1専用21/21（全体に含む件）、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4。旧Hの両ID・I1/I2保存候補を保持し、旧DBの限定dispatch互換と任意ソース改変の拒否を確認した。非公開順/手札/サイド/RNGの変更に対する同値、元状態不変、予算・fallback、時計付き再検証、計画記録の整合性を確認した。',
        '部分経路が見つかった後に時間停止した判断のリプレイ検証も追加した。再生側のメタデータ正規化だけを修正し、凍結CのAI・設定・対戦実行コード15指紋は変更していない。',
        'B確定後のCでも11ケースを再確認。Gの旧レックウザ敗戦はハッシュ一致。Step10は番終了、公開の致死脅威から守る対照は退避を選択。進化→手貼り→攻撃、手貼り→こんじきのほのお→攻撃、能力勝利、目標維持、未知ドロー、予算不足/サンプラー欠如のfallbackを記録した。具体的な本人の観測・手札・条件・予定列・実行は `S11_TACTICAL_PLANNER_CASES.md` と `benchmarks/s11-j1-cases.json`。',
        '保存した合成10例の予定列を実際の共有エンジン上でも全手検証し、合法性と3つのWIN_NOW経路の終局勝利を確認した。予測粒子の勝利だけを根拠にせず、実fixtureのエネルギー/強制サイド取得を含む列を実行した。これは戦術的な最適解の証明ではない。検証は `s11-j1-case-verification.json`。',
        'B指定のCをGUIの選択肢から確認し、1280×720/1440×900の盤面と判断詳細を確認。画像は私的な盤面を含むためGit除外の `test-results/s11-j1-frozen-*.png` に保存。公開表示の計画詳細は隠れる。',
        '', '## 再現・保存','',
        '`s11_planner_study.py --evaluator s11i-2a1e18957f71dfaf --prepare` は事前計画を照合する。初回は--pilot→--run。完走済みの追加対戦は行わず `s11_planner_report.py` でDBを再集計/検証、`s11_planner_document.py` で本書を再生成する。停止はLOCAL/STOP、再開はSQLiteの未処理IDのみ。予算を延長しない。',
        '新AI設定実体・DB・私的リプレイ・キャッシュはGit除外。cloneでは既存 `s11_multiplier_restore.py` でBの設定を復元後、保存planのconfigを `PlannerConfig(**plan["config"])` としてregisterする。生成IDが保存Cと一致しなければ旧IDを上書きしない。',
        f"保存済み全{result['verification']['dbs']}DBのSQLite整合性、IDマスク、条件均等、AI/レシピ/ソース指紋、512ノード上限、比較前の独立範囲固定を追加対戦0で照合。結果は `benchmarks/S11_TACTICAL_PLANNER_RESULTS.json`。",'',
        '## 限界とJ2への提案','',
        '幅8・深度8・512遷移・初期対象数の制約で見落とす経路がある。未知情報では止めるため、検索/ドローを含む長いコンボは分割される。探索不能はルール上の達成不能を証明しない。有限粒子は一般的な情報集合探索の偏りを解決しない。',
        '純ノード予算では同じ観測・設定・seedから同じ判断を再現する。実対戦の500ms安全時計は他アプリや並列負荷の影響を受け、同seedでも安全停止位置が変わり得る。リプレイは記録ノード量を前提に再計算する。区間はその計算環境を含む今回の固定実行条件の記述である。',
        '保護・次番準備・手札価値は観測上の近似で、未知の呼出しや相手応答を保証しない。経路価値は進捗と末端の補助評価も使うため、必要以上に早い位置変更や、経路全体の資源消費の過小評価が残り得る。機能例followup-before-weak-attackの退避→手貼り等は戦術仮説として人間が見直す対象。',
        'J2にはGoal Generator/前提記述/Goal Evaluator/達成述語/条件付き境界を拡張する接点を提案する。ヤドキングのコピー成立、イルカマンのチェンジ、ボム後の攻撃継続を、合法経路と資源/位置コストを含む固有目標として別実装する。今回それらの固定スクリプトを増やさない。サイド交換・複数ターンはJ3、探索統合はJ4。J1の比較で悪化や改善未確認でも、勝てるまでseedや設定を追加せずレビューを待つ。']
    path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    case_document(result)
    result['report_source_sha256']=sha256(Path(__file__).read_bytes()).hexdigest()
    write_json(BENCH/'S11_TACTICAL_PLANNER_RESULTS.json',result)
    print('DOCUMENT_WRITTEN',result['total_games'],'games;',conclusion,flush=True)


if __name__=='__main__': main()

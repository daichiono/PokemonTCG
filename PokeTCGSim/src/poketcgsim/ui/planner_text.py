"""Private spectator/reviewer display; callers enforce existing full-info gate."""
from poketcgsim.ui.session import ACTION_NAMES


def report_text(report,context,metadata):
    def card_name(card):
        for board in context['players']:
            for p in ((board['active'],) if board['active'] else ())+board['bench']:
                if p.stack[0]==card: card=p.stack[-1]
        definition=context['visible_definitions'].get(card)
        return metadata.get(definition.id,{}).get('name',definition.id) if definition else '未確認'
    goal=report.get('goal') or {}
    target=goal.get('target')
    missing=report.get('missing',{})
    colors={'water':'水','fire':'炎','electric':'雷','steel':'鋼','psychic':'超','dark':'悪','fighting':'闘'}
    conditions=[]
    if missing.get('evolution_required'): conditions.append('進化が必要（現在の合法な進化：'+('あり' if missing.get('evolution_timing_legal') else 'なし')+'）')
    if missing.get('needs_benching'): conditions.append('手札から場へ出す必要あり')
    if missing.get('missing_energy'):
        conditions.append('不足エネルギー '+str(missing['missing_energy'])+'枚：'+
            '・'.join(colors.get(k,k)+str(v) for k,v in missing.get('missing_colors',{}).items()))
    if missing and not missing.get('active'): conditions.append('バトル場への移動が必要')
    if missing.get('attack_lock'): conditions.append('この番のワザ使用制限あり')
    if missing.get('conditions'): conditions.append('特殊状態：'+'・'.join(missing['conditions']))
    if missing: conditions.append('手貼り：'+('使用済み' if missing.get('attachment_used') else '未使用'))
    reasons={'initial_goal':'新しい目標を選択', 'observed_goal_achieved':'実行後の観測で前の目標達成を確認',
        'new_information_after_conditional_action':'条件付き行動の結果が判明したため再計画',
        'target_or_route_unavailable':'対象・経路が継続できないため再計画',
        'goal_valid_replan_from_new_observation':'同じ目標を維持し、新しい観測で経路を再確認'}
    reason=str(report.get('change_reason',''))
    for code,label in reasons.items(): reason=reason.replace(code,label)
    reason=reason.replace('; selected alternative feasible goal','。現在達成可能な代替目標を選択')
    failures={'forced_or_setup_or_blind_prize':'初期配置・単一合法手・非公開サイドのため補助評価を使用',
        'sampler_unavailable':'情報集合の再構成機能を利用できない', 'time_safety':'判断時間の安全上限',
        'sampling_or_legal_reconstruction_failed':'観測情報から合法な仮想局面を再構成できない',
        'no_achievable_route_within_budget':'ノード・深度予算内に達成経路が見つからない',
        'first_action_no_longer_legal':'計画の先頭手が現在の合法手と一致しない'}
    lines=['現在の目標：'+goal.get('name','補助評価器へフォールバック'),
        '対象：'+(card_name(target) if target else '共通目標'),
        '目標価値（近似）：'+str(goal.get('value','—'))+'／経路価値（近似）：'+str(round(report['route_value'],2) if 'route_value' in report else '未生成'),
        '目標・経路価値と、下欄の固定補助評価点は別の尺度です。',
        '不足・前提条件：'+('／'.join(conditions) if conditions else '共通目標または追加条件なし'),
        '予定行動（'+('条件付き・観測後に再計画' if report.get('conditional') else '合法経路・先頭1手のみ実行')+'）：']
    for i,action in enumerate(report.get('plan',())):
        details=' → '.join(card_name(c) for c in (action.get('card'),action.get('target')) if c in context['visible_definitions'])
        lines.append(f"{i+1}. P{action['actor']+1} {ACTION_NAMES.get(action['kind'],action['kind'])} {details}")
    selected=report.get('selected_action') or {}
    lines+=['選択：'+ACTION_NAMES.get(selected.get('kind'),selected.get('kind','補助評価')),
        '進捗：'+('条件付き部分で停止し、結果の観測後に再計画' if report.get('conditional') else '合法経路を確認・先頭1手だけ実行' if report.get('plan') else '計画なし'),
        '目標維持・変更理由：'+reason,
        '計画失敗理由：'+failures.get(report.get('failure'),str(report.get('failure') or 'なし')),
        'フォールバック：'+('あり' if report.get('fallback') else 'なし'),
        f"探索ノード：{report.get('nodes',0)}　判断時間：{1000*report.get('seconds',0):.2f}ms"]
    return '\n'.join(lines)

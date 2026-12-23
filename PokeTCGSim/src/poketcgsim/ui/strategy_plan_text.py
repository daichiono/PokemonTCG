"""Render J3 Shadow estimates only after the existing private-view gate."""
def report_text(report,context,metadata):
    if report is None:return '全情報観戦・本人の判断記録を選択してください。'
    def name(card):
        for board in context['players']:
            for p in ((board['active'],) if board['active'] else ())+board['bench']:
                if p.stack[0]==card:card=p.stack[-1]
        definition=context['visible_definitions'].get(card)
        return metadata.get(definition.id,{}).get('name',definition.id) if definition else '既に場を離れた対象'
    lines=['J3 Shadow：条件付きサイド取得計画（採用行動は変更しません）',
        '自分の攻撃機会は最大2回。打点・資源・相手の応答は再検証が必要です。勝利証明ではありません。',
        '自分の残りサイド '+str(report['observed']['own_prizes'])+'／相手 '+str(report['observed']['opponent_prizes']),
        '再計画：'+report['replan']['status'],'']
    for i,plan in enumerate(report['plans'][:4],1):
        lines.append(f"案{i}：条件成立時 {plan['prizes_if_conditions_hold']}枚／{plan['attack_opportunities']}攻撃機会"+('（取り切り候補）' if plan['finishes_if_conditions_hold'] else ''))
        for leg in plan['legs']:
            lines.append(f"  {name(leg['attacker'])} → {name(leg['target'])}：見積{leg['estimated_damage_per_attack']} × {leg['attacks']}回／現在の不足エネ{leg['missing_energy_now']}")
        reply=plan['reply_scenario']
        lines.append('  返しに攻撃役を倒されると相手は'+str(reply['prizes_given_if_knocked_out'])+'枚取得'+('、サイド取り切りの危険' if reply['loses_if_knocked_out'] else ''))
        lines.append('  条件：対象のバトル場への移動、攻撃役の生存・準備、ワザ後の制限と資源を実観測で確認。')
    if not report['plans']:lines.append('この公開盤面から2攻撃機会以内の候補を作れません。計画不能と必敗は同義ではありません。')
    lines+=['','相手の手札・将来ドロー・進化・加速・回復・呼び出し等は応答モデルに含みません。',
        '未知のサイド内容やドローを必要資源として確保済み扱いしません。']
    return '\n'.join(lines)

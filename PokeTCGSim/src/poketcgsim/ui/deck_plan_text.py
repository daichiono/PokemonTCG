"""Private J2 prerequisites and unverified prefixes; caller enforces view gate."""
from poketcgsim.ui.session import ACTION_NAMES

def report_text(decision,context,metadata):
    def name(card):
        for b in context['players']:
            for p in ((b['active'],) if b['active'] else ())+b['bench']:
                if p.stack[0]==card:card=p.stack[-1]
        d=context['visible_definitions'].get(card)
        return metadata.get(d.id,{}).get('name',d.id) if d else '未確認'
    lines=['デッキ固有の前提（観測上の近似。達成や最適解の保証ではありません）']
    for p in decision.deckplan.get('plans',[]):
        lines+=['',p['name']+('：条件付き・再観測が必要' if p['conditional'] else '：既知条件から合法経路を検証'),
            '対象：'+'／'.join(name(c) for c in p['targets'])]
        pre=p['prerequisites']
        for card,missing in (pre.get('attackers') or pre.get('targets') or {}).items():
            lines.append(name(card)+'：進化'+('必要' if missing.get('evolution_required') else '不要')+
                '／不足エネルギー '+str(missing.get('missing_energy'))+'／手貼り'+('使用済み' if missing.get('attachment_used') else '未使用'))
        if 'known_top' in pre:lines.append('本人が確認したコピートップ：'+('／'.join(metadata.get(c,{}).get('name',c) for c in pre['known_top']) or '未確認'))
        if 'academy_legal' in pre:lines.append('既知手札をトップに置ける：'+('はい' if pre['academy_legal'] else 'いいえ'))
        if 'known_fire' in pre:lines.append('既知の手札の炎エネルギー：'+str(pre['known_fire'])+'枚')
        if 'bomb_sources' in pre:lines.append('公開のボム源：'+'／'.join(name(c) for c in pre['bomb_sources']))
        if 'public_targets' in pre:lines.append('公開対象の残りHP：'+'／'.join(name(c)+' '+str(hp) for c,hp in pre['public_targets']))
    stops={'unknown_information':'未知情報で停止','opponent_choice':'相手の選択で停止','horizon':'深度上限','public_prize_boundary':'公開サイド処理まで確認','complete':'比較完了'}
    def path(raw):return ' → '.join(ACTION_NAMES.get(a['kind'],a['kind']) for a in raw)
    partial=decision.selective.get('baseline_partial')
    if partial:lines+=['','Bの途中列：'+path(partial['path']),stops.get(partial['stop'],partial['stop'])]
    for prefix in decision.selective.get('conditional_prefixes',[]):
        lines+=['','条件付きの前半列（勝利・利益は未認証）：'+path(prefix['path']),stops.get(prefix['stop'],prefix['stop'])]
    lines+=['','未観測の取得サイドの内容・シャッフル後の順番を予定の手段として利用しません。']
    return '\n'.join(lines)

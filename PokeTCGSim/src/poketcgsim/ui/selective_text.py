"""Caller applies the existing private/full-information gate."""
from poketcgsim.ui.session import ACTION_NAMES
import json
def report_text(r,context=None,metadata=None):
    def action(a):
        a=a or {};text=ACTION_NAMES.get(a.get('kind'),a.get('kind','なし'))
        if context:
            for key in ('card','target'):
                c=a.get(key);definition=context['visible_definitions'].get(c)
                if definition:text+=' '+(metadata or {}).get(definition.id,{}).get('name',definition.id)
        return text
    reasons={'WIN_NOW':'既知情報で終局勝利','ATTACK_NOW':'有効な攻撃の成立','TAKE_PRIZES':'サイド取得の改善',
        'AVOID_CRITICAL_LOSS':'即時敗北の回避','PRESERVE_ATTACK_ROUTE':'攻撃経路の維持',
        'baseline_certified_win':'Bの継続経路で確定勝利','ordinary_baseline_decision':'通常判断はBを維持',
        'baseline_incomparable':'未知情報・地平線等で基準経路が比較不能','no_clear_benefit':'明確な利益なし',
        'worse_prizes_taken':'取得サイドが悪化','excess_resource_cost':'過剰な資源消費','time_safety':'時間安全停止でBへ復帰',
        'forced_or_setup':'初期配置・強制選択','baseline_immediate_win':'Bが即時勝利を選択','disabled':'探索無効'}
    reason=reasons.get(r['reason'],r['reason'])
    lines=['主判断：既存AI B','Bの選択：'+action(r.get('baseline_action')),
        '戦術探索：'+('起動' if r['triggered'] else '不要'),'起動理由：'+('・'.join(r['triggers']) or r['reason']),
        '上書き候補：'+('承認' if r['approved'] else '却下/なし')+'／'+reason,
        '実行：'+action(r.get('final_action')),
        'Shadow Mode：'+('仮想候補のみ。実際はBを実行' if r['mode'].startswith('shadow_') else 'なし'),
        f"探索{r['nodes']}遷移／判断{1000*r['seconds']:.2f}ms"]
    if r['triggered']:
        for title,key in [('基準経路','baseline_route'),('代替経路','alternative_route')]:
            route=r.get(key);lines+=['',title+'：'+(' → '.join(action(a) for a in route['path']) if route else '比較未完了')]
            if route:lines.append('終端比較（同じ開始観測・同じサンプル）：'+json.dumps(route['results'],ensure_ascii=False))
    return '\n'.join(lines)

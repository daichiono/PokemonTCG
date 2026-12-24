from poketcgsim.ui.session import ACTION_NAMES
def report_text(report):
    lines=['J4 F＋S10探索統合（有限モデル比較、勝利保証ではありません）',
        '理由：'+report['reason']+'／実上書き：'+str(report['overridden']),
        '再計画：'+report['replan'],f"遷移：F {report['parent_nodes']}＋追加 {report['new_nodes']}（提案 {report['proposal_nodes']}）"]
    proposal=report.get('proposal')
    if proposal:
        lines+=['S10提案方式：'+proposal['mode'],'S10の値だけで採用せず、Fと同条件で実行検証します。']
        for c in proposal['candidates']:
            lines.append('提案：'+ACTION_NAMES.get(c['action']['kind'],c['action']['kind'])+'／評価 '+str(round(c['value'],3)))
    for index,branch in enumerate(report['comparisons']):
        for line in branch:
            result=line['result'];lines.append(('F' if not index else '提案')+f"／サンプル{line['sample']}／相手{line['response']}：{line['stop']} 取得{result['prizes_taken']}・渡す{result['prizes_given']}")
    if report.get('partial_diagnostics_discarded'):lines.append('追加段階の途中停止：部分診断を棄却しFを維持。保存時の停止件数は境界検証のみで、部分経路を再実行/認証しません。')
    lines.append('先頭1手のみ実行。次の実観測でFから再計画します。')
    return '\n'.join(lines)

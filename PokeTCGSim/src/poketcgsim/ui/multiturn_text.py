from poketcgsim.ui.session import ACTION_NAMES

def report_text(report):
    lines=['J3-B 複数ターン計画：共有エンジンによる条件付き実行',
        '有限サンプルと2つの相手方策の比較です。実対戦での勝利保証ではありません。',
        '採否：'+report['reason']+'／実上書き：'+str(report['overridden']),
        '再計画：'+report['replan'],
        f"遷移：D1 {report['parent_nodes']}＋新段階 {report['new_nodes']}／完了ペア {report['paired_conditions']}/{report['required_conditions']}"]
    for index,branch in enumerate(report['comparisons']):
        lines+=['',('D1の先頭手' if index==0 else '代替の先頭手')]
        for line in branch:
            result=line['result'];actions=line['path']
            lines.append(f"サンプル{line['sample']}／相手{line['response']}：{line['stop']}、相手の行動{line['opponent_actions']}回、本人が操作した番番号{line['own_turns']}")
            lines.append(f"  取得{result['prizes_taken']}・相手に渡す{result['prizes_given']}／モデル内勝利{result['win']}・敗北{result['loss']}")
            lines.append('  '+' → '.join(('自' if a['perspective']==report.get('actor') else '相')+ACTION_NAMES.get(a['action']['kind'],a['action']['kind']) for a in actions[:16]))
    lines+=['','実行するのは先頭1手だけです。実観測後は情報集合を再構成し、相手の応答後も再計画します。']
    return '\n'.join(lines)

"""Compare the reported Dragapult symptoms with the same fixed Rayquaza AI."""
import json
from pathlib import Path
from statistics import median

from poketcgsim.agents.versions import BASELINE, CURRENT
from poketcgsim.simulation.compare_ai import compare_match
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from s6_baseline import DragapultAudit, TARGET_SEEDS


def run(snapshot, version):
    cases, results = {}, []
    for seed in TARGET_SEEDS:
        for first in (0, 1):
            audit = DragapultAudit(seed, first, cases)
            result = compare_match(snapshot, ('rayquaza', 'dragapult'), (BASELINE, version), seed, first, on_decision=audit)
            results.append({**result, 'audit': audit.summary()})
    phantom = [r['audit']['first_phantom_dive_turn'] for r in results if r['audit']['first_phantom_dive_turn'] is not None]
    summary = {'matches': len(results), 'completed': sum(r['completed'] for r in results),
               'dragapult_wins': sum(r['winner'] == 1 for r in results),
               'dragapult_losses': sum(r['winner'] == 0 for r in results),
               'draws': sum(r['completed'] and r['winner'] is None for r in results),
               'budew_deployed_games': sum(bool(r['audit'].get('budew_deployed')) for r in results),
               'budew_attack_games': sum(bool(r['audit'].get('budew_attacks')) for r in results),
               'phantom_dive_games': len(phantom), 'median_first_phantom_turn': median(phantom) if phantom else None,
               'drakloak_knockouts': sum(r['audit'].get('drakloak_knockouts', 0) for r in results),
               'early_turns_without_attachment': sum(r['audit'].get('early_turn_without_manual_attachment', 0) for r in results)}
    return {'version': version, 'summary': summary, 'runs': results}


if __name__ == '__main__':
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    report = {'seeds': list(TARGET_SEEDS), 'fixed_opponent': BASELINE,
              'baseline': run(snapshot, BASELINE), 'candidate': run(snapshot, CURRENT)}
    path = Path(__file__).with_name('s6-dragapult-comparison.json')
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k: report[k]['summary'] for k in ('baseline', 'candidate')}, ensure_ascii=False, indent=2))

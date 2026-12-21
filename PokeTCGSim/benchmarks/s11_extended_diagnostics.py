"""Training-only action sensitivity for the predeclared S11 experiment.

This is a diagnostic on parent-generated trajectories, not a strength estimate.
No independent-final seed or hidden zone is used to choose an action.
"""
from collections import Counter
from pathlib import Path

from poketcgsim.agents.evaluation import load_version
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.training.pipeline import read_state
from poketcgsim.agents.versions import choose_version
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot


def main():
    root = Path(__file__).resolve().parents[1]
    state = read_state(root/'data/training_runs/s11-extended-mutation-1')
    if state['status'] != 'finished':
        raise ValueError('Complete the frozen experiment before running post-hoc diagnostics')
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    config = state['identity']['config']
    prepared = PreparedDecks(snapshot, config['decks'])
    result = {'purpose': 'training-only action sensitivity; not estimated strength',
              'trajectories': 'one registered mirror matchup per deck, both first players, per generation',
              'generations': []}
    for g in state['generations']:
        seed = config['train']['start']+g['index']*config['train']['count']
        parent = load_version(g['parent'])['parameters']
        counters = {v: {d: Counter() for d in config['decks']} for v in g['candidates']}
        switches = {v: Counter() for v in g['candidates']}
        for deck in config['decks']:
            def inspect(before, decision, observation, after, events):
                # This callback never reads private state; only the legal observation.
                for version in g['candidates']:
                    alternative = choose_version(version, observation, deck, 'deck', seed+1000003)
                    if alternative.selected.action not in observation['actions']:
                        raise AssertionError('An evaluated candidate returned an illegal action')
                    counter = counters[version][deck]
                    counter['all_decisions'] += 1
                    if len(observation['actions']) <= 1:
                        continue
                    changed = alternative.selected.action != decision.selected.action
                    counter['nonforced_decisions'] += 1
                    counter['changed_nonforced'] += changed
                    if before.phase == 'main':
                        counter['main_decisions'] += 1
                        counter['changed_main'] += changed
                    if changed:
                        switches[version][decision.selected.action.kind+' -> '+alternative.selected.action.kind] += 1
            for first in (0, 1):
                match = run_headless(prepared, (deck, deck), (g['parent'], g['parent']), seed, first,
                    step_limit=config['step_limit'], on_decision=inspect)
                if not match['completed']:
                    raise ValueError('Diagnostic parent trajectory did not complete')
        candidates = []
        for version in g['candidates']:
            parameters = load_version(version)['parameters']
            totals = sum(counters[version].values(), Counter())
            candidates.append({'version': version, 'selected': g['selected'] == version,
                'common_changes': {k: [parent['common'][k], value] for k, value in parameters['common'].items()
                                   if value != parent['common'][k]},
                'deck_overrides': parameters['decks'], 'counts': dict(totals),
                'nonforced_disagreement_rate': totals['changed_nonforced']/totals['nonforced_decisions'],
                'main_disagreement_rate': totals['changed_main']/totals['main_decisions'] if totals['main_decisions'] else None,
                'by_deck': {d: dict(c) for d, c in counters[version].items()},
                'changed_action_kinds': dict(switches[version].most_common())})
        result['generations'].append({'generation': g['index'], 'parent': g['parent'],
            'training_seed': seed, 'candidates': candidates})
        print('diagnosed generation', g['index']+1, flush=True)
    write_json(root/'benchmarks/s11-extended-diagnostics.json', result)


if __name__ == '__main__':
    main()

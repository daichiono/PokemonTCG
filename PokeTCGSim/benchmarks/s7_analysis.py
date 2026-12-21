"""Run S7 on all ten current-deck matchups and compare selected candidates."""
from collections import Counter
from dataclasses import asdict
from itertools import combinations
import json
import platform
import subprocess
from pathlib import Path

from poketcgsim.agents.analysis import detect_problems, Problem
from poketcgsim.agents.counterfactual import compare_decision
from poketcgsim.agents.sampling import supported_phase
from poketcgsim.simulation.ai_match import run_ai_match
from poketcgsim.storage.official_decks import ROSTER, load_reference
from poketcgsim.storage.problem_scenarios import save_problem, DIRECTORY
from poketcgsim.replay.history import CARD_EFFECT_REVISION, ENGINE_VERSION
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot


def main():
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    reports, selected, comparisons = [], [], []
    counts = Counter()
    for seed in (42, 43):
        for decks in combinations(ROSTER, 2):
            for first in (0, 1):
                match, report = run_ai_match(snapshot, decks, seed=seed, first=first)
                problems = detect_problems(match.history)
                counts.update(p.category for p in problems)
                reports.append({**report, 'problems': [asdict(p) for p in problems]})
                for problem in problems:
                    if problem.alternative is None or not supported_phase(match.history.path[problem.position-1].state.phase):
                        continue
                    selected.append((match.history, problem, report))
    path = Path(__file__).resolve().parents[1]
    output = DIRECTORY
    output.mkdir(parents=True, exist_ok=True)
    # Prioritize relevant categories, compare at most one per category, and
    # include the Dragapult–Rayquaza matchup when a recorded candidate exists.
    choices = []
    selected.sort(key=lambda value: (value[1].turn, value[1].position, value[2]['seed'], value[2]['first']))
    targeted = next((value for value in selected if value[2]['decks'][value[1].actor] == 'dragapult' and
                     set(value[2]['decks']) == {'rayquaza', 'dragapult'}), None)
    if targeted:
        choices.append(targeted)
    for category in ('win', 'attack_delay', 'energy_delay', 'evolution', 'knockout', 'disruption', 'followup', 'resource', 'collapse'):
        used_matchups = {tuple(value[2]['decks']) for value in choices}
        value = next((value for value in selected if value[1].category == category and tuple(value[2]['decks']) not in used_matchups), None)
        if value and len(choices) < 5:
            choices.append(value)
    baseline, baseline_report = run_ai_match(snapshot, ('rayquaza', 'dragapult'), seed=1, first=0, policy='baseline')
    for position, entry in enumerate(baseline.history.path):
        if not entry.action or entry.action.actor != 1 or entry.action.kind != 'setup_active':
            continue
        before = baseline.history.path[position-1].state
        alternative = next((i for i, c in enumerate(entry.decision.candidates) if i != entry.decision.selected_index and before.definition(c.action.card).id == 'official:46662'), None)
        if alternative is not None:
            problem = Problem(position, before.turn, 1, 'disruption', 'Baselineの初期配置でドラメシヤを採用、スボミーも合法候補。', alternative)
            choices.append((baseline.history, problem, baseline_report))
        break
    for index, (history, problem, report) in enumerate(choices, 1):
        case = {'match': {key: report[key] for key in ('decks', 'seed', 'first', 'ai_version')}, 'problem': asdict(problem)}
        try:
            result = compare_decision(history, problem.position, problem.alternative, samples=8, seed=7000+index)
            case['comparison'] = result
            filename = f"s7-comparison-{index}-{result['source_state_hash'][:12]}.ptcgscenario.json"
            save_problem(output/filename, history, problem.position, problem.category, problem.reason, result)
            case['scenario_file'] = filename
        except ValueError as error:
            case['error'] = str(error)
        comparisons.append(case)
    summary = {'matches': len(reports), 'completed': sum(r['completed'] for r in reports), 'problem_counts': dict(counts),
               'comparisons': len(comparisons), 'compared_successfully': sum('comparison' in r for r in comparisons)}
    meta = {'engine_version': ENGINE_VERSION, 'card_effect_revision': CARD_EFFECT_REVISION,
            'seeds': [42, 43], 'sample_count': 8, 'step_limit': 400, 'python': platform.python_version(),
            'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=path.parent, text=True).strip(),
            'working_tree_dirty': bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=path.parent, text=True).strip()),
            'decks': [{'deck_id': deck, 'version_id': snapshot.deck(deck).version_id,
                       'deck_code': load_reference(snapshot.deck(deck))['deck_code'], 'recipe_hash': snapshot.deck(deck).recipe_hash} for deck in ROSTER]}
    result = {'metadata': meta, 'summary': summary, 'runs': reports, 'comparisons': comparisons}
    (path/'benchmarks/s7-analysis-results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for case in comparisons:
        print(case['match'], case['problem']['category'], case.get('comparison', {}).get('summary', case.get('error')))


if __name__ == '__main__':
    main()

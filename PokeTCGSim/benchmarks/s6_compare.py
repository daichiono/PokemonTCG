"""Paired baseline comparisons with same-deck and cross-deck conditions."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations_with_replacement
import json
from pathlib import Path
import platform
import subprocess

from poketcgsim.agents.versions import BASELINE, CURRENT
from poketcgsim.replay.history import CARD_EFFECT_REVISION, ENGINE_VERSION
from poketcgsim.simulation.compare_ai import compare_match
from poketcgsim.storage.official_decks import ROSTER, load_reference
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot

DEV_SEEDS = (42, 43, 20261220)
EVALUATION_SEEDS = (821, 822, 823, 824, 825, 826, 827, 828)


def summarize(runs):
    counts = Counter()
    for run in runs:
        if not run['completed']:
            counts['incomplete'] += 1
        elif run['winner'] is None:
            counts['draw'] += 1
        elif run['versions'][run['winner']] == CURRENT:
            counts['win'] += 1
        else:
            counts['loss'] += 1
    return {key: counts[key] for key in ('win', 'loss', 'draw', 'incomplete')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evaluation', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    seeds = EVALUATION_SEEDS if args.evaluation else DEV_SEEDS
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')
    runs = []
    for seed in seeds:
        for decks in combinations_with_replacement(ROSTER, 2):
            for versions in ((CURRENT, BASELINE), (BASELINE, CURRENT)):
                for first in (0, 1):
                    runs.append(compare_match(snapshot, decks, versions, seed, first))
        print(f'Seed {seed}: {len(runs)} matches', flush=True)
    per_deck = {deck: summarize([r for r in runs if r['decks'][r['versions'].index(CURRENT)] == deck]) for deck in ROSTER}
    mirrors = {deck: summarize([r for r in runs if r['decks'] == [deck, deck]]) for deck in ROSTER}
    first = {'first': summarize([r for r in runs if r['versions'].index(CURRENT) == r['first']]),
             'second': summarize([r for r in runs if r['versions'].index(CURRENT) != r['first']])}
    summary = {'all': summarize(runs), 'by_deck': per_deck, 'mirrors': mirrors, 'by_first': first,
               'mean_decision_ms': {version: 1000*sum(r['decision_seconds'][r['versions'].index(version)] for r in runs) /
                     sum(r['decisions'][r['versions'].index(version)] for r in runs) for version in (CURRENT, BASELINE)}}
    root = DEFAULT_SCHEMAS.parents[1]
    package = root / 'PokeTCGSim/src/poketcgsim/agents'
    sources = {p.relative_to(package).as_posix(): sha256(p.read_bytes()).hexdigest() for p in
               sorted(package.rglob('*.py'))+[package/'deck_profiles.json']}
    metadata = {'evaluation': args.evaluation, 'seeds': list(seeds), 'versions': [CURRENT, BASELINE], 'sources': sources,
                'engine_version': ENGINE_VERSION, 'card_effect_revision': CARD_EFFECT_REVISION,
                'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
                'working_tree_dirty': bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=root, text=True).strip()),
                'environment': {'platform': platform.platform(), 'python': platform.python_version()},
                'decks': [{'deck_id': deck, 'version_id': snapshot.deck(deck).version_id, 'recipe_hash': snapshot.deck(deck).recipe_hash,
                           'deck_code': load_reference(snapshot.deck(deck))['deck_code']} for deck in ROSTER]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({'metadata': metadata, 'summary': summary, 'runs': runs}, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

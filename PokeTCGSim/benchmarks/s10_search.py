"""Independent, paired, all-roster S10 level comparison; raw DBs stay local."""
from dataclasses import asdict
from itertools import combinations_with_replacement, combinations
import argparse
import json
from pathlib import Path
import sqlite3
from statistics import mean

from poketcgsim.agents.search.config import defaults, fingerprint
from poketcgsim.agents.versions import CURRENT, BASELINE
from poketcgsim.agents.evaluation import load_version
from poketcgsim.simulation.batch import BatchConfig, run_batch, identity, environment_metadata
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.storage.official_decks import ROSTER


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--validation', action='store_true', help='Second unused seed, all ten non-mirror matchups against current AI')
    args = parser.parse_args()
    seed = 46101 if args.validation else 46100
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    folder = DEFAULT_SCHEMAS.parents[1]/('PokeTCGSim/data/batch_runs/s10-evaluation-validation' if args.validation else 'PokeTCGSim/data/batch_runs/s10-evaluation')
    folder.mkdir(parents=True, exist_ok=True)
    searches = defaults()
    candidate = 's9-ec5af415efab1f5a'
    load_version(candidate)  # Require retained settings; do not silently substitute.
    versions = tuple(searches) if args.validation else (BASELINE, CURRENT, *searches)
    opponents = (CURRENT,) if args.validation else (BASELINE, CURRENT, candidate)
    pairs = tuple(combinations(ROSTER, 2) if args.validation else combinations_with_replacement(ROSTER, 2))
    summaries = []
    for version in versions:
        for opponent in opponents:
            reports = []
            identities = []
            for side in (0, 1):
                # Same previously unused seed for all modes and both seats.
                config = BatchConfig(2*len(pairs), pairs, (version, opponent) if side == 0 else (opponent, version), seed=seed)
                path = folder/f'{version}-{opponent}-p{side}.ptcgbatch.sqlite3'
                summary = run_batch(snapshot, config, path, workers=8, chunk_size=1)
                identities.append(identity(snapshot, config))
                with sqlite3.connect(path) as db:
                    raw = [json.loads(row[0]) for row in db.execute('SELECT report FROM results ORDER BY id')]
                reports.extend((side, r) for r in raw)
                print(version, opponent, side, summary['outcomes'], flush=True)
            finished = [(s, r) for s, r in reports if r['completed']]
            wins = sum(r['winner'] == s for s, r in finished)
            draws = sum(r['winner'] is None for _, r in finished)
            from poketcgsim.agents.counterfactual import wilson
            by_deck = {}
            for deck in ROSTER:
                rows = [(s, r) for s, r in reports if r['decks'][s] == deck]
                by_deck[deck] = {'games': len(rows), 'wins': sum(r['completed'] and r['winner'] == s for s, r in rows),
                                 'incomplete': sum(not r['completed'] for _, r in rows)}
            by_first = {}
            for first in (True, False):
                rows = [(s, r) for s, r in reports if (r['first'] == s) == first]
                by_first['first' if first else 'second'] = {'games': len(rows), 'wins': sum(r['completed'] and r['winner'] == s for s, r in rows),
                                                           'incomplete': sum(not r['completed'] for _, r in rows)}
            summaries.append({'version': version, 'opponent': opponent, 'games': len(reports), 'wins': wins,
                              'losses': len(finished)-wins-draws, 'draws': draws, 'incomplete': len(reports)-len(finished),
                              'win_interval_95': wilson(wins, len(finished)), 'decks': by_deck,
                              'first_or_second': by_first,
                              'decisions': sum(r['decisions'][s] for s, r in reports),
                              'worker_cpu_seconds': sum(r['cpu_seconds'] for _, r in reports),
                              'peak_worker_rss_bytes': max(r['peak_rss_bytes'] or 0 for _, r in reports),
                              'mean_decision_ms': 1000*sum(r['decision_seconds'][s] for s, r in reports)/sum(r['decisions'][s] for s, r in reports),
                              'mean_match_seconds': mean(r['seconds'] for _, r in reports),
                              'search_seconds': sum(r.get('search_seconds_by_player', [0, 0])[s] for s, r in reports),
                              'transitions': sum(r.get('search_transitions', [0, 0])[s] for s, r in reports),
                              'identity': identities[0], 'second_seat_versions': identities[1]['config']['versions']})
            output = {'phase': 'S10', 'seed': seed, 'workers': 8, 'chunk_size': 1, 'environment': environment_metadata(), 'search_source': fingerprint(),
                      'profiles': {v: asdict(c) for v, c in searches.items()}, 'comparisons': summaries,
                      'note': 'Initially unused fixed seed block, repeated after a correctness fix without parameter tuning. Descriptive intervals ignore pairing and deck heterogeneity. No strength ordering or promotion established; new seeds are required for promotion.'}
            output_name = 's10-search-validation.json' if args.validation else 's10-search-results.json'
            (Path(__file__).parent/output_name).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()

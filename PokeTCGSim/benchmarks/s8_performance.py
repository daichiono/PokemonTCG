"""Measure real Windows spawn scaling with identical deterministic jobs."""
import argparse
from contextlib import closing
from itertools import combinations
import json
import os
from pathlib import Path
import sqlite3
from time import perf_counter
from uuid import uuid4

from poketcgsim.simulation.batch import BatchConfig, run_batch, environment_metadata
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot


def signatures(path):
    with closing(sqlite3.connect(path)) as db:
        return [(index, r['state_hash'], r['winner'], r['reason'], r['steps'], r['turns'], r['first_attack'])
                for index, text in db.execute('SELECT id, report FROM results ORDER BY id') for r in (json.loads(text),)]


def database_measurements(path):
    with closing(sqlite3.connect(path)) as db:
        identity = json.loads(db.execute("SELECT value FROM meta WHERE key='identity'").fetchone()[0])
        worker_peaks = db.execute('SELECT pid,max(rss) FROM results WHERE rss IS NOT NULL GROUP BY pid').fetchall()
        return identity, sum(value for _, value in worker_peaks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scale-count', type=int, default=200)
    parser.add_argument('--large-count', type=int, default=10000)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = root/'test-results'/f's8-performance-{uuid4().hex[:10]}'
    output.mkdir(parents=True)
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    pairs = tuple(combinations(ROSTER, 2))
    sizes = sorted({1, 2, 4, 8, min(16, os.cpu_count() or 1)})
    scaling = []
    reference = None
    result_path = root/'benchmarks/s8-performance-results.json'
    result = {'environment': environment_metadata(), 'database_directory': output.relative_to(root).as_posix(), 'settings': {'scale_count': args.scale_count, 'large_count': args.large_count,
                'pairs': pairs, 'seed': 8200, 'chunk_size': 8}, 'scaling': scaling, 'larger_runs': []}

    def save():
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

    started = perf_counter()
    for workers in sizes:
        path = output/f'scale-{workers}.ptcgbatch.sqlite3'
        summary = run_batch(snapshot, BatchConfig(args.scale_count, pairs, seed=8200), path, workers=workers)
        current = signatures(path)
        if reference is None:
            reference = current
        equal = current == reference
        measured_identity, peak_sum = database_measurements(path)
        result.setdefault('identity', measured_identity)
        scaling.append({'workers': workers, 'database': path.name, 'sum_recorded_worker_peaks_bytes': peak_sum, 'identical_to_serial': equal, 'speedup': summary['matches_per_second']/scaling[0]['summary']['matches_per_second'] if scaling else 1,
                        'summary': summary})
        save()
        print(f"workers={workers}: {summary['processed']} matches, {summary['elapsed_seconds']:.3f}s, {summary['matches_per_second']:.2f}/s, identical={equal}", flush=True)
        if not equal:
            raise RuntimeError('Parallel game results differed from sequential results')
    best = max(scaling, key=lambda row: row['summary']['matches_per_second'])['workers']
    result['best_workers'] = best
    for total in sorted({1000, args.large_count}):
        if total <= 0:
            continue
        path = output/f'large-{total}.ptcgbatch.sqlite3'
        last = 0
        def progress(data):
            nonlocal last
            if data['processed']-last >= 1000 or data['processed'] == total:
                last = data['processed']
                print(f"large {total}: {last}/{total}, {data['matches_per_second']:.2f}/s", flush=True)
        summary = run_batch(snapshot, BatchConfig(total, pairs, seed=9000), path, workers=best, progress=progress)
        _, peak_sum = database_measurements(path)
        result['larger_runs'].append({'workers': best, 'database': path.name, 'sum_recorded_worker_peaks_bytes': peak_sum, 'summary': summary})
        save()
    result['total_wall_seconds'] = perf_counter()-started
    save()
    print('S8 performance measurement saved', flush=True)


if __name__ == '__main__':
    main()

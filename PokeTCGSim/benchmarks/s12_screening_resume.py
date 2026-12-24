"""Resume only pending frozen IDs after inspected Baseline step-limit pauses.

No result overwrite, retry of recorded incomplete games, condition change, or
additional seed. Other exceptions and non-Baseline incomplete games remain stops.
"""
import json
import sqlite3
import subprocess
import sys
from contextlib import closing

from s12_screening import ROOT, LOCAL, prepare, batches, snapshot, read
from poketcgsim.agents.optimize import write_json
from poketcgsim.simulation.batch import BatchStore, identity


def inspect(plan):
    records = {}; incomplete = []; expected = 0
    for name, config in batches('screening', plan):
        expected += config.total
        path = LOCAL / 'screening' / (name + '.sqlite3')
        if not path.exists():
            continue
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            for index, raw in db.execute('select id,report from results'):
                report = json.loads(raw); records[name, index] = raw
                if not report['completed']:
                    incomplete.append((name, index, report))
    for name, index, report in incomplete:
        assert report['reason'] == 'step_limit' and report['error'] is None and report['steps'] == 1000, (name, index)
        assert 's6-heuristic-1' in report['versions'], 'New non-Baseline stability issue: inspect before continuation'
    return records, incomplete, expected


def main():
    plan = prepare()
    proof = read(ROOT / 'benchmarks/S12_SCREENING_DIAGNOSIS.json')
    assert proof['state_hash_matches'] and proof['all_transitions_validated']
    old, incomplete, expected = inspect(plan)
    reviews = read(LOCAL / 'resume-review.json') if (LOCAL / 'resume-review.json').exists() else []
    for attempt in range(12):
        if len(old) == expected:
            break
        print('RESUME_PENDING', len(old), '/', expected, 'recorded_step_limits', len(incomplete), flush=True)
        result = subprocess.run([sys.executable, str(ROOT / 'benchmarks/s12_screening.py'),
                                 '--run', 'screening', '--workers', '4'], cwd=ROOT.parent)
        current, incomplete, expected = inspect(plan)
        assert all(current.get(key) == raw for key, raw in old.items()), 'Recorded results changed'
        assert len(current) > len(old), 'No pending-ID progress; stop'
        reviews.append({'attempt': attempt + 1, 'recorded_before': len(old), 'recorded_after': len(current),
                        'recorded_step_limits': len(incomplete), 'returncode': result.returncode,
                        'prior_rows_unchanged': True})
        write_json(LOCAL / 'resume-review.json', reviews)
        old = current
        if result.returncode:
            ledger = read(LOCAL / 'operations.json')
            assert ledger['sessions'][-1]['ack'] == -1
            message = read(LOCAL / 'last-error.json')['error']
            progress_only = '[WinError 5]' in message and 'progress.json' in message
            assert message == 'Incomplete game; preserve result and stop' or progress_only
            if progress_only:
                # The failing progress write follows a committed SQLite record.
                # Recheck every existing DB before resuming the frozen runner.
                for name, config in batches('screening', plan):
                    path = LOCAL / 'screening' / (name + '.sqlite3')
                    if path.exists():
                        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
                            assert db.execute('pragma integrity_check').fetchone()[0] == 'ok'
                reviews[-1]['progress_only_windows_io_pause_integrity_checked'] = True
                write_json(LOCAL / 'resume-review.json', reviews)
    assert len(old) == expected, 'Bounded resume attempts exhausted; inspect before further work'
    # A final recorded step-limit may pause after the last ID. Finalize metadata
    # only, with every original outcome and report byte left unchanged.
    for name, config in batches('screening', plan):
        path = LOCAL / 'screening' / (name + '.sqlite3')
        store = BatchStore(path, identity(snapshot(), config), config)
        try:
            assert store.db.execute('select count(*) from results').fetchone()[0] == config.total
            store.set('status', 'finished'); store.db.commit()
        finally:
            store.close()
    again, _, _ = inspect(plan)
    assert again == old
    write_json(ROOT / 'benchmarks/S12_SCREENING_RESUMPTIONS.json', {
        'schema': 's12-screening-resumptions-1', 'all_reserved_ids_recorded': True,
        'recorded_incomplete_not_replayed_for_screening': True, 'separate_functional_reproduction_games': 1,
        'result_rows_unchanged': True,
        'conditions_changed': False, 'allocated_jobs': expected,
        'recorded_step_limits': len(incomplete), 'reviews': reviews})
    print('ALL_RESERVED_IDS_RECORDED', expected, 'step_limits', len(incomplete), flush=True)


if __name__ == '__main__':
    main()

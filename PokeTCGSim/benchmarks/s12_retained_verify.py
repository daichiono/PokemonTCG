"""Verify pre-fix DBs under their retained rules; never migrate or run games.

Requires the detached e4cd38f worktree at test-results/s12-legacy-e4cd38f,
with its data junction pointing to the existing local Simulator data.
"""
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from poketcgsim.simulation.batch import identity, compatible_identity, config_from_document
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ('s11-j1-planner', 's11-j1b-selective-v2', 's11-j2-deck-plans',
           's11-j3b-multiturn', 's11-j3c-efficient', 's11-j4-integrated')


def main():
    legacy = ROOT / 'test-results/s12-legacy-e4cd38f'
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=legacy, text=True).strip()
    assert commit.startswith('e4cd38f')
    databases = [p for folder in FOLDERS for p in sorted((ROOT / 'data/batch_runs' / folder).rglob('*.sqlite3'))]
    before = {p: sha256(p.read_bytes()).hexdigest() for p in databases}
    env = dict(os.environ, PYTHONPATH=str(legacy / 'PokeTCGSim/src') + os.pathsep + str(ROOT.parent / '.python-deps'))
    output = subprocess.check_output([sys.executable, str(legacy / 'PokeTCGSim/benchmarks/s11_integrated_verify.py')],
                                     cwd=legacy, env=env, text=True, encoding='utf-8')
    old_validation = json.loads(output.strip().splitlines()[-1])
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')
    rejected = 0
    for path in databases:
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            stored = json.loads(db.execute("select value from meta where key='identity'").fetchone()[0])
            current = identity(snapshot, config_from_document(stored))
            assert stored['card_effect_revision'] != current['card_effect_revision']
            assert not compatible_identity(stored, current)
            rejected += 1
    assert rejected == 66
    assert all(sha256(p.read_bytes()).hexdigest() == digest for p, digest in before.items())
    result = {'schema': 's12-retained-rule-transition-1', 'legacy_commit': commit,
              'legacy_validation': old_validation, 'current_rules_reject_old_DB_resume': rejected,
              'DB_bytes_unchanged': True, 'additional_games': 0,
              'database_hashes': {p.relative_to(ROOT).as_posix(): digest for p, digest in before.items()}}
    (ROOT / 'benchmarks/S12_RETAINED_VERIFICATION.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'database_hashes'}, ensure_ascii=False))


if __name__ == '__main__':
    main()

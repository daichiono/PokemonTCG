"""Audited, bounded completion of an already frozen S11 final evaluation.

Never extends training, changes a candidate or seed, or rewrites the stopped
checkpoint. The additional budget is declared before resuming missing jobs.
"""
from hashlib import sha256
from pathlib import Path
from queue import Empty
import json
import multiprocessing as mp
from time import perf_counter

from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.evaluation import base_fingerprint
from poketcgsim.agents.search.config import fingerprint
from poketcgsim.agents.training.pipeline import read_state, read_config, evaluate, accepted, report, STATE
from poketcgsim.agents.training.resources import Job
from poketcgsim.replay.history import CARD_EFFECT_REVISION
from poketcgsim.simulation.batch import run_lock
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash
from s11_extended import export_result

EXTRA_SECONDS = 300


def finish(snapshot, directory, gate, events):
    gate.wait()
    try:
        with run_lock(directory/'supervisor'), run_lock(directory/'self-play'):
            state, config = read_state(directory), read_config(directory)
            if (state['status'] != 'paused' or state.get('stop_reason') != 'time_budget' or
                state.get('stage') != 'final-candidate' or 'final-control' not in state['evaluations'] or
                any('decision' not in g for g in state['generations']) or 'frozen' not in state):
                raise ValueError('Only a time-paused, frozen final evaluation may be completed')
            source = Path(__file__).resolve().parents[1]/'src/poketcgsim/agents/training'
            identity = state['identity']
            if (identity['snapshot'] != snapshot.content_hash or identity['rules'] != CARD_EFFECT_REVISION or
                identity['base'] != base_fingerprint() or identity['search'] != fingerprint()):
                raise ValueError('Snapshot, rule, or AI fingerprint changed')
            if state['identity']['sources'] != {p.name: sha256(p.read_bytes()).hexdigest() for p in source.glob('*.py')}:
                raise ValueError('Training source fingerprint changed')
            stopped = (directory/STATE).read_bytes()
            backup = directory/'self-play-time-budget-state.json'
            if not backup.exists():
                backup.write_bytes(stopped)
            plan = {'purpose': 'complete missing fixed final-evaluation jobs only',
                'original_identity': content_hash(state['identity']), 'frozen': state['frozen'],
                'original_checkpoint': sha256(backup.read_bytes()).hexdigest(),
                'original_max_seconds': config.max_seconds, 'additional_max_seconds': EXTRA_SECONDS,
                'max_memory_mib': config.max_memory_mib, 'candidate_selection_changes': False,
                'seed_changes': False}
            plan_path = directory/'final-budget-extension.json'
            if plan_path.exists():
                if content_hash(json.loads(plan_path.read_text(encoding='utf-8'))) != content_hash(plan):
                    raise ValueError('Final-evaluation extension plan changed')
            else:
                write_json(plan_path, plan)
            frozen = state['frozen']
            result = evaluate(snapshot, frozen['version'], config.final, config.pairs, frozen['opponents'],
                directory, 'final-candidate', config, lambda: False, lambda value: None)
            state['evaluations']['final-candidate'] = result
            state['final_assessment'] = accepted(result, state['evaluations']['final-control'])
            state['final_assessment']['candidate'] = frozen['version']
            state['status'] = 'finished'
            state['resource_extensions'] = [plan]
            state.pop('stop_reason', None)
            write_json(directory/STATE, state)
            write_json(directory/'self-play-result.json', report(state))
        events.put(('done', True))
    except BaseException as exc:
        events.put(('error', f'{type(exc).__name__}: {exc}'))


def main():
    root = Path(__file__).resolve().parents[1]
    directory = root/'data/training_runs/s11-extended-mutation-1'
    state = read_state(directory)
    if state['status'] != 'finished':
        snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
        config = read_config(directory)
        ctx = mp.get_context('spawn')
        gate, events = ctx.Event(), ctx.Queue()
        job = Job(config.max_memory_mib)
        process = ctx.Process(target=finish, args=(snapshot, directory, gate, events))
        attempt_path = directory/'final-budget-extension-attempt.json'
        # A failed or interrupted attempt cannot silently gain another budget.
        try:
            with attempt_path.open('x', encoding='utf-8') as file:
                json.dump({'status': 'started', 'max_seconds': EXTRA_SECONDS}, file)
        except FileExistsError:
            job.close()
            raise ValueError('The one-time final-evaluation extension was already used')
        started = perf_counter()
        done, error = False, None
        try:
            process.start()
            job.assign(process)
            gate.set()
            while perf_counter()-started < EXTRA_SECONDS:
                try:
                    kind, value = events.get(timeout=.1)
                    if kind == 'error':
                        error = value
                    else:
                        done = True
                    break
                except Empty:
                    if not process.is_alive():
                        break
            process.join(timeout=2)
        finally:
            job.close()
            if process.pid is not None:
                process.join(timeout=2)
                if process.is_alive():
                    process.terminate()
                    process.join()
            events.close()
            write_json(attempt_path, {'status': 'finished' if done else 'failed',
                'max_seconds': EXTRA_SECONDS, 'actual_seconds': perf_counter()-started})
        if not done:
            raise ValueError(error or 'Additional final-evaluation resource budget exhausted')
        with run_lock(directory/'supervisor'), run_lock(directory/'self-play'):
            state = read_state(directory)
            seconds = perf_counter()-started
            state['resource_extensions'][0]['actual_seconds'] = seconds
            state['elapsed_seconds'] += seconds
            write_json(directory/STATE, state)
            write_json(directory/'self-play-result.json', report(state))
    result = export_result(state, root/'benchmarks/s11-extended-results.json', True)
    print(json.dumps({'status': result['status'], 'games': result['total_scheduled_games'],
        'incomplete': result['total_incomplete'], 'elapsed_seconds': result['elapsed_seconds'],
        'final': result.get('final_assessment'), 'resource_extensions': result.get('resource_extensions')},
        ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()

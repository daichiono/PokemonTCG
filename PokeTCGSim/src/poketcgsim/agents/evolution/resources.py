"""Resource supervisor for S11-E; legacy trainer/checkpoints are untouched."""
import multiprocessing as mp
from pathlib import Path
from queue import Empty
from time import perf_counter

from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.training.resources import Job
from poketcgsim.agents.training.pipeline import report
from poketcgsim.simulation.batch import run_lock
from .pipeline import STATE, RESULT, read_state, make_identity, verify, run_pipeline


def child(snapshot, directory, config, gate, stop, events, generation_limit):
    gate.wait()
    try:
        value = run_pipeline(snapshot, directory, config, stop_requested=stop.is_set,
            progress=lambda v: events.put(('progress', v)), generation_limit=generation_limit)
        events.put(('result', value))
    except BaseException as exc:
        events.put(('error', f'{type(exc).__name__}: {exc}'))


def run_training(snapshot, directory, config, *, stop_requested=None, progress=None, generation_limit=None):
    expected = make_identity(snapshot, config)
    if generation_limit is not None and (type(generation_limit) is not int or generation_limit < 1):
        raise ValueError('世代上限は1以上です')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with run_lock(directory/'evolution-supervisor'):
        prior = read_state(directory) if (directory/STATE).exists() else {}
        if prior:
            verify(prior, expected)
            if prior['status'] == 'finished':
                return report(prior)
        remaining = config.max_seconds-prior.get('elapsed_seconds', 0)
        if remaining <= 0:
            raise ValueError('累積時間予算を消費済みです')
        ctx = mp.get_context('spawn')
        gate, stop, events = ctx.Event(), ctx.Event(), ctx.Queue()
        job = Job(config.max_memory_mib)
        process = ctx.Process(target=child, args=(snapshot, directory, config, gate, stop, events, generation_limit))
        started = perf_counter()
        result, error, reason, requested_at = None, None, None, None
        def receive(kind, value):
            nonlocal result, error
            if kind == 'result':
                result = value
            elif kind == 'error':
                error = value
            elif progress:
                progress(value)
        try:
            process.start()
            job.assign(process)
            gate.set()
            while True:
                try:
                    receive(*events.get(timeout=.1))
                except Empty:
                    pass
                elapsed = perf_counter()-started
                if elapsed >= remaining:
                    reason = 'time_budget'
                    job.terminate()
                    break
                request = stop_requested() if stop_requested else False
                if request and requested_at is None:
                    reason = 'stopped' if request == 'stopped' else 'paused'
                    requested_at = elapsed
                    stop.set()
                if requested_at is not None and elapsed-requested_at >= 2:
                    job.terminate()
                    break
                if not process.is_alive():
                    while True:
                        try:
                            receive(*events.get_nowait())
                        except Empty:
                            break
                    break
            process.join(timeout=2)
        except KeyboardInterrupt:
            reason = 'paused'
        finally:
            job.close()
            if process.pid is not None:
                process.join(timeout=2)
                if process.is_alive():
                    process.terminate()
                    process.join()
            events.close()
        if (directory/STATE).exists():
            with run_lock(directory/'evolution'):
                state = read_state(directory)
                verify(state, expected)
                state['elapsed_seconds'] = prior.get('elapsed_seconds', 0)+perf_counter()-started
                if reason or result is None:
                    state['status'] = ('stopped' if reason == 'stopped' else 'paused') if reason else 'error'
                    state['stop_reason'] = reason or 'memory_limit_or_worker_failure'
                if error:
                    state['error'] = error
                write_json(directory/STATE, state)
                write_json(directory/RESULT, report(state))
                result = report(state)
        if error:
            raise ValueError(error)
        if result is None:
            raise ValueError('学習を開始できませんでした。資源上限/worker異常を確認してください')
        return result

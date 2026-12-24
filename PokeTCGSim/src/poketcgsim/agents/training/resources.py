"""Windows Job Object bounds the entire training process tree, not the GUI."""
import ctypes
from ctypes import wintypes as w
import multiprocessing as mp
import os
from pathlib import Path
from queue import Empty
from time import perf_counter

from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.training.pipeline import run_pipeline, read_state, report, STATE
from poketcgsim.simulation.batch import run_lock


class Job:
    def __init__(self, memory_mib):
        if os.name != 'nt':
            raise ValueError('S11のプロセス全体の資源制限はWindowsで使用してください')
        class Basic(ctypes.Structure):
            _fields_ = [('ProcessTime', ctypes.c_longlong), ('JobTime', ctypes.c_longlong),
                ('Flags', w.DWORD), ('MinWorkingSet', ctypes.c_size_t), ('MaxWorkingSet', ctypes.c_size_t),
                ('ActiveLimit', w.DWORD), ('Affinity', ctypes.c_size_t), ('Priority', w.DWORD), ('Scheduling', w.DWORD)]
        class IO(ctypes.Structure):
            _fields_ = [(key, ctypes.c_ulonglong) for key in ('ReadOps', 'WriteOps', 'OtherOps', 'ReadBytes', 'WriteBytes', 'OtherBytes')]
        class Extended(ctypes.Structure):
            _fields_ = [('Basic', Basic), ('IO', IO), ('ProcessMemoryLimit', ctypes.c_size_t),
                ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]
        self.info = Extended()
        # Commit memory for all descendants; closing the job kills any survivors.
        self.info.Basic.Flags = 0x2000 | 0x200  # KILL_ON_JOB_CLOSE | JOB_MEMORY
        self.info.JobMemoryLimit = memory_mib*1024**2
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateJobObjectW.argtypes = (ctypes.c_void_p, w.LPCWSTR)
        self.api.CreateJobObjectW.restype = w.HANDLE
        self.api.SetInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD)
        self.api.AssignProcessToJobObject.argtypes = (w.HANDLE, w.HANDLE)
        self.api.TerminateJobObject.argtypes = (w.HANDLE, w.UINT)
        self.api.CloseHandle.argtypes = (w.HANDLE,)
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        if not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(self.info), ctypes.sizeof(self.info)):
            self.close()
            raise ctypes.WinError(ctypes.get_last_error())

    def assign(self, process):
        if not self.api.AssignProcessToJobObject(self.handle, w.HANDLE(process.sentinel)):
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self):
        if not self.api.TerminateJobObject(self.handle, 3):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def child(snapshot, directory, config, gate, stop, events, generation_limit):
    gate.wait()  # No grandchildren exist before the supervisor assigns the job.
    try:
        result = run_pipeline(snapshot, directory, config, stop_requested=stop.is_set,
            progress=lambda value: events.put(('progress', value)), generation_limit=generation_limit)
        events.put(('result', result))
    except BaseException as exc:
        events.put(('error', f'{type(exc).__name__}: {exc}'))


def run_training(snapshot, directory, config, *, stop_requested=None, progress=None, generation_limit=None):
    config.validate()
    if generation_limit is not None and (type(generation_limit) is not int or generation_limit < 1):
        raise ValueError('今回の世代上限は1以上です')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with run_lock(directory/'supervisor'):
        prior = read_state(directory) if (directory/STATE).exists() else {}
        remaining = config.max_seconds-prior.get('elapsed_seconds', 0)
        if remaining <= 0:
            raise ValueError('累積実行時間の予算を消費済みです。結果を確認してください')
        ctx = mp.get_context('spawn')
        gate, stop, events = ctx.Event(), ctx.Event(), ctx.Queue()
        job = Job(config.max_memory_mib)
        process = ctx.Process(target=child, args=(snapshot, directory, config, gate, stop, events, generation_limit))
        result, error, reason, requested_at = None, None, None, None
        started = perf_counter()
        try:
            process.start()
            job.assign(process)
            gate.set()
            while True:
                try:
                    kind, value = events.get(timeout=.1)
                    if kind == 'result':
                        result = value
                    elif kind == 'error':
                        error = value
                    elif progress:
                        progress(value)
                except Empty:
                    pass
                elapsed = perf_counter()-started
                if elapsed >= remaining:
                    reason = 'time_budget'
                    job.terminate()
                    break
                try:
                    request = stop_requested() if stop_requested else False
                except KeyboardInterrupt:
                    request = 'paused'
                if request and requested_at is None:
                    reason = request if request in ('paused', 'stopped') else 'paused'
                    requested_at = elapsed
                    stop.set()
                if requested_at is not None and elapsed-requested_at >= 2:
                    job.terminate()
                    break
                if not process.is_alive():
                    # Queue feeder flushes on normal child exit; drain the tail.
                    while True:
                        try:
                            kind, value = events.get_nowait()
                            if kind == 'result':
                                result = value
                            elif kind == 'error':
                                error = value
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
        # At this point no worker can still write any checkpoint or SQLite DB.
        if (directory/STATE).exists():
            with run_lock(directory/'self-play'):
                state = read_state(directory)
                state['elapsed_seconds'] = prior.get('elapsed_seconds', 0)+perf_counter()-started
                if reason or result is None:
                    state['status'] = ('stopped' if reason == 'stopped' else 'paused') if reason else 'error'
                    state['stop_reason'] = reason or 'memory_limit_or_worker_failure'
                    if error:
                        state['error'] = error
                write_json(directory/STATE, state)
                write_json(directory/'self-play-result.json', report(state))
                result = report(state)
        if error:
            raise ValueError(error)
        if result is None:
            raise ValueError('学習を開始できませんでした（メモリ予算またはworker異常）')
        return result

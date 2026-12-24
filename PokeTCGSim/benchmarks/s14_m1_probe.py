"""Isolated M1 probe: temporary synthetic data, no live data or full match.

Run with the project's Python/PYTHONPATH. Default prints aggregate measurements;
--write replaces only S14_M1_PROBE.json. Timings depend on the local machine.
"""
import importlib.abc
import importlib.metadata
import json
import platform
import sqlite3
import statistics
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

class NoQt(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.startswith(('PySide6','shiboken6')):raise RuntimeError('Qt import in engine probe: '+fullname)

sys.meta_path.insert(0,NoQt())
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS,load_snapshot
from poketcgsim.ui.session import ManualMatch
from poketcgsim.agents.versions import observe_version,choose_version,CURRENT
from poketcgsim.coaching.core import CONDITIONAL_C
from poketcgsim.replay.snapshot import save_state,state_hash
from poketcgsim.replay.history import ReplayHistory
from poketcgsim.teaching.records import TeachingStore

snapshot=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
match=ManualMatch(snapshot,('water','lucario'),6044242)
timings={CURRENT:[],CONDITIONAL_C:[]};state_sizes=[];observations=[]
with TemporaryDirectory() as folder:
    teacher=Path(folder)/'synthetic.ptcgteach.sqlite3'
    match.start_teaching(teacher,(0,1),consent=True)
    empty=teacher.stat().st_size
    for _ in range(24):
        if match.needs_handoff:match.acknowledge()
        view=match.view()
        if view['phase']=='finished':break
        before=match._state
        for version in timings:
            start=perf_counter();obs=observe_version(version,before,before.current,match.history.path[:match.history.position+1])
            choose_version(version,obs,match.deck_records[before.current]['deck_id'],'deck',0)
            timings[version].append((perf_counter()-start)*1000)
        state_sizes.append(len(save_state(before).encode()))
        from poketcgsim.teaching.records import plain
        observations.append(len(json.dumps(plain(obs),ensure_ascii=False).encode()))
        # Scripted first legal choice is synthetic, never treated as collected human data.
        match.submit(0,view['generation'])
    replay=match.history.document()
    restored=ReplayHistory.from_document(replay)
    verified=TeachingStore(teacher).verify()
    report={'schema':'s14-m1-probe-1','platform':platform.system(),'python':platform.python_version(),
            'linux_execution_verified':False,'qt_import_blocked':True,'Qt_loaded':any(m.startswith('PySide6') for m in sys.modules),
            'dependencies':{name:importlib.metadata.version(name) for name in ('jsonschema','referencing','attrs','rpds-py')},
            'synthetic_steps':len(state_sizes),'full_matches':0,'human_records_collected':0,'training_executions':0,
            'fixture_seed':6044242,'seed_purpose':'functional measurement only; not independent evaluation',
            'state_utf8_bytes':{'mean':round(statistics.mean(state_sizes)),'max':max(state_sizes)},
            'permitted_observation_utf8_bytes':{'mean':round(statistics.mean(observations)),'max':max(observations)},
            'replay_utf8_bytes':len(json.dumps(replay,ensure_ascii=False).encode()),
            'teacher_sqlite_bytes':teacher.stat().st_size,'teacher_empty_sqlite_bytes':empty,
            'teacher_bytes_per_scripted_choice':round((teacher.stat().st_size-empty)/max(1,verified['decisions'])),
            'teacher_replayed_choices':verified['replayed'],'replay_roundtrip_hash_equal':state_hash(restored.current.state)==state_hash(match._state),
            'timing_ms_windows_small_sample':{v:{'count':len(t),'mean':round(statistics.mean(t),3),'max':round(max(t),3)} for v,t in timings.items()},
            'warning':'24 scripted early boundaries on Windows only; not Linux/concurrency/complete-game performance or human teaching data.'}
if '--write' in sys.argv:
    Path(__file__).with_name('S14_M1_PROBE.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))

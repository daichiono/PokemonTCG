"""Isolated Windows sizing probe, synthetic boundaries only; no fitting/server.

Run each --ai A/C in a fresh process. --write stores aggregates only; temporary
teacher/replay bytes are never retained. This is not a Linux minimum-RAM test.
"""
import argparse
import ctypes
from ctypes import wintypes
import gc
import importlib.abc
import json
import os
from pathlib import Path
import statistics
import sys
from tempfile import TemporaryDirectory
from time import perf_counter,process_time
import zlib


def memory():
    class Counters(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[
            (name,ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage',
             'QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage',
             'PeakPagefileUsage','PrivateUsage')]
    data=Counters();data.cb=ctypes.sizeof(data)
    current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
    read=ctypes.windll.psapi.GetProcessMemoryInfo
    read.argtypes=(wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD);read.restype=wintypes.BOOL
    if not read(current(),ctypes.byref(data),data.cb):raise ctypes.WinError()
    return {name:int(getattr(data,name)) for name in ('WorkingSetSize','PeakWorkingSetSize','PrivateUsage')}


class NoQt(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.startswith(('PySide6','shiboken6')):raise RuntimeError('Unexpected Qt import')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--ai',choices=('A','C'),required=True)
    parser.add_argument('--write',action='store_true');args=parser.parse_args()
    if os.name!='nt':raise SystemExit('Windows measurement only; Linux sizing remains unverified.')
    # Lower only this process's priority, never system settings.
    current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
    set_priority=ctypes.windll.kernel32.SetPriorityClass
    set_priority.argtypes=(wintypes.HANDLE,wintypes.DWORD)
    if not set_priority(current(),0x4000):raise ctypes.WinError()
    sys.meta_path.insert(0,NoQt());stages={'python':memory()}
    from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS,load_snapshot
    from poketcgsim.ui.session import ManualMatch
    from poketcgsim.agents.versions import CURRENT,observe_version,choose_version
    from poketcgsim.coaching.core import CONDITIONAL_C
    from poketcgsim.replay.history import ReplayHistory
    from poketcgsim.replay.snapshot import save_state,state_hash
    from poketcgsim.teaching.records import TeachingStore
    stages['core_import']=memory()
    snapshot=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json');stages['catalog_loaded']=memory()
    version=CURRENT if args.ai=='A' else CONDITIONAL_C
    seed=6044342 if args.ai=='A' else 6044343
    match=ManualMatch(snapshot,('water','lucario'),seed);stages['match_created']=memory()
    points=[];timings=[];applies=[];start=perf_counter();cpu=process_time();steps=0
    with TemporaryDirectory(prefix='s14-m1b-') as folder:
        path=Path(folder)/'synthetic.ptcgteach.sqlite3'
        match.start_teaching(path,(0,1),consent=True);stages['teacher_started']=memory()
        for index in range(120):
            if perf_counter()-start>25:break
            if match.needs_handoff:match.acknowledge()
            view=match.view()
            if view['phase']=='finished':break
            state=match._state;before=perf_counter()
            obs=observe_version(version,state,state.current,match.history.path[:match.history.position+1])
            choose_version(version,obs,match.deck_records[state.current]['deck_id'],'deck',0)
            timings.append((perf_counter()-before)*1000)
            if index==0:stages['first_AI_initialized']=memory()
            before=perf_counter()
            # First legal scripted action; NOT a human choice or strength match.
            match.submit(0,view['generation']);steps+=1
            applies.append((perf_counter()-before)*1000)
            if steps in (24,60,120):
                document=match.history.document();raw=json.dumps(document,ensure_ascii=False).encode()
                points.append({'steps':steps,'global_turn':match._state.turn,'state_bytes':len(save_state(match._state).encode()),
                               'replay_bytes':len(raw),'teacher_bytes':path.stat().st_size,'memory':memory()})
                del document,raw
        wall=perf_counter()-start;cpu_seconds=process_time()-cpu;stages['after_script']=memory()
        report_doc=match.history.document();restored=ReplayHistory.from_document(report_doc)
        restored_equal=state_hash(restored.current.state)==state_hash(match._state)
        del restored,report_doc;gc.collect()
        verified=TeachingStore(path).verify();stages['after_verification']=memory()
        source=path.read_bytes();packed=zlib.compress(source,6)
        compression={'source_bytes':len(source),'zlib6_bytes':len(packed),'ratio':round(len(packed)/len(source),4),
                     'decompress_bytes_equal':zlib.decompress(packed)==source}
        stages['compression_peak']=memory()
    report={'schema':'s14-m1b-resource-probe-1','platform':'Windows','python':sys.version.split()[0],
            'ai_label':args.ai,'ai_version':version,'fixture_seed':seed,'seed_use':'functional only; never independent evaluation',
            'priority':'Below Normal','processes':1,'threads_created':0,'Qt_loaded':any(n.startswith('PySide6') for n in sys.modules),
            'API_layer_installed_or_measured':False,'Linux_measured':False,'stages_bytes':stages,'points':points,
            'scripted_steps':steps,'full_strength_matches':0,'human_records_collected':0,'training_executions':0,
            'active_script_wall_seconds':round(wall,4),'active_script_CPU_seconds':round(cpu_seconds,4),
            'single_core_active_script_percent':round(cpu_seconds/max(wall,.000001)*100,2),
            'AI_ms':{'mean':round(statistics.mean(timings),3),'max':round(max(timings),3),'count':len(timings)},
            'apply_and_teacher_ms':{'mean':round(statistics.mean(applies),3),'max':round(max(applies),3)},
            'verified_decisions':verified['replayed'],'replay_roundtrip_equal':restored_equal,'compression':compression,
            'limitations':'Synthetic early-boundary loop, includes setup. No human pacing, long-game/5-deck coverage, HTTP, Linux, RAM cap or latency measurement.'}
    if args.write:Path(__file__).with_name('S14_M1B_RESOURCE_'+args.ai+'.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main()

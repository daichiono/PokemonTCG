"""Synthetic local wire/materialization check, not an API or cloud emulator.

Creates only temporary fixtures. No real teacher data, training or strength games.
"""
import base64
from hashlib import sha256
import importlib.abc
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


class NoQt(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.startswith(('PySide6','shiboken6')):raise RuntimeError('Qt import blocked')


def main(write=False):
    if sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
        priority=ctypes.windll.kernel32.SetPriorityClass;priority.argtypes=(wintypes.HANDLE,wintypes.DWORD)
        if not priority(current(),0x4000):raise ctypes.WinError()
    sys.meta_path.insert(0,NoQt())
    from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS,load_snapshot
    from poketcgsim.ui.session import ManualMatch
    from poketcgsim.teaching.records import TeachingStore,encoded
    from poketcgsim.imitation.data import audit,snapshot_rows,FAMILIES
    from poketcgsim.replay.history import ReplayHistory
    from poketcgsim.replay.snapshot import state_hash
    from poketcgsim.agents.versions import CURRENT
    from poketcgsim.coaching.core import CONDITIONAL_C
    snapshot=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json');results=[]
    with TemporaryDirectory(prefix='cloud-run-compat-') as directory:
        root=Path(directory)
        with patch('poketcgsim.coaching.service.EXPOSURE_PATH',root/'no-exposure.ptcgcoach.sqlite3'):
            for index,family in enumerate(FAMILIES):
                opponent='lucario' if family=='water' else 'water'
                version=(CURRENT,CONDITIONAL_C)[index%2]
                match=ManualMatch(snapshot,(family,opponent),6044442+index,policy=version)
                source_path=root/f'{family}.ptcgteach.sqlite3'
                match.start_teaching(source_path,(0,1),consent=True)
                for _ in range(24):
                    if match.needs_handoff:match.acknowledge()
                    view=match.view()
                    if view['phase']=='finished':break
                    match.submit(0,view['generation'])
                source=TeachingStore(source_path);rows=source.rows()
                source.review(rows[0]['decision_id'],'self_review','unreviewed')
                with source.connect() as db:
                    tables={name:db.execute('SELECT * FROM '+name+' ORDER BY rowid').fetchall()
                            for name in ('collection','decisions','reviews')}
                # Show the accepted reader can preserve a separate cloud consent scope
                # and truthful unmeasured web timing without changing existing source.
                metadata,consent=source.metadata()
                metadata['consent_scope']='cloud_capture_and_private_export'
                tables['collection']=[(tables['collection'][0][0],encoded(metadata),int(consent))]
                for position,row in enumerate(rows):
                    row['thinking_ms']=None;row['timing_scope']='unmeasured_web_boundary'
                    row['missing']=sorted(set(row['missing'])|{'individual_thinking_time'})
                    tables['decisions'][position]=(row['decision_id'],encoded(row),sha256(encoded(row).encode()).hexdigest())
                payload=encoded({'schema':'synthetic-wire-only-1','tables':tables}).encode()
                chunks=[base64.b64encode(payload[n:n+256*1024]).decode() for n in range(0,len(payload),256*1024)]
                wire=json.loads(json.dumps({'sha256':sha256(payload).hexdigest(),'chunks':chunks}))
                recovered=b''.join(base64.b64decode(c) for c in wire['chunks'])
                assert sha256(recovered).hexdigest()==wire['sha256']
                decoded=json.loads(recovered)['tables']
                target=root/f'{family}-restored.ptcgteach.sqlite3'
                store=TeachingStore.create(target,metadata)
                with store.connect() as db:
                    db.execute('DELETE FROM collection')
                    for name,count in (('collection',3),('decisions',3),('reviews',3)):
                        db.executemany('INSERT INTO '+name+' VALUES('+','.join('?' for _ in range(count))+')',decoded[name])
                verified=store.verify();target_before=target.read_bytes()
                audited=audit([target],permitted=True).summary
                assert audited['eligible_choices']==0 and not audited['data_gate']['passed']
                assert target.read_bytes()==target_before
                assert encoded(store.metadata()[0])==encoded(metadata)
                assert encoded(store.rows())==encoded(rows)
                assert [r['decision_id'] for r in store.rows()]==[r['decision_id'] for r in rows]
                # Signature comes from the existing read-only SQLite backup auditor.
                signature=snapshot_rows(target)[-1]
                with store.connect() as db:
                    db.execute('UPDATE collection SET consent=0')
                revoked=audit([target],permitted=True).summary
                assert revoked['eligible_choices']==0 and revoked['collection']['meaningful_choices']==0
                restored=ReplayHistory.from_document(json.loads(json.dumps(match.history.document())))
                assert state_hash(restored.current.state)==state_hash(match._state)
                results.append({'family':family,'AI_version_label_only':version,'fixture_seed':6044442+index,
                                'choices':verified['replayed'],'chunks':len(chunks),'wire_bytes':len(payload),
                                'cloud_consent_scope_readable':True,'web_timing_readable':True,'reviews_preserved':verified['reviews'],
                                'revocation_excludes_collection':True,'no_learning_grant_no_eligibility':True,
                                'SQLite_integrity_and_action_replay':True,'Replay_roundtrip':True,
                                'logical_signature':signature})
    report={'schema':'s14-cloud-run-compat-probe-1','platform':'Windows','Linux_Cloud_Run_Firestore_GCS_verified':False,
            'purpose':'local JSON/chunk/SQLite format feasibility only; not production materializer or fault/concurrency test',
            'fixtures':results,'human_records_collected':0,'training_executions':0,'strength_matches':0,
            'synthetic_choices':sum(r['choices'] for r in results),'Qt_loaded':False,
            'limitations':['No cloud resource or auth token created.','AI labels frozen; no AI quality/strength measurement.',
                           'Rebuilt SQLite page bytes need not equal source; logical contents/signatures are the compatibility target.',
                           'Cloud consent must be separately obtained in a future UI; reader acceptance is not user consent.',
                           'Linux source byte fingerprints and transactional publication remain acceptance gates.']}
    if write:Path(__file__).with_name('S14_CLOUD_RUN_COMPAT.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

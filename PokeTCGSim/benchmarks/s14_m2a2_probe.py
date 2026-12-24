"""Small temporary local capacity/SQLite-backup probe, never a strength study."""
from contextlib import redirect_stdout
import gzip
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic


def main(write=False):
    if sys.platform=='win32':
        import ctypes
        from ctypes import wintypes
        current=ctypes.windll.kernel32.GetCurrentProcess;current.restype=wintypes.HANDLE
        priority=ctypes.windll.kernel32.SetPriorityClass;priority.argtypes=(wintypes.HANDLE,wintypes.DWORD)
        assert priority(current(),0x4000)
    from poketcgsim.server.service import PlayService,ALLOWED_AI
    from poketcgsim.server.store import SQLiteStore
    from poketcgsim.server.common import encoded
    from poketcgsim.teaching.records import TeachingStore
    sizes=[];start=monotonic()
    with TemporaryDirectory(prefix='ptcg-m2a2-probe-') as directory:
        root=Path(directory);store=SQLiteStore(root/'fixture.ptcgplay.sqlite3')
        service=PlayService(store,seed_factory=lambda:6044642)
        game=service.create('fixture',dict(request_id='a'*32,own_version='lucario-v2.1',opponent_version='water-v1.0',
                                          ai=ALLOWED_AI[0],first=0,capture=True,capture_consent=True))
        rows=[]
        for i in range(48):
            payload={'request_id':f'{i+1:032x}','revision':game['revision']}
            if game['can_advance_AI']:game=service.move('fixture',game['game_id'],payload,AI=True)
            else:
                legal=service.actions('fixture',game['game_id'],game['revision'])['actions']
                if not legal:break
                game=service.move('fixture',game['game_id'],{**payload,'action_id':legal[0]['action_id']})
            _,document=store.load('fixture',game['game_id'])
            with store.connect() as db:
                raw_teacher=db.execute('SELECT teacher FROM events WHERE revision=?',(game['revision'],)).fetchone()[0]
            teacher=json.loads(raw_teacher) if raw_teacher else None
            rows.extend(teacher or [])
            raw=encoded({'document':document,'response':game,'teacher':teacher}).encode()
            sizes.append({'revision':game['revision'],'raw_bytes':len(raw),'gzip_bytes':len(gzip.compress(raw,compresslevel=6,mtime=0))})
        backup=SQLiteStore(root/'restored.ptcgplay.sqlite3')
        with store.connect() as source,backup.connect() as target:source.backup(target)
        restored=PlayService(backup)
        assert restored.get('fixture',game['game_id'])==game
        with backup.connect() as db:
            assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
            assert db.execute('SELECT count(*) FROM events').fetchone()[0]==len(sizes)+1
        _,document=backup.load('fixture',game['game_id'])
        teaching=TeachingStore.create(root/'restored.ptcgteach.sqlite3',document['teacher_metadata'])
        teaching.append(rows);assert teaching.verify()['replayed']==len(rows)
        record={'boundaries':len(sizes),'raw_bytes_sum':sum(r['raw_bytes'] for r in sizes),
                'gzip_bytes_sum':sum(r['gzip_bytes'] for r in sizes),'max_raw_bytes':max(r['raw_bytes'] for r in sizes),
                'max_gzip_bytes':max(r['gzip_bytes'] for r in sizes),'sample_points':[r for r in sizes if r['revision'] in (1,8,16,32,len(sizes))],
                'SQLite_backup_restore_GET_equal':True,'SQLite_integrity':True,'teacher_choices_replayed':len(rows)}
    import s14_m2a_http_probe
    stream=io.StringIO()
    with redirect_stdout(stream):s14_m2a_http_probe.main(False)
    result={'schema':'s14-m2a2-local-probe-1','platform':sys.platform,'fixture_seed':6044642,'capacity':record,
            'elapsed_seconds':round(monotonic()-start,3),'HTTP_restart_regression':json.loads(stream.getvalue()),
            'all_fixtures_deleted':True,'real_human_records':0,'training_executions':0,'strength_evaluations':0,
            'Linux_or_real_cloud_tested':False,'not_representative_game_size':'One scripted first-legal trace, at most 48 boundaries; extrapolation is an assumption, not full-game measurement.'}
    if write:Path(__file__).with_name('S14_M2_A2_LOCAL_PROBE.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))


if __name__=='__main__':main('--write' in sys.argv)

"""Loopback-only temporary fixture; no real Access/GCP credentials or resources."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time


def child(directory,port):
    import uvicorn
    from poketcgsim.server.app import create_app
    from poketcgsim.server.auth import AccessConfig,AccessVerifier
    from poketcgsim.server.store import SQLiteStore
    root=Path(directory)
    config=AccessConfig('https://fixture.cloudflareaccess.com','fixture-audience',
                        ('fixture@example.invalid',),'https://fixture.example.invalid')
    app=create_app(SQLiteStore(root/'fixture.ptcgplay.sqlite3'),
                   AccessVerifier(config,lambda:json.loads((root/'jwks.json').read_text())),seed_factory=lambda:6044543)
    uvicorn.run(app,host='127.0.0.1',port=port,workers=1,access_log=False,log_level='error',proxy_headers=False)


def main(write=False):
    import httpx
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from poketcgsim.agents.versions import CURRENT
    from poketcgsim.server.store import SQLiteStore
    with TemporaryDirectory(prefix='s14-m2a-http-') as directory:
        root=Path(directory);key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        jwk={**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())),'kid':'fixture','alg':'RS256','use':'sig'}
        (root/'jwks.json').write_text(json.dumps([jwk]),encoding='utf-8')
        now=int(time.time())
        token=jwt.encode({'iss':'https://fixture.cloudflareaccess.com','aud':['fixture-audience'],
                          'iat':now,'exp':now+300,'sub':'fixture','email':'fixture@example.invalid'},key,
                         algorithm='RS256',headers={'kid':'fixture'})
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        flags=(subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS) if sys.platform=='win32' else 0
        process=None
        def start():
            proc=subprocess.Popen([sys.executable,__file__,'--child',directory,str(port)],
                                  creationflags=flags,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=os.environ.copy())
            try:
                for _ in range(100):
                    if proc.poll() is not None:raise RuntimeError('fixture server stopped')
                    try:
                        if httpx.get(f'http://127.0.0.1:{port}/healthz',timeout=.2,trust_env=False).status_code==200:return proc
                    except httpx.HTTPError:pass
                    time.sleep(.05)
                raise RuntimeError('fixture server startup timeout')
            except BaseException:proc.kill();proc.wait(timeout=5);raise
        try:
            process=start()
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',headers={'Authorization':'Bearer '+token},trust_env=False,timeout=10) as client:
                base='/api/play/v1/games'
                assert client.get('/api/play/v1/catalog',headers={'Authorization':''}).status_code==401
                created=client.post(base,json={'request_id':'a'*32,'own_version':'lucario-v2.1','opponent_version':'water-v1.0',
                                              'ai':CURRENT,'first':0,'capture':True,'capture_consent':True})
                assert created.status_code==200,created.status_code
                game=created.json();url=base+'/'+game['game_id']
                actions=client.get(url+'/actions?revision=0').json()
                payload={'request_id':'b'*32,'revision':0,'action_id':actions['actions'][0]['action_id']}
                moved=client.post(url+'/actions',json=payload);assert moved.status_code==200
                expected=moved.json();assert expected['revision']==1 and expected['teaching']['saved_choices']==1
            process.kill();process.wait(timeout=5);process=None
            process=start()
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',headers={'Authorization':'Bearer '+token},trust_env=False,timeout=10) as client:
                assert client.get(url).json()==expected
                assert client.post(url+'/actions',json=payload).json()==expected
            process.kill();process.wait(timeout=5);process=None
            with SQLiteStore(root/'fixture.ptcgplay.sqlite3').connect() as db:
                assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
                assert db.execute('SELECT count(*) FROM games').fetchone()[0]==1
                assert db.execute('SELECT count(*) FROM requests').fetchone()[0]==2
                assert db.execute('SELECT count(*) FROM events WHERE teacher IS NOT NULL').fetchone()[0]==1
        finally:
            if process is not None:process.kill();process.wait(timeout=5)
    report={'schema':'s14-m2a-http-probe-1','platform':sys.platform,'transport':'real loopback HTTP, uvicorn subprocess',
            'fixture_seed':6044543,'signed_fixture_JWT':True,'unauthorized_401':True,'legal_step':True,
            'process_kill_after_ack':True,'restart_get_equal':True,'retry_exact_once':True,'SQLite_integrity':True,
            'teacher_events':1,'fixture_deleted':True,'real_human_records':0,'training_executions':0,'strength_matches':0,
            'cloud_IAM_or_resources_tested':False}
    if write:Path(__file__).with_name('S14_M2_A_HTTP_PROBE.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':
    if '--child' in sys.argv:child(sys.argv[2],int(sys.argv[3]))
    else:main('--write' in sys.argv)

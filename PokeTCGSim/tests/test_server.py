"""Optional server API contract. All identities/data/keys are temporary fixtures."""
import copy
from contextlib import closing
import json
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

try:
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from fastapi.testclient import TestClient
except ImportError as error:
    raise unittest.SkipTest('Install isolated server-requirements.lock for API tests') from error

from poketcgsim.server.app import create_app
from poketcgsim.server.auth import AccessConfig,AccessVerifier
from poketcgsim.server.common import APIError,digest
from poketcgsim.server.service import ALLOWED_AI,PlayService
from poketcgsim.server.store import SQLiteStore
from poketcgsim.server.cloud_store import CloudStore

CONFIG=AccessConfig('https://example-team.cloudflareaccess.com','fixture-audience',
                    ('one@example.invalid','two@example.invalid'),'https://lab.example.invalid')
BASE='/api/play/v1/games'


class ServerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cls.jwk={**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.key.public_key())),'kid':'fixture','use':'sig','alg':'RS256'}

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'fixture.ptcgplay.sqlite3'
        self.store=SQLiteStore(self.path)
        self.verifier=AccessVerifier(CONFIG,lambda:[self.jwk])
        self.app=create_app(self.store,self.verifier,seed_factory=lambda:6044542)
        self.client=TestClient(self.app);self.addCleanup(self.client.close)
        self.headers={'Authorization':'Bearer '+self.token()}
        self.owner=self.verifier.verify(self.headers['Authorization'])

    def token(self,**updates):
        claims={'iss':CONFIG.issuer,'aud':[CONFIG.audience],'iat':int(time.time()),'exp':int(time.time())+300,
                'sub':'fixture-one','email':CONFIG.emails[0]};claims.update(updates)
        return jwt.encode(claims,self.key,algorithm='RS256',headers={'kid':'fixture'})

    def payload(self,**updates):
        value={'request_id':'a'*32,'own_version':'lucario-v2.1','opponent_version':'water-v1.0',
               'ai':ALLOWED_AI[0],'first':0,'capture':True,'capture_consent':True}
        value.update(updates);return value

    def create(self,**updates):
        response=self.client.post(BASE,json=self.payload(**updates),headers=self.headers)
        self.assertEqual(response.status_code,200,response.text);return response.json()

    def actions(self,game):
        return self.client.get(BASE+'/'+game['game_id']+'/actions',params={'revision':game['revision']},headers=self.headers).json()

    def move(self,game,request_id='b'*32):
        payload={'request_id':request_id,'revision':game['revision'],'action_id':self.actions(game)['actions'][0]['action_id']}
        response=self.client.post(BASE+'/'+game['game_id']+'/actions',json=payload,headers=self.headers)
        self.assertEqual(response.status_code,200,response.text);return response.json(),payload

    def test_http_step_reload_retry_and_teacher_atomicity(self):
        game=self.create();updated,payload=self.move(game)
        self.assertEqual((updated['revision'],updated['teaching']['saved_choices']),(1,1))
        with TestClient(create_app(SQLiteStore(self.path),AccessVerifier(CONFIG,lambda:[self.jwk]))) as restarted:
            url=BASE+'/'+game['game_id']
            self.assertEqual(restarted.get(url,headers=self.headers).json(),updated)
            self.assertEqual(restarted.post(url+'/actions',json=payload,headers=self.headers).json(),updated)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM requests').fetchone()[0],2)
            self.assertEqual(db.execute('SELECT count(*) FROM events').fetchone()[0],2)
            rows=json.loads(db.execute('SELECT teacher FROM events WHERE revision=1').fetchone()[0])
            self.assertEqual(len(rows),1);self.assertEqual(rows[0]['timing_scope'],'unmeasured_web_boundary')
            self.assertEqual(rows[0]['actor'],0)
        from poketcgsim.teaching.records import TeachingStore
        from poketcgsim.imitation.data import audit
        _,document=self.store.load(self.owner,game['game_id'])
        target=Path(self.temp.name)/'compat.ptcgteach.sqlite3'
        teaching=TeachingStore.create(target,document['teacher_metadata']);teaching.append(rows)
        self.assertEqual(teaching.verify()['replayed'],1)
        self.assertFalse(audit([target],permitted=True).summary['data_gate']['passed'])

    def test_signed_jwt_claims_and_member_boundaries(self):
        for changes in ({'exp':int(time.time())-1},{'iat':int(time.time())+300},{'iss':'https://wrong.invalid'},
                        {'aud':['wrong']},{'aud':CONFIG.audience},{'email':'stranger@example.invalid'},
                        {'sub':''},{'exp':str(int(time.time())+300)}):
            response=self.client.get('/api/play/v1/catalog',headers={'Authorization':'Bearer '+self.token(**changes)})
            self.assertEqual(response.status_code,401,changes)
        for header in ('',self.headers['Authorization']+'x','Bearer '+jwt.encode({'sub':'x'},'fixture'*8,algorithm='HS256')):
            self.assertEqual(self.client.get('/api/play/v1/catalog',headers={'Authorization':header}).status_code,401)
        self.assertEqual(self.client.get('/api/play/v1/catalog',headers={'Authorization':'Bearer '+self.token(email=CONFIG.emails[1],sub='two')}).status_code,200)
        self.verifier.keys=[];self.verifier.expires=0;self.verifier.last_fetch=-float('inf');self.verifier.fetch_keys=lambda:[self.jwk,self.jwk]
        self.assertEqual(self.client.get('/api/play/v1/catalog',headers=self.headers).status_code,401)

    def test_owner_separation_all_routes(self):
        game=self.create();url=BASE+'/'+game['game_id']
        headers={'Authorization':'Bearer '+self.token(email=CONFIG.emails[1],sub='two')}
        self.assertEqual(self.client.get(url,headers=headers).status_code,404)
        self.assertEqual(self.client.get(url+'/actions?revision=0',headers=headers).status_code,404)
        for path,payload in (('/advance',{'request_id':'b'*32,'revision':0}),
                             ('/capture/revoke',{'request_id':'c'*32,'revision':0}),
                             ('/actions',{'request_id':'d'*32,'revision':0,'action_id':'0'*64})):
            self.assertEqual(self.client.post(url+path,json=payload,headers=headers).status_code,404)

    def test_illegal_stale_and_idempotency_conflicts(self):
        game=self.create();url=BASE+'/'+game['game_id']
        self.assertEqual(self.client.post(BASE,json=self.payload(),headers=self.headers).json(),game)
        self.assertEqual(self.client.post(BASE,json=self.payload(first=1),headers=self.headers).status_code,409)
        self.assertEqual(self.client.post(url+'/actions',json={'request_id':'b'*32,'revision':0,'action_id':'0'*64},headers=self.headers).status_code,422)
        self.assertEqual(self.client.post(url+'/advance',json={'request_id':'b'*32,'revision':0},headers=self.headers).status_code,409)
        updated,payload=self.move(game)
        self.assertEqual(self.client.get(url+'/actions?revision=0',headers=self.headers).status_code,409)
        self.assertEqual(self.client.post(url+'/actions',json={**payload,'request_id':'c'*32},headers=self.headers).status_code,409)
        self.assertEqual(self.client.post(url+'/actions',json={**payload,'revision':1},headers=self.headers).status_code,409)
        self.assertEqual(self.client.get(url,headers=self.headers).json(),updated)

    def test_input_and_origin_limits(self):
        for headers,body,status in (({**self.headers,'Content-Type':'text/plain'},'{}',415),
                                    (self.headers,'{"request_id":"a","request_id":"b"}',422),
                                    (self.headers,'x'*8193,413)):
            self.assertEqual(self.client.post(BASE,content=body,headers={**{'Content-Type':'application/json'},**headers}).status_code,status)
        for extra in ({'Origin':'https://evil.invalid'},{'Sec-Fetch-Site':'cross-site'}):
            self.assertEqual(self.client.get('/api/play/v1/catalog',headers={**self.headers,**extra}).status_code,403)
        self.assertEqual(self.client.post(BASE,json=self.payload(owner='arbitrary'),headers=self.headers).status_code,422)
        self.assertEqual(self.client.post(BASE,json=self.payload(capture_consent=False),headers=self.headers).status_code,422)
        self.assertEqual(self.client.get('/healthz').status_code,200)

    def test_capture_revoke_and_private_view(self):
        game=self.create();url=BASE+'/'+game['game_id']
        revoked=self.client.post(url+'/capture/revoke',json={'request_id':'e'*32,'revision':0},headers=self.headers).json()
        self.assertFalse(revoked['teaching']['enabled']);updated,_=self.move(revoked)
        self.assertEqual(updated['teaching']['saved_choices'],0)
        self.assertFalse({'history','release','seed','ai_seed','teacher_metadata','families'}&set(updated))
        self.assertNotIn('actions',updated['observation'])
        self.assertEqual(self.client.get(url,headers=self.headers).headers['cache-control'],'private, no-store')
        _,document=self.store.load(self.owner,game['game_id'])
        expected=copy.deepcopy(document['history'])
        self.assertNotEqual(expected,updated['observation'])

    def test_sqlite_failure_rolls_back_game_receipt_and_teacher(self):
        game=self.create()
        with self.store.connect() as db:
            db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'fixture'); END");db.commit()
        actions=self.actions(game)
        response=self.client.post(BASE+'/'+game['game_id']+'/actions',json={'request_id':'b'*32,'revision':0,'action_id':actions['actions'][0]['action_id']},headers=self.headers)
        self.assertEqual(response.status_code,503)
        self.assertEqual(self.client.get(BASE+'/'+game['game_id'],headers=self.headers).json(),game)
        with self.store.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM requests').fetchone()[0],1)

    def test_concurrent_compare_and_swap(self):
        game=self.create();action=self.actions(game)['actions'][0]['action_id']
        def move(identifier):
            try:return self.app.state.play.move(self.owner,game['game_id'],{'request_id':identifier*32,'revision':0,'action_id':action})['revision']
            except APIError as error:return error.status
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(move,['b','c']))
        self.assertEqual(sorted(results),[1,409])
        with self.store.connect() as db:self.assertEqual(db.execute('SELECT count(*) FROM events WHERE teacher IS NOT NULL').fetchone()[0],1)

    def test_release_guard_and_unrelated_database(self):
        game=self.create();service=PlayService(self.store);service.release={'different':'release'}
        with self.assertRaises(APIError) as error:service.get(self.owner,game['game_id'])
        self.assertEqual(error.exception.code,'saved_release_mismatch')
        other=Path(self.temp.name)/'unrelated.ptcgplay.sqlite3'
        with closing(sqlite3.connect(other)) as db:db.execute('CREATE TABLE old_data(id)');db.commit()
        before=other.read_bytes()
        with self.assertRaises(APIError):SQLiteStore(other)
        self.assertEqual(other.read_bytes(),before)

    def test_versions_mirror_ai_and_family_are_preserved(self):
        for index,ai in enumerate(ALLOWED_AI):
            game=self.create(request_id=str(index+1)*32,own_version='lucario-v2.2',opponent_version='lucario-v2.2',ai=ai,first=1,capture=False,capture_consent=False)
            url=BASE+'/'+game['game_id'];steps=0
            # Setup passes between players; only explicit advance requests execute AI.
            while not game['can_advance_AI'] and steps<8:
                game,_=self.move(game,request_id=f'{index+10+steps:032x}');steps+=1
            self.assertTrue(game['can_advance_AI'])
            response=self.client.post(url+'/advance',json={'request_id':f'{index+100:032x}','revision':game['revision']},headers=self.headers)
            self.assertEqual(response.status_code,200,response.text)
            after=response.json();self.assertEqual(after['revision'],game['revision']+1)
            self.assertEqual(after['AI_version'],ai);self.assertEqual(after['teaching']['saved_choices'],0)
            self.assertEqual([d['version_id'] for d in after['decks']],['lucario-v2.2']*2)


class FakeSnapshot:
    def __init__(self,value):self.value=copy.deepcopy(value);self.exists=value is not None
    def to_dict(self):return copy.deepcopy(self.value)


class FakeReference:
    def __init__(self,data,path=''):self.data,self.path=data,path
    def collection(self,key):return FakeReference(self.data,self.path+'/'+key)
    def document(self,key):return FakeReference(self.data,self.path+'/'+key)
    def get(self,**options):return FakeSnapshot(self.data.get(self.path))


class FakeTransaction:
    def __init__(self):self.pending=[]
    def set(self,reference,value):self.pending.append((reference.path,copy.deepcopy(value)))


class FakeBucket:
    def __init__(self):self.objects={};self.fail=False
    def blob(self,name):
        bucket=self
        class Blob:
            def upload_from_string(self,content,**options):
                if bucket.fail:raise OSError('fixture storage outage')
                assert options['if_generation_match']==0 and name not in bucket.objects
                bucket.objects[name]=content
            def download_as_bytes(self,**options):return bucket.objects[name]
        return Blob()


class CloudPublicationCase(unittest.TestCase):
    def setUp(self):
        self.data={};self.bucket=FakeBucket();self.retry=False;self.fail=False;self.after=False
        def atomic(callback):
            if self.retry:callback(FakeTransaction()) # discarded aborted attempt
            transaction=FakeTransaction();result=callback(transaction)
            if self.fail:raise OSError('fixture before commit')
            self.data.update(transaction.pending)
            if self.after:raise OSError('fixture lost response after commit')
            return result
        self.store=CloudStore(FakeReference(self.data),self.bucket,'fixture',atomic)

    def commit(self,request='a',expected=None,revision=0,teacher=None):
        return self.store.commit('owner',request,request,'game',expected,{'revision':revision},{'revision':revision},teacher)

    def test_retry_atomic_publication_duplicate_and_owner(self):
        self.retry=True;self.assertEqual(self.commit(),{'revision':0})
        self.assertEqual(len(self.data),3);self.assertEqual(self.commit(),{'revision':0})
        self.assertEqual(len(self.data),3) # orphan candidate remains private/unpublished
        self.assertEqual(self.store.load('owner','game'),(0,{'revision':0}))
        with self.assertRaises(APIError):self.store.load('other','game')
        self.assertEqual(self.commit('b',0,1,[{'fixture':'teacher'}]),{'revision':1})
        with self.assertRaises(APIError):self.commit('c',0,1)
        self.assertEqual(self.store.load('owner','game')[0],1)

    def test_before_after_commit_outage_and_hash(self):
        self.bucket.fail=True
        with self.assertRaises(OSError):self.commit()
        self.assertFalse(self.data)
        self.bucket.fail=False;self.fail=True
        with self.assertRaises(OSError):self.commit()
        self.assertFalse(self.data)
        self.fail=False;self.after=True
        with self.assertRaises(OSError):self.commit()
        self.after=False
        self.assertEqual(self.store.receipt('owner','a','a'),{'revision':0})
        self.assertEqual(self.commit(),{'revision':0})
        reference=self.data[self.store.game('game').path];self.bucket.objects[reference['blob']]=b'{}'
        with self.assertRaises(APIError):self.store.load('owner','game')


if __name__=='__main__':unittest.main()

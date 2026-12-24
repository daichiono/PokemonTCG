"""Persisted ceiling/failure tests. Temporary counters only, no cloud calls."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime,timezone
from hashlib import sha256
from threading import Lock
import unittest

try:
    import test_server as fixtures
except ImportError as error:raise unittest.SkipTest('Optional API dependencies required') from error
from poketcgsim.server.budget import FirestoreBudget,POLICY,empty_control
from poketcgsim.server.cloud_store import CloudStore
from poketcgsim.server.common import APIError
from poketcgsim.server.app import create_app


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.data={};self.lock=Lock();self.now=datetime(2026,12,24,tzinfo=timezone.utc)
        def atomic(callback):
            with self.lock:
                transaction=fixtures.FakeTransaction();result=callback(transaction)
                self.data.update(transaction.pending);return result
        self.atomic=atomic;self.db=fixtures.FakeReference(self.data)
        self.budget=FirestoreBudget(self.db,atomic,lambda:self.now)
        state=empty_control();state['enabled']=True;state['inventory_verified_empty']=True
        self.data[self.budget.root.path]=state

    def state(self):return deepcopy(self.data[self.budget.root.path])

    def test_missing_disabled_or_changed_control_fails_closed(self):
        valid=self.state()
        for bad in (None,empty_control(),{**valid,'policy_hash':'wrong'},{**valid,'primary_bytes':-1}):
            if bad is None:self.data.pop(self.budget.root.path,None)
            else:self.data[self.budget.root.path]=bad
            with self.assertRaises(APIError):self.budget.admit_request()

    def test_6000_requests_boundary_and_fresh_instance_retains_count(self):
        for _ in range(6000):
            token=self.budget.admit_request();self.budget.settle_request(token,0)
        restarted=FirestoreBudget(self.db,self.atomic,lambda:self.now)
        with self.assertRaises(APIError) as error:restarted.admit_request()
        self.assertEqual(error.exception.status,429)
        self.assertEqual(self.state()['months']['2026-12']['requests'],6000)

    def test_ambiguous_requests_keep_time_reservation_settlement_once(self):
        tokens=[self.budget.admit_request() for _ in range(500)]
        with self.assertRaises(APIError):self.budget.admit_request()
        for token in tokens[:2]:
            self.budget.settle_request(token,0);self.budget.settle_request(token,0)
        self.assertEqual(self.state()['months']['2026-12']['execution_ms'],30000000-118000)
        self.budget.admit_request()

    def test_month_rollover_does_not_clear_storage_or_original_lease(self):
        token=self.budget.admit_request();self.budget.reserve_object(123)
        self.now=datetime(2027,1,1,tzinfo=timezone.utc);self.budget.admit_request()
        self.budget.settle_request(token,10)
        state=self.state();self.assertEqual(state['primary_bytes'],123)
        self.assertEqual(state['months']['2027-01']['execution_ms'],60000)
        self.assertEqual(state['months']['2026-12']['execution_ms'],1010)
        self.now=datetime(2026,12,31,tzinfo=timezone.utc)
        with self.assertRaises(APIError):self.budget.admit_request()

    def test_ten_game_limit_and_duplicate_create_reservations(self):
        for index in range(10):self.budget.reserve_object(10,new_game=True,request_key=str(index),payload_hash='same')
        with self.assertRaises(APIError):self.budget.reserve_object(10,new_game=True,request_key='eleven',payload_hash='same')
        self.budget.reserve_object(10,new_game=True,request_key='0',payload_hash='same')
        self.assertEqual(self.state()['months']['2026-12']['games'],10)
        self.assertEqual(self.state()['primary_bytes'],110)
        with self.assertRaises(APIError):self.budget.reserve_object(10,new_game=True,request_key='0',payload_hash='different')
        self.assertEqual(self.state()['primary_bytes'],110)
        self.now=datetime(2027,1,1,tzinfo=timezone.utc)
        with self.assertRaises(APIError):self.budget.reserve_object(10,new_game=True,request_key='0',payload_hash='same')

    def test_primary_capacity_exact_boundary_persists_across_namespaces(self):
        self.budget.reserve_object(POLICY['primary_bytes'])
        other=FirestoreBudget(self.db,self.atomic,lambda:self.now)
        with self.assertRaises(APIError) as error:other.reserve_object(1)
        self.assertEqual(error.exception.status,507)
        self.assertEqual(self.state()['primary_bytes'],POLICY['primary_bytes'])
        self.now=datetime(2027,1,1,tzinfo=timezone.utc)
        with self.assertRaises(APIError):other.reserve_object(1)

    def test_backup_has_separate_ceiling_and_failed_upload_is_not_refunded(self):
        bucket=fixtures.FakeBucket();bucket.fail=True
        with self.assertRaises(OSError):self.budget.upload(bucket,'fixture',b'failed')
        self.assertEqual(self.state()['backup_bytes'],6);self.assertEqual(self.state()['primary_bytes'],0)
        self.budget.reserve_object(POLICY['backup_bytes']-6,kind='backup')
        with self.assertRaises(APIError):self.budget.upload(bucket,'another',b'x')

    def test_concurrent_final_game_slot_is_not_oversubscribed(self):
        for index in range(9):self.budget.reserve_object(0,new_game=True,request_key=str(index),payload_hash='fixture')
        def reserve(key):
            try:self.budget.reserve_object(1,new_game=True,request_key=key,payload_hash='fixture');return 200
            except APIError as error:return error.status
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(reserve,('a','b')))
        self.assertEqual(sorted(results),[200,429]);self.assertEqual(self.state()['primary_bytes'],1)

    def test_cloud_store_limit_before_any_object_upload(self):
        bucket=fixtures.FakeBucket();store=CloudStore(self.db,bucket,'fixture',self.atomic,budget=self.budget)
        self.budget.reserve_object(POLICY['primary_bytes'])
        with self.assertRaises(APIError):store.commit('owner','a','hash','a'*32,None,{'revision':0},{'revision':0},None)
        self.assertFalse(bucket.objects)
        self.assertFalse(any('/play_namespaces/' in key for key in self.data))

    def test_private_download_reserves_before_read_and_retries_consume(self):
        bucket=fixtures.FakeBucket();bucket.objects['private']=b'fixture'
        reference={'blob':'private','bytes':7,'hash':sha256(b'fixture').hexdigest()}
        self.assertEqual(self.budget.download(bucket,reference),b'fixture')
        self.assertEqual(self.budget.download(bucket,reference),b'fixture')
        state=self.state();state['months']['2026-12']['download_bytes']=POLICY['download_bytes_month']
        self.data[self.budget.root.path]=state
        with self.assertRaises(APIError):self.budget.download(bucket,reference)

    def test_cloud_upload_failure_retains_reserved_bytes_and_retry_game_slot(self):
        bucket=fixtures.FakeBucket();bucket.fail=True
        store=CloudStore(self.db,bucket,'fixture',self.atomic,budget=self.budget)
        args=('owner','request','hash','a'*32,None,{'revision':0},{'revision':0},None)
        with self.assertRaises(OSError):store.commit(*args)
        used=self.state()['primary_bytes'];self.assertGreater(used,0)
        bucket.fail=False;expected=store.commit(*args)
        state=self.state();self.assertEqual(state['months']['2026-12']['games'],1)
        self.assertGreater(state['primary_bytes'],used)
        final_bytes=state['primary_bytes'];self.assertEqual(store.commit(*args),expected)
        self.assertEqual(self.state()['primary_bytes'],final_bytes)

    def test_HTTP_rejections_count_and_quota_blocks_before_auth_or_game_work(self):
        fixtures.ServerCase.setUpClass();case=fixtures.ServerCase();case.setUp()
        try:
            case.store.budget=self.budget
            self.assertEqual(case.client.get('/api/play/v1/catalog').status_code,401)
            self.assertEqual(self.state()['months']['2026-12']['requests'],1)
            state=self.state();state['months']['2026-12']['requests']=5999;self.data[self.budget.root.path]=state
            self.assertEqual(case.client.get('/api/play/v1/catalog',headers=case.headers).status_code,200)
            self.assertEqual(case.client.get('/api/play/v1/catalog',headers=case.headers).status_code,429)
            self.assertEqual(case.client.get('/healthz').status_code,200)
            self.assertEqual(self.state()['months']['2026-12']['requests'],6000)
        finally:case.doCleanups()

    def test_cloud_capacity_full_keeps_saved_state_and_owner_get_readable(self):
        fixtures.ServerCase.setUpClass();case=fixtures.ServerCase();case.setUp()
        bucket=fixtures.FakeBucket();store=CloudStore(self.db,bucket,'fixture',self.atomic,budget=self.budget)
        try:
            with fixtures.TestClient(create_app(store,case.verifier,seed_factory=lambda:6044742)) as client:
                response=client.post('/api/play/v1/games',json=case.payload(),headers=case.headers)
                self.assertEqual(response.status_code,200,response.text);game=response.json()
                url='/api/play/v1/games/'+game['game_id']
                legal=client.get(url+'/actions?revision=0',headers=case.headers).json()['actions']
                state=self.state();state['primary_bytes']=POLICY['primary_bytes'];self.data[self.budget.root.path]=state
                failed=client.post(url+'/actions',json={'request_id':'b'*32,'revision':0,'action_id':legal[0]['action_id']},headers=case.headers)
                self.assertEqual(failed.status_code,507,failed.text)
                self.assertEqual(client.get(url,headers=case.headers).json(),game)
                self.assertEqual(len(bucket.objects),1)
        finally:case.doCleanups()


if __name__=='__main__':unittest.main()

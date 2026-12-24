"""Local fault/restore/security contracts; no Google service requests."""
import copy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

try:
    from test_server import FakeReference,FakeTransaction,FakeBucket
    import test_server as fixtures
except ImportError as error:raise unittest.SkipTest('Optional API test dependencies required') from error
from poketcgsim.server.cloud_store import CloudStore
from poketcgsim.server.common import APIError,encoded
from poketcgsim.server.recovery import backup_document,restore_plan,validate_snapshot,orphan_report


class PublicationRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.data={};self.bucket=FakeBucket();self.fail=False;self.retry=False;self.after=False
        def atomic(callback):
            if self.retry:callback(FakeTransaction())
            transaction=FakeTransaction();result=callback(transaction)
            if self.fail:raise OSError('fixture before Firestore publication')
            self.data.update(transaction.pending)
            if self.after:raise OSError('fixture acknowledgement lost')
            return result
        self.store=CloudStore(FakeReference(self.data),self.bucket,'fixture',atomic)
        self.game='a'*32;self.owner='owner-hash-fixture'

    def commit(self,revision=0,request='request-0'):
        return self.store.commit(self.owner,request,request,self.game,None if revision==0 else revision-1,
                                 {'revision':revision,'fixture':'same content'*100},
                                 {'game_id':self.game,'revision':revision},[{'fixture':'teacher'}] if revision else None)

    def documents(self):
        prefix=self.store.root.path+'/'
        return {k[len(prefix):]:v for k,v in self.data.items()}

    def test_compressed_publication_and_legacy_plain_read(self):
        self.commit();ref=self.data[self.store.game(self.game).path]
        self.assertEqual(ref['encoding'],'gzip');self.assertEqual(ref['bytes'],len(self.bucket.objects[ref['blob']]))
        expected=self.store.unpack(ref)
        raw=encoded(expected).encode();name='fixture/candidates/'+'c'*32+'.json'
        self.bucket.objects[name]=raw
        self.assertEqual(self.store.unpack({'blob':name,'hash':sha256(raw).hexdigest()}),expected)
        self.assertLess(ref['bytes'],len(raw))

    def test_bounded_gzip_decode(self):
        data=gzip.compress(b' '*1025,mtime=0);name='fixture/candidates/'+'c'*32+'.json.gz';self.bucket.objects[name]=data
        with patch('poketcgsim.server.cloud_store.MAX_DOCUMENT',1024):
            with self.assertRaises(APIError):self.store.unpack({'blob':name,'hash':sha256(data).hexdigest(),'encoding':'gzip'})

    def test_upload_failure_and_unknown_outcome_leave_no_publication(self):
        self.bucket.fail=True
        with self.assertRaises(OSError):self.commit()
        self.assertFalse(self.data)
        self.bucket.fail=False;original=self.bucket.blob
        def uncertain(name):
            blob=original(name);upload=blob.upload_from_string
            def lost(*args,**kwargs):upload(*args,**kwargs);raise OSError('fixture upload succeeded but ACK lost')
            blob.upload_from_string=lost;return blob
        self.bucket.blob=uncertain
        with self.assertRaises(OSError):self.commit()
        self.assertFalse(self.data);self.assertEqual(len(self.bucket.objects),1)

    def test_duplicate_ten_times_callback_retries_and_stale(self):
        self.retry=True;expected=self.commit()
        for _ in range(10):self.assertEqual(self.commit(),expected)
        self.assertEqual(len(self.data),3)
        self.commit(1,'request-1')
        with self.assertRaises(APIError):self.commit(1,'stale-request')
        with self.assertRaises(APIError):self.store.receipt(self.owner,'request-0','different')
        self.assertEqual(self.store.load(self.owner,self.game)[0],1)

    def test_backup_restore_complete_graph_and_idempotency(self):
        self.commit();self.commit(1,'request-1')
        bundle=backup_document('fixture',self.documents(),self.bucket.objects,quiesced=True)
        recovered=restore_plan(bundle,'recovered',destination_empty=True)
        restored_data={'/play_namespaces/recovered/'+k:v for k,v in recovered['documents'].items()}
        bucket=FakeBucket();bucket.objects=recovered['objects']
        restored=CloudStore(FakeReference(restored_data),bucket,'recovered',lambda cb:None)
        self.assertEqual(restored.load(self.owner,self.game),self.store.load(self.owner,self.game))
        self.assertEqual(restored.receipt(self.owner,'request-1','request-1'),{'game_id':self.game,'revision':1})
        self.assertEqual(recovered['summary']['events'],2)
        with self.assertRaises(APIError):restored.load('other-owner',self.game)

    def test_backup_rejects_tampering_missing_objects_and_gaps(self):
        self.commit();self.commit(1,'request-1');documents=self.documents()
        for bad_objects in ({},{k:b'corrupt' for k in self.bucket.objects}):
            with self.assertRaises(APIError):backup_document('fixture',documents,bad_objects,quiesced=True)
        missing={k:v for k,v in documents.items() if not k.endswith('/events/0')}
        with self.assertRaises(APIError):backup_document('fixture',missing,self.bucket.objects,quiesced=True)
        bundle=backup_document('fixture',documents,self.bucket.objects,quiesced=True)
        bundle['payload']['namespace']='tampered'
        with self.assertRaises(APIError):restore_plan(bundle,'recover',destination_empty=True)

    def test_quiesce_empty_target_and_no_destructive_orphan_cleanup(self):
        self.commit();self.fail=True
        with self.assertRaises(OSError):self.commit(1,'request-1')
        with self.assertRaises(APIError):backup_document('fixture',self.documents(),self.bucket.objects)
        bundle=backup_document('fixture',self.documents(),self.bucket.objects,quiesced=True)
        with self.assertRaises(APIError):restore_plan(bundle,'fixture',destination_empty=True)
        with self.assertRaises(APIError):restore_plan(bundle,'recovered')
        before=copy.deepcopy(self.bucket.objects)
        report=orphan_report('fixture',self.documents(),[{'name':n,'generation':str(i),'bytes':len(v)} for i,(n,v) in enumerate(before.items())],quiesced=True)
        self.assertEqual({r['status'] for r in report},{'referenced_keep','unreferenced_hold'})
        self.assertTrue(all(not r['delete_authorized'] for r in report));self.assertEqual(before,self.bucket.objects)

    def test_failed_publication_then_retry_and_after_ack_loss(self):
        self.fail=True
        with self.assertRaises(OSError):self.commit()
        self.assertFalse(self.data)
        self.fail=False;self.after=True
        with self.assertRaises(OSError):self.commit()
        self.after=False;self.assertEqual(self.commit(),{'game_id':self.game,'revision':0})
        self.assertEqual(validate_snapshot('fixture',self.documents(),self.bucket.objects)['events'],1)


class DeploymentSecurityTests(unittest.TestCase):
    def test_cloud_startup_cannot_fall_back_to_ephemeral_sqlite(self):
        from poketcgsim.server.__main__ import configured_app
        env={'K_SERVICE':'fixture','PLAY_BACKEND':'sqlite-local','PLAY_ACCESS_ISSUER':'https://fixture.cloudflareaccess.com',
             'PLAY_ACCESS_AUDIENCE':'fixture','PLAY_ACCESS_ALLOWED_EMAILS':'fixture@example.invalid','PLAY_APP_ORIGIN':'https://fixture.example.invalid'}
        with patch.dict('os.environ',env,clear=True):
            with self.assertRaises(RuntimeError):configured_app()

    def test_service_id_header_alone_is_not_user_identity(self):
        # Reuse only fixture construction, not inherited tests or live keys.
        fixtures.ServerCase.setUpClass();case=fixtures.ServerCase();case.setUp()
        try:
            response=case.client.get('/api/play/v1/catalog',headers={'X-Serverless-Authorization':'Bearer service-fixture',
                'Cf-Access-Authenticated-User-Email':'one@example.invalid','X-Owner':'arbitrary'})
            self.assertEqual(response.status_code,401)
        finally:case.doCleanups()


if __name__=='__main__':unittest.main()

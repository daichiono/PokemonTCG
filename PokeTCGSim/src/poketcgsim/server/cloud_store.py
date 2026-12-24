"""Firestore publication + immutable GCS payloads. No resource-creation calls.

Clients use established Google SDKs. Local tests inject storage/transaction fakes;
real credentials, resources and IAM need separate user approval.
"""
from hashlib import sha256
import json
from uuid import uuid4

from .common import digest,encoded,require
from .store import MAX_DOCUMENT


class CloudStore:
    def __init__(self,db,bucket,namespace,atomic=None):
        self.db,self.bucket,self.namespace=db,bucket,namespace
        self.root=db.collection('play_namespaces').document(namespace)
        self.atomic=atomic or self._atomic

    def _atomic(self,callback):
        from google.cloud import firestore
        return firestore.transactional(callback)(self.db.transaction(max_attempts=3))

    def request(self,owner,request_id):
        return self.root.collection('requests').document(digest({'owner':owner,'request':request_id}))

    def game(self,identifier):return self.root.collection('games').document(identifier)

    def unpack(self,reference):
        content=self.bucket.blob(reference['blob']).download_as_bytes(timeout=5,retry=None)
        require(len(content)<=MAX_DOCUMENT and sha256(content).hexdigest()==reference['hash'],409,'stored_object_mismatch')
        return json.loads(content)

    def receipt(self,owner,request_id,payload_hash):
        saved=self.request(owner,request_id).get(timeout=5,retry=None)
        if saved.exists:
            value=saved.to_dict()
            require(value['owner']==owner and value['payload_hash']==payload_hash,409,'request_id_conflict')
            return self.unpack(value)['response']

    def load(self,owner,game_id):
        saved=self.game(game_id).get(timeout=5,retry=None)
        require(saved.exists and saved.to_dict()['owner']==owner,404,'game_not_found')
        reference=saved.to_dict();value=self.unpack(reference)
        return reference['revision'],value['document']

    def commit(self,owner,request_id,payload_hash,game_id,expected,document,response,teacher):
        require(document['revision']==(0 if expected is None else expected+1),409,'saved_revision_mismatch')
        content=encoded({'document':document,'response':response,'teacher':teacher}).encode()
        require(len(content)<=MAX_DOCUMENT,409,'saved_game_size_limit')
        name=f'{self.namespace}/candidates/{uuid4().hex}.json'
        self.bucket.blob(name).upload_from_string(content,content_type='application/json',if_generation_match=0,timeout=5,retry=None)
        reference={'blob':name,'hash':sha256(content).hexdigest(),'owner':owner,'revision':document['revision']}
        request_ref=self.request(owner,request_id);game_ref=self.game(game_id)

        def publish(transaction):
            previous=request_ref.get(transaction=transaction,timeout=5,retry=None)
            if previous.exists:
                value=previous.to_dict()
                require(value['owner']==owner and value['payload_hash']==payload_hash,409,'request_id_conflict')
                return value
            current=game_ref.get(transaction=transaction,timeout=5,retry=None)
            if expected is None:require(not current.exists,409,'game_exists')
            else:
                require(current.exists and current.to_dict()['owner']==owner,404,'game_not_found')
                require(current.to_dict()['revision']==expected,409,'revision_conflict')
            # No UUID generation, GCS I/O, engine mutation or teacher append in this callback.
            transaction.set(game_ref,reference)
            receipt={**reference,'payload_hash':payload_hash,'game_id':game_id}
            transaction.set(request_ref,receipt)
            transaction.set(game_ref.collection('events').document(str(document['revision'])),reference)
            return receipt

        published=self.atomic(publish)
        return response if published['blob']==name else self.unpack(published)['response']

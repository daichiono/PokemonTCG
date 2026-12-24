"""Persisted application ceilings. Missing/changed control state fails closed.

No initializer, deletion, billing, resource or quota-increase API is provided.
The approved empty control document must be provisioned separately by an operator.
"""
from datetime import datetime,timezone
from hashlib import sha256
from math import ceil
from uuid import uuid4

from .common import digest,require

GiB=2**30
POLICY={'schema':'s14-play-budget-1','requests_month':6000,'games_month':10,
        'execution_ms_month':30000000,'request_reserve_ms':60000,'settle_margin_ms':1000,
        'primary_bytes':6*GiB,'backup_bytes':8*GiB,'download_bytes_month':8*GiB,'commits_game':500}
CONTROL_ID='initial-10-v1'


def empty_control():
    return {'schema':POLICY['schema'],'policy_hash':digest(POLICY),'enabled':False,
            'inventory_verified_empty':False,'latest_month':'','months':{},'primary_bytes':0,'backup_bytes':0}


class FirestoreBudget:
    def __init__(self,db,atomic=None,clock=None):
        self.db=db;self.root=db.collection('play_controls').document(CONTROL_ID)
        self.atomic=atomic or self._atomic
        self.clock=clock or (lambda:datetime.now(timezone.utc))

    def _atomic(self,callback):
        from google.cloud import firestore
        return firestore.transactional(callback)(self.db.transaction(max_attempts=3))

    def read(self,transaction):
        saved=self.root.get(transaction=transaction,timeout=5,retry=None)
        require(saved.exists,503,'budget_not_initialized')
        state=saved.to_dict()
        require(state.get('schema')==POLICY['schema'] and state.get('policy_hash')==digest(POLICY),503,'budget_policy_mismatch')
        require(state.get('enabled') is True and state.get('inventory_verified_empty') is True,503,'budget_disabled')
        require(all(type(state.get(k)) is int and 0<=state[k]<=POLICY[k] for k in ('primary_bytes','backup_bytes')),503,'budget_state_invalid')
        return state

    def month(self,state):
        stamp=self.clock();require(stamp.tzinfo is not None,503,'budget_clock_invalid')
        month=stamp.astimezone(timezone.utc).strftime('%Y-%m')
        require(state['latest_month']<=month,503,'budget_clock_rollback')
        require(month in state['months'] or len(state['months'])<120,503,'budget_history_limit')
        counters=state['months'].setdefault(month,{'requests':0,'games':0,'execution_ms':0,'download_bytes':0})
        require(all(type(counters.get(k)) is int and counters[k]>=0 for k in ('requests','games','execution_ms','download_bytes')),503,'budget_state_invalid')
        state['latest_month']=month
        return month,counters

    def admit_request(self):
        token=uuid4().hex;lease=self.root.collection('leases').document(token)
        def reserve(transaction):
            state=self.read(transaction);month,counts=self.month(state)
            require(not lease.get(transaction=transaction,timeout=5,retry=None).exists,503,'budget_lease_collision')
            require(counts['requests']<POLICY['requests_month'],429,'monthly_request_limit')
            require(counts['execution_ms']+POLICY['request_reserve_ms']<=POLICY['execution_ms_month'],429,'monthly_execution_limit')
            counts['requests']+=1;counts['execution_ms']+=POLICY['request_reserve_ms']
            transaction.set(self.root,state)
            transaction.set(lease,{'month':month,'settled':False})
        self.atomic(reserve);return token

    def settle_request(self,token,elapsed_ms):
        require(type(elapsed_ms) in (int,float) and elapsed_ms>=0,503,'budget_time_invalid')
        lease=self.root.collection('leases').document(token)
        def settle(transaction):
            state=self.read(transaction);saved=lease.get(transaction=transaction,timeout=5,retry=None)
            require(saved.exists,503,'budget_lease_missing');entry=saved.to_dict()
            if entry['settled']:return
            charged=min(POLICY['request_reserve_ms'],ceil(elapsed_ms)+POLICY['settle_margin_ms'])
            state['months'][entry['month']]['execution_ms']-=POLICY['request_reserve_ms']-charged
            transaction.set(self.root,state);transaction.set(lease,{**entry,'settled':True,'charged_ms':charged})
        self.atomic(settle)

    def reserve_object(self,size,*,kind='primary',new_game=False,request_key=None,payload_hash=None):
        require(kind in ('primary','backup') and type(size) is int and size>=0,503,'budget_reservation_invalid')
        creation=self.root.collection('creations').document(request_key) if new_game and request_key else None
        require(not new_game or creation is not None,503,'budget_creation_key_required')
        def reserve(transaction):
            state=self.read(transaction);month,counts=self.month(state)
            old=creation.get(transaction=transaction,timeout=5,retry=None) if creation else None
            if old and old.exists:
                require(old.to_dict()['payload_hash']==payload_hash,409,'request_id_conflict')
                require(old.to_dict()['month']==month,409,'creation_reservation_expired')
            elif new_game:require(counts['games']<POLICY['games_month'],429,'monthly_game_limit')
            field=kind+'_bytes'
            require(state[field]+size<=POLICY[field],507,kind+'_storage_limit')
            state[field]+=size
            if new_game and not old.exists:
                counts['games']+=1;transaction.set(creation,{'month':month,'payload_hash':payload_hash})
            transaction.set(self.root,state)
        # Reservations are intentionally never refunded, including failed/unknown
        # uploads and orphan candidates. Cleanup needs separate reconciliation.
        self.atomic(reserve)

    def upload(self,bucket,name,content,*,kind='backup',content_type='application/octet-stream'):
        self.reserve_object(len(content),kind=kind)
        bucket.blob(name).upload_from_string(content,content_type=content_type,if_generation_match=0,timeout=5,retry=None)

    def download(self,bucket,reference):
        """Private operator download only. Reserve failed/repeated transfers too."""
        from .store import MAX_DOCUMENT
        size=reference['bytes']
        require(type(size) is int and 0<=size<=MAX_DOCUMENT,503,'download_chunk_size_invalid')
        def reserve(transaction):
            state=self.read(transaction);month,counts=self.month(state)
            require(counts['download_bytes']+size+1<=POLICY['download_bytes_month'],429,'monthly_download_limit')
            counts['download_bytes']+=size+1;transaction.set(self.root,state)
        self.atomic(reserve)
        content=bucket.blob(reference['blob']).download_as_bytes(start=0,end=size,timeout=5,retry=None)
        require(len(content)==size and sha256(content).hexdigest()==reference['hash'],409,'download_object_mismatch')
        return content

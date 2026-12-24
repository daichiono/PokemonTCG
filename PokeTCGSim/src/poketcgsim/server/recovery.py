"""Offline backup validation/restore plans. Never delete or contact cloud services.

An operator supplies a quiesced Firestore metadata snapshot and exact GCS bytes.
No private backup content is suitable for the API, public artifacts or Git.
"""
from base64 import b64decode,b64encode
from hashlib import sha256
import json
import re

from .cloud_store import CloudStore
from .common import require,encoded
from .store import MAX_DOCUMENT

SCHEMA='s14-play-backup-1'
NAMESPACE=re.compile(r'[a-z0-9-]{1,50}\Z')


def validate_namespace(value):
    require(isinstance(value,str) and bool(NAMESPACE.fullmatch(value)),422,'invalid_namespace')


class MemoryBucket:
    def __init__(self,objects):self.objects=objects
    def blob(self,name):
        objects=self.objects
        class Blob:
            def download_as_bytes(self,**options):return objects[name]
        return Blob()


def validate_snapshot(namespace,documents,objects):
    """Validate complete published graph; objects may also contain safe orphans."""
    validate_namespace(namespace);require(isinstance(documents,dict) and isinstance(objects,dict),422,'invalid_backup')
    reader=object.__new__(CloudStore);reader.bucket=MemoryBucket(objects)
    games={};events={};receipts={};referenced=set()
    for path,reference in documents.items():
        require(isinstance(path,str) and bool(re.fullmatch(r'games/[a-f0-9]{32}(?:/events/(?:0|[1-9][0-9]*))?|requests/[a-f0-9]{64}',path)),422,'invalid_document_path')
        require(isinstance(reference,dict) and isinstance(reference.get('blob'),str)
                and reference['blob'].startswith(namespace+'/candidates/')
                and bool(re.fullmatch(r'[a-f0-9]{32}\.json(?:\.gz)?',reference['blob'].split('/')[-1]))
                and reference['blob'].count('/')==2,422,'invalid_blob_path')
        require(reference['blob'] in objects,409,'backup_object_missing')
        payload=reader.unpack(reference);referenced.add(reference['blob'])
        require(type(reference.get('revision')) is int and reference['revision']>=0
                and isinstance(reference.get('owner'),str) and reference['owner'],409,'invalid_reference')
        revision=reference['revision']
        require(payload['document']['revision']==revision and payload['response']['revision']==revision,409,'backup_revision_mismatch')
        parts=path.split('/')
        if parts[0]=='games':
            if len(parts)==2:games[parts[1]]=reference
            else:
                require(int(parts[3])==revision,409,'backup_event_mismatch')
                events[(parts[1],revision)]=reference
        else:
            require(isinstance(reference.get('game_id'),str) and isinstance(reference.get('payload_hash'),str),409,'backup_receipt_mismatch')
            receipts[path]=reference
    require(bool(games) or not documents,409,'backup_missing_games')
    event_receipts={}
    for reference in receipts.values():
        key=(reference['game_id'],reference['revision'])
        require(key not in event_receipts,409,'backup_duplicate_receipt')
        event_receipts[key]=reference
    for game,head in games.items():
        for revision in range(head['revision']+1):
            key=(game,revision);require(key in events and key in event_receipts,409,'backup_history_gap')
            event,receipt=events[key],event_receipts[key]
            require(all(event[k]==receipt[k] for k in ('blob','hash','owner','revision'))
                    and event['owner']==head['owner'],409,'backup_publication_mismatch')
        last=events[(game,head['revision'])]
        require(all(head[k]==last[k] for k in ('blob','hash','owner','revision')),409,'backup_head_mismatch')
    require(len(events)==len(receipts)==sum(h['revision']+1 for h in games.values()),409,'backup_dangling_event')
    return {'games':len(games),'events':len(events),'receipts':len(receipts),
            'referenced_objects':sorted(referenced),'unreferenced_objects':sorted(set(objects)-referenced),
            'published_bytes':sum(len(objects[n]) for n in referenced)}


def backup_document(namespace,documents,objects,*,quiesced=False):
    require(quiesced is True,409,'quiesced_snapshot_required')
    summary=validate_snapshot(namespace,documents,objects)
    payload={'schema':SCHEMA,'namespace':namespace,'documents':documents,
             'objects':{name:b64encode(objects[name]).decode('ascii') for name in summary['referenced_objects']}}
    return {'payload':payload,'sha256':sha256(encoded(payload).encode()).hexdigest()}


def restore_plan(backup,destination,*,destination_empty=False):
    """Return copy-then-publish plan only; no writes/deletion/IAM operations."""
    validate_namespace(destination);require(destination_empty is True,409,'empty_destination_required')
    payload=backup['payload']
    require(backup['sha256']==sha256(encoded(payload).encode()).hexdigest() and payload['schema']==SCHEMA,409,'backup_hash_mismatch')
    namespace=payload['namespace'];require(destination!=namespace,409,'fresh_namespace_required')
    objects={name:b64decode(content,validate=True) for name,content in payload['objects'].items()}
    summary=validate_snapshot(namespace,payload['documents'],objects)
    copied={destination+name[len(namespace):]:content for name,content in objects.items()}
    documents={path:{**reference,'blob':destination+reference['blob'][len(namespace):]}
               for path,reference in payload['documents'].items()}
    validate_snapshot(destination,documents,copied)
    return {'namespace':destination,'objects':copied,'documents':documents,'summary':summary}


def orphan_report(namespace,documents,inventory,*,quiesced=False):
    """Read-only inventory classification. Never authorizes automatic deletion."""
    validate_namespace(namespace);require(quiesced is True,409,'quiesced_snapshot_required')
    referenced={r['blob'] for r in documents.values()}
    rows=[]
    for item in inventory:
        name=item['name']
        require(isinstance(name,str) and name.startswith(namespace+'/candidates/'),422,'inventory_namespace_mismatch')
        rows.append({**item,'status':'referenced_keep' if name in referenced else 'unreferenced_hold',
                     'delete_authorized':False})
    require(referenced<={r['name'] for r in rows},409,'inventory_missing_reference')
    return rows

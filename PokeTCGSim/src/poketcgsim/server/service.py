"""One decision boundary at a time; server remains the rules authority."""
from hashlib import sha256
from pathlib import Path
from secrets import randbelow
from uuid import uuid4

from poketcgsim.agents.versions import CURRENT,observe_version,choose_version
from poketcgsim.coaching.core import CONDITIONAL_C
from poketcgsim.replay.history import ReplayHistory,printing_hash
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.rules.engine import observe
from poketcgsim.simulation.official_match import start_official_match
from poketcgsim.storage.recipe_catalog import load_catalog
from poketcgsim.teaching.records import fingerprint,plain,HumanRecorder,now
from poketcgsim.ui.session import ManualMatch,ACTION_NAMES,public_card_name,public_pokemon_name
from .common import require,digest,APIError

ALLOWED_AI=(CURRENT,CONDITIONAL_C)
SCHEMA='s14m2a-play-1'


def source_identity():
    files=sorted(Path(__file__).parent.glob('*.py'))
    return {'schema':SCHEMA,'engine':fingerprint(),
            'server_sources':digest([(p.name,sha256(p.read_bytes()).hexdigest()) for p in files])}


class Capture:
    def __init__(self):self.rows=[]
    def append(self,rows):self.rows.extend(rows)


class PlayService:
    def __init__(self,store,catalog=None,seed_factory=None):
        self.store=store;self.catalog=catalog or load_catalog();self.release=source_identity()
        self.seed_factory=seed_factory or (lambda:randbelow(2**53-1000004))

    def catalog_document(self):
        return {'schema':SCHEMA,'AI_versions':list(ALLOWED_AI),'versions':[
            {'version_id':v.version_id,'deck_id':v.deck_id,'name':v.name,'version':v.version,
             'recipe_hash':v.recipe_hash,'family':self.catalog.family(v.version_id),**self.catalog.support(v.version_id)}
            for v in self.catalog.versions.values()]}

    def restore(self,document):
        require(document.get('schema')==SCHEMA,409,'saved_schema_mismatch')
        require(document.get('release')==self.release,409,'saved_release_mismatch')
        require(document['ai'] in ALLOWED_AI,409,'saved_AI_mismatch')
        for frozen in document['decks']:
            try:valid=self.catalog.version(frozen['version_id']).recipe_hash==frozen['recipe_hash']
            except (ValueError,KeyError):valid=False
            require(valid,409,'saved_recipe_mismatch')
        try:history=ReplayHistory.from_document(document['history'])
        except ValueError:raise APIError(409,'saved_replay_mismatch') from None
        require(history.ai_version==document['ai'] and history.ai_config['controllers']==('human','ai'),409,'saved_controller_mismatch')
        match=ManualMatch.from_history(history);match.replay_mode=False
        match._generation=document['revision']
        return match

    def load(self,owner,game_id):
        revision,document=self.store.load(owner,game_id)
        require(revision==document['revision'],409,'saved_revision_mismatch')
        return document,self.restore(document)

    @staticmethod
    def action_id(game_id,revision,action):
        return digest({'game':game_id,'revision':revision,'action':plain(action)})

    def view(self,game_id,document,match):
        observation=plain(observe(match._state,0));observation.pop('actions',None)
        return {'schema':SCHEMA,'game_id':game_id,'revision':document['revision'],'owner_actor':0,
                'AI_version':document['ai'],'decks':document['decks'],
                'can_human_act':match._state.current==0 and match._state.phase!='finished',
                'can_advance_AI':match.can_ai_step,'observation':observation,
                'turn_owner':match._state.resume_player if match._state.resume_player is not None else match.current,
                'teaching':{'enabled':document['capture'],'saved_choices':document['teacher_count'],'training_executed':False}}

    def get(self,owner,game_id):
        document,match=self.load(owner,game_id)
        return self.view(game_id,document,match)

    def actions(self,owner,game_id,revision,offset=0,limit=50):
        document,match=self.load(owner,game_id)
        require(document['revision']==revision,409,'revision_conflict')
        legal=observe(match._state,0)['actions'] if match._state.current==0 and match._state.phase!='finished' else ()
        rows=[]
        for action in legal[offset:offset+limit]:
            rows.append({'action_id':self.action_id(game_id,revision,action),'kind':action.kind,
                         'label':ACTION_NAMES.get(action.kind,action.kind),
                         'card':public_card_name(match._state,action.card) if action.card else None,
                         'target':public_pokemon_name(match._state,action.target) if action.target else None})
        return {'game_id':game_id,'revision':revision,'offset':offset,'total':len(legal),'actions':rows}

    def create(self,owner,payload):
        request_id=payload['request_id'];request_hash=digest({'operation':'create','payload':payload})
        prior=self.store.receipt(owner,request_id,request_hash)
        if prior is not None:return prior
        ids=(payload['own_version'],payload['opponent_version'])
        versions=[]
        for version_id in ids:
            support=self.catalog.support(version_id)
            require(support['supported'],422,'recipe_not_supported')
            versions.append(self.catalog.version(version_id))
        require(payload['ai'] in ALLOWED_AI,422,'AI_not_allowed')
        require(not payload['capture'] or payload['capture_consent'] is True,422,'capture_consent_required')
        seed=self.seed_factory()
        state=start_official_match(self.catalog.snapshot(),*ids,seed,first=payload['first'],allow_mirror=True)
        decks=[{'deck_id':v.deck_id,'name':v.short_name,'version_id':v.version_id,'version':v.version,
                'recipe_hash':v.recipe_hash,'printing_hash':printing_hash(state,i)} for i,v in enumerate(versions)]
        history=ReplayHistory(state,decks,{'controllers':('human','ai'),'policy':'deck','seed':seed+1000003},payload['ai'])
        game_id=uuid4().hex
        metadata={'session_id':uuid4().hex,'source':'simulator_human','created_at':now(),'actors':[0],
                  'fingerprint':fingerprint(),'ai_version':payload['ai'],'decks':decks,
                  'split_group':digest({'initial':state_hash(state),'decks':decks}),
                  'consent_scope':'server_capture_private_export_v1'} if payload['capture'] else None
        document={'schema':SCHEMA,'release':self.release,'revision':0,'ai':payload['ai'],
                  'families':[self.catalog.family(v) for v in ids],'decks':decks,'history':history.document(),
                  'capture':payload['capture'],'teacher_metadata':metadata,'teacher_count':0}
        match=self.restore(document)
        response=self.view(game_id,document,match)
        return self.store.commit(owner,request_id,request_hash,game_id,None,document,response,None)

    def move(self,owner,game_id,payload,*,AI=False):
        request_id=payload['request_id'];request_hash=digest({'operation':'AI' if AI else 'human','game_id':game_id,'payload':payload})
        prior=self.store.receipt(owner,request_id,request_hash)
        if prior is not None:return prior
        document,match=self.load(owner,game_id);revision=document['revision']
        require(payload['revision']==revision,409,'revision_conflict')
        before=match._state;position=match.history.position
        if AI:
            require(match.can_ai_step,409,'AI_not_ready')
            observation=observe_version(document['ai'],before,before.current,match.history.path[:position+1])
            decision=choose_version(document['ai'],observation,document['families'][before.current],'deck',match.ai_seed)
            match._commit_actions((decision.selected.action,),decision)
        else:
            require(before.current==0 and before.phase!='finished',409,'human_not_ready')
            legal=observe(before,0)['actions']
            index=next((i for i,a in enumerate(legal) if self.action_id(game_id,revision,a)==payload['action_id']),None)
            require(index is not None,422,'illegal_action')
            match.submit(index,match._generation)
        rows=[]
        if document['capture'] and not AI:
            from poketcgsim.coaching.service import exposed
            require(not exposed(document['teacher_metadata']['split_group']),409,'coaching_exposed')
            sink=Capture();entry=match.history.current
            HumanRecorder(sink,(0,)).record(match.history,before,[(entry.state,entry.action,entry.events)],position,
                                          human=True,tainted=False,timing=(now(),None))
            rows=plain(sink.rows)
            for row in rows:row['timing_scope']='unmeasured_web_boundary'
        updated={**document,'revision':revision+1,'history':match.history.document(),
                 'teacher_count':document['teacher_count']+len(rows)}
        response=self.view(game_id,updated,match)
        return self.store.commit(owner,request_id,request_hash,game_id,revision,updated,response,rows or None)

    def revoke(self,owner,game_id,payload):
        request_hash=digest({'operation':'revoke','game_id':game_id,'payload':payload})
        prior=self.store.receipt(owner,payload['request_id'],request_hash)
        if prior is not None:return prior
        document,match=self.load(owner,game_id)
        require(payload['revision']==document['revision'],409,'revision_conflict')
        updated={**document,'revision':document['revision']+1,'capture':False}
        response=self.view(game_id,updated,match)
        return self.store.commit(owner,payload['request_id'],request_hash,game_id,document['revision'],updated,response,None)

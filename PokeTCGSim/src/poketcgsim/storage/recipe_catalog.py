"""Read-only version history. Never imports human records or updates a recipe."""
from copy import deepcopy
from pathlib import Path
import re

from poketcgsim.domain.models import Card, DeckVersion, RecipeItem, Snapshot
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, read_json, content_hash
from poketcgsim.storage.official_decks import ROSTER, load_reference
from poketcgsim.simulation.official_match import compile_deck

SCHEMA = 's13-recipe-catalog-1'
DEFAULT_CATALOG = DEFAULT_SCHEMAS.parent/'catalogs/registered-versions.json'
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,199}\Z')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identifier(value):
    require(isinstance(value,str) and bool(ID.fullmatch(value)), 'デッキ/版IDが不正です')
    return value


class RecipeCatalog:
    def __init__(self, payload):
        require(isinstance(payload,dict) and set(payload)=={'cards','decks','versions'}, 'レシピカタログ形式が不正です')
        require(all(isinstance(payload[k],list) and len(payload[k])<=20000 for k in payload), 'カタログの件数が不正です')
        self.payload=deepcopy(payload)
        self.cards={};self.decks={};self.versions={}
        for c in payload['cards']:
            require(isinstance(c,dict) and set(c)=={'id','name','category','verification'}, 'カード項目が不正です')
            require(all(isinstance(v,str) and v and len(v)<=1000 for v in c.values()), 'カード情報が不正です')
            require(c['id'] not in self.cards,'カードIDが重複しています')
            self.cards[c['id']]=Card(**c)
        for d in payload['decks']:
            require(isinstance(d,dict) and set(d)=={'id','name','short_name','status','ai_family'},'デッキ項目が不正です')
            identifier(d['id'])
            require(d['id'] not in self.decks and all(isinstance(d[k],str) and d[k] for k in ('name','short_name','status')), 'デッキ情報が不正です')
            require(d['ai_family'] is None or d['ai_family'] in ROSTER,'AI系統が未対応です')
            self.decks[d['id']]=deepcopy(d)
        for v in payload['versions']:
            require(isinstance(v,dict) and set(v)=={'id','deck_id','version','status','parent_version_id','ruleset_id','content_hash','items'},'版項目が不正です')
            identifier(v['id']);identifier(v['deck_id'])
            require(v['id'] not in self.versions and v['deck_id'] in self.decks,'版IDが重複またはデッキが未登録です')
            require(v['status'] in ('draft','confirmed') and isinstance(v['version'],str) and v['version'] and isinstance(v['ruleset_id'],str),'版情報が不正です')
            if v['parent_version_id'] is not None:identifier(v['parent_version_id'])
            require(isinstance(v['items'],list) and len(v['items'])<=200,'レシピ項目数が不正です')
            seen=set()
            for item in v['items']:
                require(isinstance(item,dict) and set(item)=={'card_id','quantity'},'レシピ項目が不正です')
                require(isinstance(item['card_id'],str) and item['card_id'] in self.cards and item['card_id'] not in seen and type(item['quantity']) is int and 1<=item['quantity']<=60,'カード参照/枚数が不正です')
                seen.add(item['card_id'])
            require(v['content_hash']==content_hash(v['items']),'登録版のレシピ指紋が一致しません')
            d=self.decks[v['deck_id']]
            model=DeckVersion(d['id'],d['name'],d['short_name'],d['status'],v['id'],v['version'],v['status'],v['ruleset_id'],v['content_hash'],tuple(RecipeItem(self.cards[i['card_id']],i['quantity']) for i in v['items']))
            self.versions[v['id']]=model
        self.content_hash=content_hash(payload)

    def document(self):
        return {'schema':SCHEMA,'payload':deepcopy(self.payload),'content_hash':self.content_hash}

    @classmethod
    def from_document(cls, document):
        require(document.get('schema')==SCHEMA and document.get('content_hash')==content_hash(document.get('payload')),'カタログ版または内容指紋が一致しません')
        return cls(document['payload'])

    def snapshot(self):
        return Snapshot(self.content_hash,'S13 frozen read-only recipe catalog',tuple(self.versions.values()))

    def version(self, version_id):
        try:return self.versions[version_id]
        except KeyError as exc:raise ValueError('保存版がカタログにありません: '+str(version_id)) from exc

    def family(self, version_id):
        return self.decks[self.version(version_id).deck_id]['ai_family']

    def support(self, version_id):
        version=self.version(version_id)
        try:
            require(self.family(version_id) in ROSTER,'既存AIの系統が未設定です')
            compile_deck(version)
            ref=load_reference(version)
            return {'supported':True,'reason':None,'reference_scope':ref.get('reference_scope','公式デッキ参照'),
                    'physical_printings_confirmed':ref.get('physical_printings_of_new_provisional_IDs_confirmed'),
                    'official_deck_code':ref.get('deck_code')}
        except ValueError as exc:
            return {'supported':False,'reason':str(exc),'reference_scope':None,'physical_printings_confirmed':None,'official_deck_code':None}

    def selected(self, ids):
        ids=set(ids)
        for key in ids:self.version(key)
        versions=[deepcopy(v) for v in self.payload['versions'] if v['id'] in ids]
        decks={v['deck_id'] for v in versions};cards={i['card_id'] for v in versions for i in v['items']}
        return RecipeCatalog({'cards':[c for c in self.payload['cards'] if c['id'] in cards],
                              'decks':[d for d in self.payload['decks'] if d['id'] in decks],'versions':versions})


def _load_catalog(path):
    doc=read_json(Path(path))
    if doc.get('schema')==SCHEMA:return RecipeCatalog.from_document(doc)
    if 'payload' in doc:
        require(doc.get('schema_version') in ('1.0.0','1.1.0','1.2.0') and doc.get('content_hash')==content_hash(doc['payload']),'交換データの版/指紋が一致しません')
        data=doc['payload']
    else:
        require(doc.get('schema_version')=='1.0.0','未対応のカタログ入力です')
        data=doc
    require(isinstance(data,dict) and isinstance(data.get('cards'),list) and isinstance(data.get('decks'),list),'レシピ入力が不正です')
    cards=[{k:c[k] for k in ('id','name','category','verification')} for c in data['cards']]
    decks=[];versions=[]
    backup=doc.get('schema_version')=='1.2.0'
    if backup:
        require(doc.get('source')=='dashboard-backup' and isinstance(data.get('deck_versions'),list) and isinstance(data.get('recipe_items'),list),'Dashboard履歴形式が不正です')
    for d in data['decks']:
        family=d.get('ai_family',d.get('family'))
        if family not in ROSTER:family=d['id'] if d['id'] in ROSTER else None
        decks.append({k:d[k] for k in ('id','name','short_name','status')}|{'ai_family':family})
        candidates=[v for v in data['deck_versions'] if v['deck_id']==d['id']] if backup else [d['version']]
        for v in candidates:
            if backup:
                rows=sorted((r for r in data['recipe_items'] if r['version_id']==v['id']),key=lambda r:r['position'])
                require([r['position'] for r in rows]==list(range(len(rows))),'レシピの保存順が不正です')
                items=[{k:r[k] for k in ('card_id','quantity')} for r in rows]
            else:items=deepcopy(v['items'])
            digest=content_hash(items)
            require(v.get('content_hash') in (None,digest),'登録版のレシピ指紋が一致しません')
            versions.append({k:v.get(k) for k in ('id','version','status','parent_version_id','ruleset_id')}|{'deck_id':d['id'],'content_hash':digest,'items':items})
    return RecipeCatalog({'cards':cards,'decks':decks,'versions':versions})


def load_catalog(path=DEFAULT_CATALOG):
    try:return _load_catalog(path)
    except (KeyError,TypeError,AttributeError,IndexError) as exc:
        raise ValueError('レシピ入力に必要な項目がないか、形式が不正です') from exc


def merge_catalogs(catalogs):
    require(bool(catalogs),'取り込むカタログがありません')
    result={key:{} for key in ('cards','decks','versions')}
    for catalog in catalogs:
        for key in result:
            for row in catalog.payload[key]:
                prior=result[key].get(row['id'])
                require(prior is None or prior==row,'同じIDの内容が異なるため統合しません: '+row['id'])
                result[key][row['id']]=deepcopy(row)
    return RecipeCatalog({key:list(rows.values()) for key,rows in result.items()})

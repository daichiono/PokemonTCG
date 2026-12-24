from dataclasses import dataclass,asdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
from poketcgsim.agents import evaluation
from poketcgsim.agents.efficient.config import load as load_parent,fingerprint as parent_fingerprint
from poketcgsim.agents.search.config import fingerprint as search_fingerprint
from poketcgsim.agents.multiturn.config import fingerprint as validation_fingerprint
from poketcgsim.storage.snapshot import content_hash

@dataclass(frozen=True)
class IntegratedConfig:
    parent:str='s11jc-5e38542aa9f6edd0'
    mode:str='hybrid'
    shadow:bool=False
    extra_steps:int=128
    proposal_steps:int=16
    validation_rollout:int=16
    milliseconds:int=200
    stage_milliseconds:int=64
    def validate(self):
        p=load_parent(self.parent)
        if p.mode!='strict':raise ValueError('Integrated parent must be strict F')
        if self.mode not in ('beam','ismcts','hybrid','disabled') or type(self.shadow) is not bool:raise ValueError('Invalid integration mode')
        for key,lo,hi in [('extra_steps',1,256),('proposal_steps',1,32),('validation_rollout',1,32),('milliseconds',0,200),('stage_milliseconds',1,64)]:
            value=getattr(self,key)
            if type(value) is not int or not lo<=value<=hi:raise ValueError('Invalid integration budget '+key)
        if self.milliseconds not in (0,200):raise ValueError('200ms shared wall budget; 0 is node/replay mode')
        return self

@lru_cache(maxsize=1)
def fingerprint():
    folder=Path(__file__).parent
    return content_hash({'F':parent_fingerprint(),'S10':search_fingerprint(),'validation':validation_fingerprint(),
        'sources':{p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob('*.py'))}})
def version_id(config):return 's11j4-'+content_hash({'config':asdict(config.validate()),'source':fingerprint()}).split(':')[1][:16]
def register(config):
    version=version_id(config);path=evaluation.DIRECTORY/(version+'.json')
    if path.exists():
        if load(version)!=config:raise ValueError('Immutable integration profile differs')
    else:
        from poketcgsim.agents.optimize import write_json
        write_json(path,{'version':version,'config':asdict(config),'source':fingerprint()})
    return version
def load(version):
    if not isinstance(version,str) or len(version)!=22 or not version.startswith('s11j4-') or any(c not in '0123456789abcdef' for c in version[6:]):raise ValueError('Invalid integration ID')
    try:
        raw=json.loads((evaluation.DIRECTORY/(version+'.json')).read_text(encoding='utf-8'));config=IntegratedConfig(**raw['config']).validate()
        if set(raw)!={'version','config','source'} or raw['version']!=version or raw['source']!=fingerprint() or version_id(config)!=version:raise ValueError('Integration source/config differs')
        return config
    except (OSError,KeyError,TypeError,json.JSONDecodeError) as exc:raise ValueError('Integration profile unavailable') from exc
def available():
    result=[]
    for path in sorted(evaluation.DIRECTORY.glob('s11j4-*.json')):
        try:load(path.stem);result.append(path.stem)
        except ValueError:pass
    return tuple(result)

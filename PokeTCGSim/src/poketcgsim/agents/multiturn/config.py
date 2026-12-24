from dataclasses import dataclass,asdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from poketcgsim.agents import evaluation
from poketcgsim.agents.selective.config import fingerprint as parent_fingerprint
from poketcgsim.storage.snapshot import content_hash

@dataclass(frozen=True)
class MultiConfig:
    evaluator:str='s11i-2a1e18957f71dfaf'
    mode:str='paired'
    samples:int=2
    steps:int=1024
    milliseconds:int=300
    rollout:int=64
    def validate(self):
        from poketcgsim.agents.ablation.policy import load
        load(self.evaluator)
        if self.mode not in ('paired','shadow','disabled'):raise ValueError('Invalid multi-turn mode')
        for k,low,high in [('samples',1,2),('steps',256,1024),('milliseconds',0,300),('rollout',1,64)]:
            v=getattr(self,k)
            if type(v) is not int or not low<=v<=high:raise ValueError('Invalid multi-turn budget '+k)
        if self.milliseconds not in (0,300):raise ValueError('Multi-turn wall limit is fixed at 300ms; 0 is deterministic replay/test only')
        return self

@lru_cache(maxsize=1)
def fingerprint():
    folder=Path(__file__).parent;root=folder.parents[1]
    return content_hash({'D1':parent_fingerprint(),'sources':{p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob('*.py'))},
        'shared':{n:sha256((root/n).read_bytes()).hexdigest() for n in ('agents/sampling.py','agents/search/core.py','agents/search/adapter.py')}})

def version_id(config):return 's11j3-'+content_hash({'config':asdict(config.validate()),'source':fingerprint()}).split(':')[1][:16]
def register(config):
    version=version_id(config);path=evaluation.DIRECTORY/(version+'.json')
    if path.exists():
        if load(version)!=config:raise ValueError('Immutable multi-turn profile differs')
    else:
        from poketcgsim.agents.optimize import write_json
        write_json(path,{'version':version,'config':asdict(config),'source':fingerprint()})
    return version
def load(version):
    if not isinstance(version,str) or len(version)!=22 or not version.startswith('s11j3-') or any(c not in '0123456789abcdef' for c in version[6:]):raise ValueError('Invalid multi-turn ID')
    try:
        raw=json.loads((evaluation.DIRECTORY/(version+'.json')).read_text(encoding='utf-8'));config=MultiConfig(**raw['config']).validate()
        if set(raw)!={'version','source','config'} or raw['version']!=version or raw['source']!=fingerprint() or version_id(config)!=version:raise ValueError('Multi-turn profile/source differs')
        return config
    except (OSError,KeyError,TypeError,json.JSONDecodeError) as exc:raise ValueError('Multi-turn profile unavailable') from exc
def available():
    result=[]
    for p in sorted(evaluation.DIRECTORY.glob('s11j3-*.json')):
        try:load(p.stem);result.append(p.stem)
        except ValueError:pass
    return tuple(result)

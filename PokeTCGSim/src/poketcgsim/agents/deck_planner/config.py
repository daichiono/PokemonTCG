from dataclasses import dataclass,asdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from poketcgsim.agents import evaluation
from poketcgsim.agents.ablation.policy import load as auxiliary, fingerprint as auxiliary_fingerprint
from poketcgsim.agents.selective.config import fingerprint as parent_fingerprint
from poketcgsim.storage.snapshot import content_hash

@dataclass(frozen=True)
class DeckConfig:
    evaluator: str='s11i-2a1e18957f71dfaf'
    mode: str='strict'
    plugins: bool=True
    width: int=4
    depth: int=8
    steps: int=256
    samples: int=2
    milliseconds: int=200
    def validate(self):
        auxiliary(self.evaluator)
        if type(self.plugins) is not bool:raise ValueError('Invalid plugin flag')
        if self.mode not in ('strict','shadow_strict','disabled'): raise ValueError('Invalid selective mode')
        for k,lo,hi in [('width',1,8),('depth',1,8),('steps',1,256),('samples',1,2),('milliseconds',0,200)]:
            v=getattr(self,k)
            if type(v) is not int or not lo<=v<=hi: raise ValueError('Invalid selective budget '+k)
        return self

@lru_cache(maxsize=1)
def fingerprint():
    p=Path(__file__).parent
    return content_hash({'B':auxiliary_fingerprint(),'J1B':parent_fingerprint(),
        'sources':{x.relative_to(p).as_posix():sha256(x.read_bytes()).hexdigest() for x in sorted(p.rglob('*.py'))}})

def version_id(config):
    config.validate();return 's11j2-'+content_hash({'config':asdict(config),'source':fingerprint()}).split(':')[1][:16]

def register(config):
    version=version_id(config);p=evaluation.DIRECTORY/(version+'.json')
    doc={'version':version,'config':asdict(config),'source':fingerprint()}
    if p.exists():
        if load(version)!=config:raise ValueError('Immutable selective profile differs')
    else:
        from poketcgsim.agents.optimize import write_json
        p.parent.mkdir(parents=True,exist_ok=True);write_json(p,doc)
    return version

def load(version):
    if not isinstance(version,str) or len(version)!=22 or not version.startswith('s11j2-') or any(c not in '0123456789abcdef' for c in version[6:]): raise ValueError('Invalid selective ID')
    try:
        d=json.loads((evaluation.DIRECTORY/(version+'.json')).read_text(encoding='utf-8')); c=DeckConfig(**d['config']).validate()
        if set(d)!={'version','source','config'} or d['version']!=version or d['source']!=fingerprint() or version_id(c)!=version:raise ValueError('Selective source/config differs')
        return c
    except (OSError,KeyError,TypeError,json.JSONDecodeError) as exc:raise ValueError('Selective profile unavailable') from exc

def available():
    out=[]
    for p in sorted(evaluation.DIRECTORY.glob('s11j2-*.json')):
        try:load(p.stem);out.append(p.stem)
        except ValueError:pass
    return tuple(out)

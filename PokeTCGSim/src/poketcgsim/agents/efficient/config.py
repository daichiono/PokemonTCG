from dataclasses import dataclass,asdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json
from poketcgsim.agents import evaluation
from poketcgsim.agents.selective.config import SelectiveConfig,fingerprint as parent_fingerprint
from poketcgsim.storage.snapshot import content_hash

@dataclass(frozen=True)
class EfficientConfig(SelectiveConfig):
    cache_views:bool=True
    early_certified:bool=True
    boundary_prefilter:bool=True
    def validate(self):
        super().validate()
        if self.mode not in ('strict','shadow_strict','disabled'):raise ValueError('J3-C retains strict D1 scope')
        if any(type(getattr(self,k)) is not bool for k in ('cache_views','early_certified','boundary_prefilter')):raise ValueError('Invalid efficiency flag')
        return self

@lru_cache(maxsize=1)
def fingerprint():
    folder=Path(__file__).parent
    return content_hash({'D1':parent_fingerprint(),'sources':{p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob('*.py'))}})
def version_id(config):return 's11jc-'+content_hash({'config':asdict(config.validate()),'source':fingerprint()}).split(':')[1][:16]
def register(config):
    version=version_id(config);path=evaluation.DIRECTORY/(version+'.json')
    if path.exists():
        if load(version)!=config:raise ValueError('Immutable efficiency profile differs')
    else:
        from poketcgsim.agents.optimize import write_json
        write_json(path,{'version':version,'config':asdict(config),'source':fingerprint()})
    return version
def load(version):
    if not isinstance(version,str) or len(version)!=22 or not version.startswith('s11jc-') or any(c not in '0123456789abcdef' for c in version[6:]):raise ValueError('Invalid efficiency ID')
    try:
        raw=json.loads((evaluation.DIRECTORY/(version+'.json')).read_text(encoding='utf-8'));config=EfficientConfig(**raw['config']).validate()
        if set(raw)!={'version','config','source'} or raw['version']!=version or raw['source']!=fingerprint() or version_id(config)!=version:raise ValueError('Efficiency config/source differs')
        return config
    except (OSError,KeyError,TypeError,json.JSONDecodeError) as exc:raise ValueError('Efficiency profile unavailable') from exc
def available():
    result=[]
    for p in sorted(evaluation.DIRECTORY.glob('s11jc-*.json')):
        try:load(p.stem);result.append(p.stem)
        except ValueError:pass
    return tuple(result)

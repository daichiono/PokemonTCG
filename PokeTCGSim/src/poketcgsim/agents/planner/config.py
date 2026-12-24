from dataclasses import dataclass, asdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from poketcgsim.agents import evaluation
from poketcgsim.agents.ablation.policy import load as load_aux
from poketcgsim.storage.snapshot import content_hash


@dataclass(frozen=True)
class PlannerConfig:
    evaluator: str
    width: int = 8
    depth: int = 8
    steps: int = 512
    samples: int = 2
    milliseconds: int = 500

    def validate(self):
        load_aux(self.evaluator)
        for k,upper in (('width',16),('depth',16),('steps',2048),('samples',4),('milliseconds',500)):
            v=getattr(self,k)
            if type(v) is not int or not (0 if k=='milliseconds' else 1)<=v<=upper:
                raise ValueError('Planner budget outside J1 bounds: '+k)
        return self


@lru_cache(maxsize=1)
def fingerprint():
    from poketcgsim.agents.ablation.policy import fingerprint as auxiliary
    base=Path(__file__).parent
    paths=[*sorted(base.glob('*.py')),base.parent/'sampling.py',base.parent/'search/core.py',base.parent/'search/adapter.py']
    return content_hash({'auxiliary':auxiliary(),'sources':{p.relative_to(base.parent).as_posix():sha256(p.read_bytes()).hexdigest() for p in paths}})


def version_id(config):
    config.validate()
    return 's11j-'+content_hash({'config':asdict(config),'source':fingerprint()}).split(':')[1][:16]


def register(config):
    version=version_id(config); path=evaluation.DIRECTORY/f'{version}.json'
    doc={'version':version,'source':fingerprint(),'config':asdict(config)}
    if path.exists():
        if load(version)!=config: raise ValueError('Immutable J1 profile differs')
    else:
        from poketcgsim.agents.optimize import write_json
        path.parent.mkdir(parents=True,exist_ok=True); write_json(path,doc)
    return version


def load(version):
    if not isinstance(version,str) or len(version)!=21 or not version.startswith('s11j-') or any(c not in '0123456789abcdef' for c in version[5:]):
        raise ValueError('Invalid planner ID')
    try:
        doc=json.loads((evaluation.DIRECTORY/f'{version}.json').read_text(encoding='utf-8'))
        config=PlannerConfig(**doc['config']).validate()
        if set(doc)!={'version','source','config'} or doc['version']!=version or doc['source']!=fingerprint() or version_id(config)!=version:
            raise ValueError('Planner source/config mismatch')
        return config
    except (OSError,KeyError,TypeError,json.JSONDecodeError) as exc:
        raise ValueError('Planner profile missing or invalid') from exc


def available():
    result=[]
    for p in sorted(evaluation.DIRECTORY.glob('s11j-*.json')):
        try: load(p.stem); result.append(p.stem)
        except ValueError: pass
    return tuple(result)

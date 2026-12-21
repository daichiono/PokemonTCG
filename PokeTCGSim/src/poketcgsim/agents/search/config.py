"""Content-addressed search settings; retained S9 evaluators remain unchanged."""
from dataclasses import dataclass, asdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

from poketcgsim.agents.evaluation import DIRECTORY, base_fingerprint
from poketcgsim.storage.snapshot import content_hash

NAME = re.compile(r's10-[0-9a-f]{16}\Z')


@dataclass(frozen=True)
class SearchConfig:
    mode: str = 'beam'
    width: int = 4
    depth: int = 4
    samples: int = 3
    iterations: int = 24
    steps: int = 256
    rollout: int = 24
    milliseconds: int = 0
    evaluator: str = 's6-heuristic-2'

    def validate(self):
        if self.mode not in ('beam', 'ismcts', 'hybrid'):
            raise ValueError('探索方式が不正です')
        for key, maximum in (('width', 64), ('depth', 64), ('samples', 64), ('iterations', 10000),
                             ('steps', 100000), ('rollout', 1000), ('milliseconds', 60000)):
            value = getattr(self, key)
            if type(value) is not int or not (0 if key == 'milliseconds' else 1) <= value <= maximum:
                raise ValueError(f'探索予算 {key} が範囲外です')
        if self.evaluator != 's6-heuristic-2':
            from poketcgsim.agents.evaluation import load_version
            load_version(self.evaluator)
        return self


@lru_cache(maxsize=1)
def fingerprint():
    root = Path(__file__).parent
    paths = list(sorted(root.glob('*.py')))+[root.parent/'sampling.py']
    return content_hash({'base': base_fingerprint(), 'sources': {p.name: sha256(p.read_bytes()).hexdigest() for p in paths}})


def version_id(config):
    config.validate()
    return 's10-'+content_hash({'config': asdict(config), 'source': fingerprint()}).split(':')[1][:16]


def defaults():
    return {version_id(config): config for config in (SearchConfig(mode=m) for m in ('beam', 'ismcts', 'hybrid'))}


def register(config):
    version = version_id(config)
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    path = DIRECTORY/f'{version}.json'
    document = {'version': version, 'source': fingerprint(), 'config': asdict(config)}
    # Same-directory replacement keeps readers from seeing a partial profile.
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=DIRECTORY, delete=False) as file:
        json.dump(document, file, ensure_ascii=False, indent=2)
        temporary = Path(file.name)
    temporary.replace(path)
    return version


def load(version):
    if not isinstance(version, str) or not NAME.fullmatch(version):
        raise ValueError('探索AI版が不正です')
    if version in defaults():
        return defaults()[version]
    try:
        document = json.loads((DIRECTORY/f'{version}.json').read_text(encoding='utf-8'))
        config = SearchConfig(**document['config']).validate()
        if set(document) != {'version', 'source', 'config'} or document['version'] != version or document['source'] != fingerprint() or version_id(config) != version:
            raise ValueError('探索AI版の指紋が一致しません')
        return config
    except (OSError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError('探索AI設定を読み込めません') from exc


def available():
    versions = list(defaults())
    for path in sorted(DIRECTORY.glob('s10-*.json')):
        if path.stem in versions:
            continue
        try:
            load(path.stem)
            versions.append(path.stem)
        except ValueError:
            continue
    return tuple(versions)


def label(version):
    mode = load(version).mode
    return {'beam': 'Level 3: Beam Search', 'ismcts': 'Level 4: ISMCTS', 'hybrid': 'Level 5: Hybrid Search'}[mode]

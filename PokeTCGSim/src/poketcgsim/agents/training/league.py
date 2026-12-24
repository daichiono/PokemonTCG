"""Append-only league entries, including rejected generations."""
from dataclasses import asdict

from poketcgsim.agents.evaluation import load_version
from poketcgsim.agents.search.config import load as load_search
from poketcgsim.agents.versions import CURRENT, BASELINE, is_supported


def entry(version, role, generation=None):
    if not is_supported(version):
        raise ValueError(f'LeagueのAI版を読み込めません: {version}')
    profile = (asdict(load_search(version)) if version.startswith('s10-') else
               load_version(version) if version not in (CURRENT, BASELINE) else None)
    return {'version': version, 'role': role, 'generation': generation, 'profile': profile}


def initial(search, retained=()):
    versions = tuple(dict.fromkeys((BASELINE, CURRENT, search, *retained)))
    return [entry(v, 'fixed') for v in versions]


def opponents(league):
    return tuple(dict.fromkeys(item['version'] for item in league))


def retain(league, version, generation, accepted):
    item = entry(version, 'accepted' if accepted else 'rejected', generation)
    if not any(row['version'] == version for row in league):
        league.append(item)

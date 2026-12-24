"""Read-only registered versions; keep family identity separate from recipe key."""
from dataclasses import replace
from pathlib import Path
import json

from poketcgsim.domain.models import Card, RecipeItem, Snapshot
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT/'benchmarks'
VERSIONS = ('water-v1.0','water-v1.1','lucario-v2.1','lucario-v2.2')
OPPONENT_DECKS = ('water-v1.0','slowking-v2.9','lucario-v2.1','rayquaza-v1.0','dragapult-v1.0')


def snapshot():
    base = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    raw = json.loads((BENCH/'s12-version-recipes.json').read_text(encoding='utf-8'))
    appended = []
    for version in raw['versions']:
        rows = [r for r in raw['items'] if r['version_id']==version['id']]
        digest = content_hash([{'card_id':r['card_id'],'quantity':r['quantity']} for r in rows])
        assert digest==version['content_hash'] and sum(r['quantity'] for r in rows)==60
        parent = base.deck(version['deck_id'])
        if version['id']==parent.version_id:
            assert digest==parent.recipe_hash
            continue
        appended.append(replace(parent,version_id=version['id'],version=version['version'],
                                version_status=version['status'],ruleset_id=version['ruleset_id'],recipe_hash=digest,
                                items=tuple(RecipeItem(Card(r['card_id'],r['name'],r['category'],r['verification']),r['quantity']) for r in rows)))
    assert len(appended)==2
    return Snapshot(content_hash({'base':base.content_hash,'registered':raw}),
                    'S12 immutable registered version selection',base.decks+tuple(appended))

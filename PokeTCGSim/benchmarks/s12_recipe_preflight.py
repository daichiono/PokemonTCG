"""Read-only real Dashboard version compatibility, no inferred card effects."""
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from s12_final import ROOT, BENCH, snapshot
from s12_atomic import write_json
from poketcgsim.simulation.official_match import available_definitions
from poketcgsim.effects.catalog import EFFECTS
from poketcgsim.storage.snapshot import content_hash


def main():
    source = ROOT.parent / '.wrangler/s12-final-dashboard.json'
    data = json.loads(source.read_text(encoding='utf-8-sig'))
    assert len(data) == 4 and all(x['success'] and x['meta']['rows_written'] == 0 for x in data)
    versions, items, matches, totals = [x['results'] for x in data]
    recipes = defaultdict(list)
    for item in items:
        recipes[item['version_id']].append(item)
    for version in versions:
        rows = recipes[version['id']]
        assert sum(r['quantity'] for r in rows) == 60
        assert content_hash([{'card_id':r['card_id'],'quantity':r['quantity']} for r in rows]) == version['content_hash']
    snap = snapshot()
    for deck in snap.decks:
        if deck.version_id in recipes:
            assert deck.recipe_hash == next(v['content_hash'] for v in versions if v['id'] == deck.version_id)
    changes = {}
    for parent, child, missing in (('lucario-v2.1','lucario-v2.2', 'Max Belt: no registered effect handler'),
                                   ('water-v1.0','water-v1.1', 'official:50406: no registered definition')):
        a = {x['card_id']: x for x in recipes[parent]}; b = {x['card_id']:x for x in recipes[child]}
        delta = [{'card_id':key,'name':(a.get(key) or b[key])['name'],
                  'before':a.get(key,{}).get('quantity',0),'after':b.get(key,{}).get('quantity',0)}
                 for key in sorted(a.keys()|b.keys()) if a.get(key,{}).get('quantity',0)!=b.get(key,{}).get('quantity',0)]
        changes[child] = {'parent':parent,'changes':delta,'simulation_status':'blocked',
                          'reason':missing,'official_version_reference_exists':(ROOT.parent/'Shared/rules/official-decks'/ (child+'.json')).exists(),
                          'paired_version_simulation_games':0,'AI_specific_construction_effect':None}
    definitions = available_definitions()
    assert 'official:50406' not in definitions
    assert not any(d.name == 'マキシマムベルト' for d in EFFECTS)
    fixed = {d.version_id:d.deck_id for d in snap.decks}
    comparable = [r for r in matches if r['version_a_id'] in fixed and r['version_b_id'] in fixed and r['first_side']]
    result = {'schema':'s12-recipe-preflight-1','source':'production D1 SELECT only, scripts/s12-final-read.sql',
              'source_sha256':sha256(source.read_bytes()).hexdigest(), 'versions':versions,
              'fixed_snapshot_version_hashes_match_production':True,'version_changes':changes,
              'real_card':{'individual_games':sum(x['games'] for x in matches),
                           'legacy_aggregate_games':sum(x['wins_a']+x['wins_b'] for x in totals),
                           'both_versions_and_first_known_games':sum(x['games'] for x in matches if x['version_a_id'] and x['version_b_id'] and x['first_side']),
                           'fixed_input_both_versions_first_known':comparable,
                           'fixed_input_comparable_games':sum(x['games'] for x in comparable),
                           'limitations':['Human skill, decision paths and complete ruleset/date are uncontrolled.',
                                          'Unknown versions/first order never imputed; 35 aggregate games excluded.',
                                          'No causal deck-change or human/AI calibration conclusion from these few observations.']},
              'resolution_required':'separate authorization for missing card effects and confirmed version references; no recipe substitution',
              'private_data_excluded':['inventory','purchases','match notes','guides','player identifiers']}
    write_json(BENCH/'S12_RECIPE_PREFLIGHT.json',result)
    print(json.dumps({'versions':len(versions),'blocked_versions':list(changes),
                      'comparable_real_card_games':result['real_card']['fixed_input_comparable_games']}))


if __name__ == '__main__':
    main()

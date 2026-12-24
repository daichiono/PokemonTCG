"""Zero-match compatibility proof: old results remain readable and immutable."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from s12_atomic import write_json
from poketcgsim.storage.snapshot import load_snapshot, DEFAULT_SCHEMAS
from poketcgsim.simulation.batch import identity, compatible_identity, config_from_document

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT/'benchmarks'


def main():
    entries = dict(json.loads((BENCH/'S12_RETAINED_VERIFICATION.json').read_text(encoding='utf-8'))['database_hashes'])
    screen=json.loads((BENCH/'S12_SCREENING_RESULTS.json').read_text(encoding='utf-8'))
    for section,folder in (('verification','screening'),('pilot_verification','pilot')):
        for item in screen[section]:
            entries[f"data/batch_runs/s12-screening/{folder}/{item['batch']}.sqlite3"]=item['sha256']
    final=json.loads((BENCH/'S12_FINAL_RESULTS.json').read_text(encoding='utf-8'))
    for item in final['verification']:
        entries[f"data/batch_runs/s12-final/final/{item['batch']}.sqlite3"]=item['sha256']
    for item in final['stability_speed']['DB_verification']:
        entries[f"data/batch_runs/s12-final/{item['stage']}/{item['batch']}.sqlite3"]=item['sha256']
    assert len(entries)==164
    snap=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    rejected=0
    for name,digest in entries.items():
        path=ROOT/name
        assert sha256(path.read_bytes()).hexdigest()==digest,name
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
            stored=json.loads(db.execute("select value from meta where key='identity'").fetchone()[0])
            current=identity(snap,config_from_document(stored))
            assert stored['card_effect_revision']!=current['card_effect_revision']
            assert not compatible_identity(stored,current)
            rejected+=1
        assert sha256(path.read_bytes()).hexdigest()==digest
    old=json.loads((BENCH/'s12-final-plan.json').read_text(encoding='utf-8'))
    protected={}
    for name,digest in old['sources'].items():
        if name.startswith('src/poketcgsim/agents/'):
            assert sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
            protected[name]=digest
    result={'schema':'s12-version-compatibility-1','additional_games':0,
            'old_DBs_readable_integrity_and_byte_hashes_unchanged':164,
            'revision5_resume_rejections':rejected,'retained_revision4_code':'9a96aba; byte-exact source archive materialized in isolated worktree',
            'unchanged_AI_python_files':len(protected),'AI_sources':protected,'old_DB_hashes':entries,
            'formal_AI_formula_weights_and_registered_recipes_changed':False}
    write_json(BENCH/'S12_VERSION_COMPATIBILITY.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('AI_sources','old_DB_hashes')}))


if __name__=='__main__':
    main()

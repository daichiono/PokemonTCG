"""Read-only checks of retained source implementations and 48 existing DBs."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json,sqlite3,subprocess
from poketcgsim.storage.snapshot import load_snapshot,DEFAULT_SCHEMAS
from poketcgsim.simulation.batch import config_from_document,identity,compatible_identity
from poketcgsim.agents.deck_planner.config import load
from poketcgsim.agents.optimize import write_json

ROOT=Path(__file__).resolve().parents[1]
def main():
    paths=['PokeTCGSim/src/poketcgsim/agents','PokeTCGSim/src/poketcgsim/rules','PokeTCGSim/src/poketcgsim/effects','Shared/rules','Shared/seed/dashboard.json']
    files=subprocess.check_output(['git','ls-tree','-r','--name-only','c8fdde7','--',*paths],text=True).splitlines()
    for file in files:
        old=subprocess.check_output(['git','show','c8fdde7:'+file]);new=(ROOT.parent/file).read_bytes()
        if old.replace(b'\r\n',b'\n')!=new.replace(b'\r\n',b'\n'):raise ValueError('Retained implementation changed: '+file)
    load('s11j2-ecfcecae0526fc2f')
    snapshot=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json');count=0
    for folder in ('s11-j1-planner','s11-j1b-selective-v2','s11-j2-deck-plans'):
        for path in (ROOT/'data/batch_runs'/folder).rglob('*.sqlite3'):
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                assert db.execute('pragma quick_check').fetchone()[0]=='ok'
                stored=json.loads(db.execute("select value from meta where key='identity'").fetchone()[0]);cfg=config_from_document(stored)
                current=identity(snapshot,cfg);assert compatible_identity(stored,current)
                changed=deepcopy(stored);changed['sources']['agents/policy.py']='tampered';assert not compatible_identity(changed,current)
            count+=1
    assert count==48
    result={'base_commit':'c8fdde7','protected_existing_files':len(files),'existing_DBs_verified':count,'J2_ID_unchanged':True,'arbitrary_source_tamper_rejected':True,'new_games':0}
    write_json(ROOT/'benchmarks/S11_STRATEGIC_VERIFICATION.json',result);print(json.dumps(result))
if __name__=='__main__':main()

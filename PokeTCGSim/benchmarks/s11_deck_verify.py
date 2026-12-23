"""Verify protected prior implementations and old DB dispatch compatibility."""
from contextlib import closing
from hashlib import sha256
import json,sqlite3,subprocess
from s11_deck_study import ROOT,BENCH,read,snapshot
from poketcgsim.simulation.batch import config_from_document,identity,compatible_identity
from poketcgsim.agents.planner.config import load as load_C
from poketcgsim.agents.optimize import write_json

def main():
    roots=['PokeTCGSim/src/poketcgsim/agents/planner','PokeTCGSim/src/poketcgsim/agents/tactical',
        'PokeTCGSim/src/poketcgsim/agents/ablation','PokeTCGSim/src/poketcgsim/agents/selective','PokeTCGSim/src/poketcgsim/agents/baselines',
        'PokeTCGSim/src/poketcgsim/agents/search','PokeTCGSim/src/poketcgsim/rules','PokeTCGSim/src/poketcgsim/effects','Shared/seed']
    files=subprocess.check_output(['git','ls-files',*roots],text=True).splitlines()
    files+=['PokeTCGSim/src/poketcgsim/agents/policy.py','PokeTCGSim/src/poketcgsim/agents/evaluation.py',
        'PokeTCGSim/src/poketcgsim/agents/evaluation_defaults.json']
    digests={}
    for name in files:
        before=subprocess.check_output(['git','show','121a8aa:'+name]);now=(ROOT.parent/name).read_bytes()
        # Git checkout line endings are governed by per-path attributes and
        # autocrlf. Compare source content, and retain actual byte hashes too.
        # The old C profile and 12 DB identities additionally verify their raw
        # execution fingerprints, with only enumerated dispatch normalization.
        if before.replace(b'\r\n',b'\n')!=now.replace(b'\r\n',b'\n'):raise ValueError('Protected old implementation changed: '+name)
        digests[name]=sha256(now).hexdigest()
    assert load_C('s11j-cf6cd838ac571baa').evaluator=='s11i-2a1e18957f71dfaf'
    count=0;snap=snapshot()
    paths=[*(ROOT/'data/batch_runs/s11-j1-planner').rglob('*.sqlite3'),*(ROOT/'data/batch_runs/s11-j1b-selective-v2').rglob('*.sqlite3')]
    for p in paths:
        with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            stored=json.loads(db.execute("select value from meta where key='identity'").fetchone()[0]);cfg=config_from_document(stored)
            assert db.execute('pragma quick_check').fetchone()[0]=='ok'
            current=identity(snap,cfg);assert compatible_identity(stored,current)
            changed=json.loads(json.dumps(stored));changed['sources']['agents/planner/policy.py']='tampered'
            assert not compatible_identity(changed,current)
        count+=1
    assert count==34
    write_json(BENCH/'s11-j2-compatibility-verification.json',{'schema':'s11-j2-compatibility-1',
        'protected_source_base':'121a8aa','protected_source_hashes':digests,'protected_files':len(digests),
        'git_checkout_eol_normalized_for_content_comparison':True,
        'old_C_ID_valid':True,'old_J1_J1B_DBs_verified':count,'arbitrary_source_tamper_rejected':True,'new_games':0})
    print('protected sources',len(digests),'old J1 DBs',count,'verified; new games 0')

if __name__=='__main__':main()

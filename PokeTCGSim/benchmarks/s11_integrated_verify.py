"""Audit retained implementations and old/new DBs without additional games."""
from contextlib import closing
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import argparse,json,sqlite3,subprocess
from poketcgsim.simulation.batch import identity,compatible_identity,config_from_document
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS,load_snapshot
from poketcgsim.agents.optimize import write_json

ROOT=Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--retained-only',action='store_true');args=parser.parse_args()
    base='e4f81e8';prefix='PokeTCGSim/src/poketcgsim/'
    transition=json.loads((ROOT/'src/poketcgsim/simulation/s11j4_dispatch_compatibility.json').read_text(encoding='utf-8'))
    paths=[prefix+'agents',prefix+'effects',prefix+'rules',prefix+'simulation/headless.py','Shared/rules','Shared/seed/dashboard.json']
    names=subprocess.check_output(['git','ls-tree','-r','--name-only',base,'--',*paths],text=True).splitlines();unchanged=0
    for name in names:
        old=subprocess.check_output(['git','show',base+':'+name]);new=(ROOT.parent/name).read_bytes();key=name.removeprefix(prefix)
        if key in transition['old']:
            assert sha256(old).hexdigest()==transition['old'][key];assert sha256(new).hexdigest()==transition['new'][key]
        else:
            assert old.replace(b'\r\n',b'\n')==new.replace(b'\r\n',b'\n'),name;unchanged+=1
    snap=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json');old_count=0;new_count=0;games=0
    for folder in ('s11-j1-planner','s11-j1b-selective-v2','s11-j2-deck-plans','s11-j3b-multiturn','s11-j3c-efficient','s11-j4-integrated'):
        if args.retained_only and folder=='s11-j4-integrated':continue
        for path in (ROOT/'data/batch_runs'/folder).rglob('*.sqlite3'):
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
                stored=json.loads(db.execute("select value from meta where key='identity'").fetchone()[0]);cfg=config_from_document(stored);current=identity(snap,cfg)
                assert compatible_identity(stored,current)
                tampered=deepcopy(stored);tampered['sources']['agents/policy.py']='tampered';assert not compatible_identity(tampered,current)
                if folder=='s11-j4-integrated':
                    rows=db.execute('select id,report from results order by id').fetchall();assert [r[0] for r in rows]==list(range(cfg.total))
                    for index,raw in rows:
                        report=json.loads(raw);_,decks,seed,first=cfg.job(index)
                        assert report['completed'] and report['error'] is None
                        assert (report['decks'],report['seed'],report['first'],report['versions'])==(list(decks),seed,first,list(cfg.versions))
                        assert report['max_nodes']<=384
                    new_count+=1;games+=len(rows)
                else:old_count+=1
    assert old_count==60 and new_count==(0 if args.retained_only else 6)
    result={'base_commit':base,'unchanged_protected_files':unchanged,'enumerated_dispatch_files':transition,
        'old_DBs_verified':old_count,'new_DBs_verified':new_count,'new_saved_games':games,'all_masks_conditions_integrity_checked':True,
        'arbitrary_source_tamper_rejected':True,'extra_games_for_verification':0}
    write_json(ROOT/('benchmarks/S11_INTEGRATED_RETAINED.json' if args.retained_only else 'benchmarks/S11_INTEGRATED_VERIFICATION.json'),result);print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()

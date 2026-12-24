"""Zero-match verification of final public masks and optional retained local DBs."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
from zipfile import ZipFile

from s12_final import ROOT, BENCH, LOCAL, prepare, read, batches, snapshot
from s12_final_report import summary
from s12_atomic import write_json
from poketcgsim.simulation.batch import identity
from poketcgsim.storage.snapshot import content_hash


def main(local=False, archive=False):
    if archive and local:
        raise ValueError('Archive verification is public-only; materialize sources in an isolated copy for local DB verification')
    plan = read(BENCH/'s12-final-plan.json') if archive else prepare()
    if archive:
        manifest = read(BENCH/'S12_FINAL_SOURCE_ARCHIVE.json')
        path = BENCH/manifest['archive']
        assert manifest['plan_hash'] == content_hash(plan)
        assert sha256(path.read_bytes()).hexdigest() == manifest['archive_sha256']
        with ZipFile(path) as bundle:
            assert set(bundle.namelist()) == set(manifest['files'])
            for name,digest in manifest['files'].items():
                assert not name.startswith('/') and '..' not in name.split('/')
                assert sha256(bundle.read(name)).hexdigest() == digest
            for name,digest in plan['sources'].items():
                assert manifest['files'][name] == digest
    scope = read(BENCH/'s12-final-scope.json')
    analysis = read(BENCH/'s12-final-analysis-freeze.json')
    amendment = read(BENCH/'s12-final-report-label-amendment.json')
    assert analysis['plan_hash'] == content_hash(plan)
    assert analysis['scope_hash'] == content_hash(scope)
    assert sha256((ROOT/'docs/S12_CHAMPION_PLAN.md').read_bytes()).hexdigest() == analysis['plan_document_sha256']
    for name,digest in analysis['sources'].items():
        path = BENCH/name
        if name == 's12_final_report.py':
            assert sha256(path.read_bytes()).hexdigest() == amendment['corrected_sha256']
            path = BENCH/amendment['retained_original']
        assert sha256(path.read_bytes()).hexdigest() == digest
    supplement = read(BENCH/'s12-final-supplement-freeze.json')
    correction = amendment['supplement_compatibility_label_removal']
    assert sha256((BENCH/correction['retained_original']).read_bytes()).hexdigest() == supplement['sha256']
    assert sha256((BENCH/'s12_final_supplement.py').read_bytes()).hexdigest() == correction['corrected_sha256']
    result = read(BENCH/'S12_FINAL_RESULTS.json')
    assert scope['plan_hash'] == result['plan_hash'] == content_hash(plan)
    assert result['physical_allocated_and_recorded_games'] == 11520
    assert result['logical_candidate_views'] == 23040
    views = defaultdict(list); starts=Counter(); decks=Counter()
    for name,cell in plan['aliases'].items():
        batch = result['sanitized_result_batches'][name]
        assert batch['versions'] == cell['versions']
        assert len(batch['outcomes']) == len(batch['state_hashes']) == 720
        config = dict(batches('final',plan))[name] if local else None
        db = None
        if local:
            path=LOCAL/'final'/(name+'.sqlite3')
            db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
            assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
            meta={k:json.loads(v) for k,v in db.execute('select key,value from meta')}
            assert content_hash(meta['identity'])==content_hash(identity(snapshot(),config))
            assert meta['status']=='finished'
            rows=db.execute('select id,report from results order by id').fetchall()
            assert [r[0] for r in rows]==list(range(720))
            assert sha256(path.read_bytes()).hexdigest()==next(v['sha256'] for v in result['verification'] if v['batch']==name)
        try:
            for index,code in enumerate(batch['outcomes']):
                assert code in '01d', code
                seed=1014000+index//30; first=index%2
                pair=plan['pairs'][(index//2)%15]
                winner=None if code=='d' else int(code)
                if db is not None:
                    saved=json.loads(rows[index][1])
                    assert saved['state_hash']==batch['state_hashes'][index]
                    assert saved['winner']==winner and saved['completed'] and saved['error'] is None
                    assert saved['seed']==seed and saved['first']==first and saved['decks']==pair
                report={'decks':pair,'seed':seed,'first':first,'completed':True,'winner':winner}
                for view in cell['views']:
                    r=view['candidate']; side=view['side']
                    views[r].append({'report':report,'side':side,'opponent':view['opponent']})
                    starts[r,first==side]+=1;decks[r,pair[side]]+=1
        finally:
            if db is not None:
                db.close()
    assert set(starts.values())=={2880} and set(decks.values())=={1152}
    for role,rows in views.items():
        assert summary(rows)==result['candidates'][role]['overall']
    old_checks=[]
    if local:
        old=read(BENCH/'S12_SCREENING_RESULTS.json')
        for v in old['verification']:
            path=ROOT/'data/batch_runs/s12-screening/screening'/(v['batch']+'.sqlite3')
            assert sha256(path.read_bytes()).hexdigest()==v['sha256'];old_checks.append(str(path.relative_to(ROOT)))
        for v in old['pilot_verification']:
            path=ROOT/'data/batch_runs/s12-screening/pilot'/(v['batch']+'.sqlite3')
            assert sha256(path.read_bytes()).hexdigest()==v['sha256'];old_checks.append(str(path.relative_to(ROOT)))
        old=read(BENCH/'S12_RETAINED_VERIFICATION.json')
        for name,digest in old['database_hashes'].items():
            assert sha256((ROOT/name).read_bytes()).hexdigest()==digest;old_checks.append(name)
        assert len(old_checks)==100
    out={'schema':'s12-final-zero-match-verification-1','additional_games':0,
         'public_masks_recomputed':11520,'logical_views_recomputed':23040,
         'candidate_first_second_views_each':2880,'candidate_deck_views_each':1152,
         'frozen_source_files':len(plan['sources']), 'independent_DBs_verified':16 if local else None,
         'old_DB_hashes_unchanged':len(old_checks) if local else None,
         'plan_hash':content_hash(plan),'local':local,
         'runtime_source_bytes_verified_from': 'frozen_archive' if archive else 'current_worktree'}
    if local:
        write_json(BENCH/'S12_FINAL_VERIFICATION.json',out)
    print(json.dumps(out))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--local',action='store_true')
    parser.add_argument('--archive',action='store_true')
    args=parser.parse_args();main(args.local,args.archive)

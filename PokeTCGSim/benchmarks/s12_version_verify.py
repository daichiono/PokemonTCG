"""Recompute construction score/win differences from public masks, zero matches."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import argparse
from zipfile import ZipFile

from s12_versions import ROOT, BENCH, prepare, read
from s12_version_report import summary, paired, differences, interval
from s12_atomic import write_json
from poketcgsim.storage.snapshot import content_hash
from statistics import mean


def main(archive=False):
    plan=read(BENCH/'s12-version-plan.json') if archive else prepare()
    if archive:
        manifest=read(BENCH/'S12_VERSION_SOURCE_ARCHIVE.json')
        path=BENCH/manifest['archive']
        assert sha256(path.read_bytes()).hexdigest()==manifest['archive_sha256']
        with ZipFile(path) as bundle:
            assert set(bundle.namelist())==set(manifest['files'])
            for name,digest in manifest['files'].items():
                assert not name.startswith('/') and '..' not in name.split('/')
                assert sha256(bundle.read(name)).hexdigest()==digest
            for name,digest in plan['sources'].items():assert manifest['files'][name]==digest
    result=read(BENCH/'S12_VERSION_RESULTS.json');scope=read(BENCH/'s12-version-scope.json')
    assert result['plan_hash']==scope['plan_hash']==content_hash(plan)
    frozen=read(BENCH/'s12-version-analysis-freeze.json')
    assert frozen['scope_hash']==content_hash(scope) and frozen['plan_hash']==content_hash(plan)
    for name,digest in frozen['sources'].items():
        assert sha256((BENCH/name).read_bytes()).hexdigest()==digest,name
    assert sha256((ROOT/'docs/S12_VERSION_COMPARE_PLAN.md').read_bytes()).hexdigest()==frozen['plan_document_sha256']
    views=defaultdict(list);physical=set();hashes=0
    for name,cell in plan['aliases'].items():
        batch=result['sanitized_result_batches'][name]
        assert batch['AI_versions']==cell['versions'] and batch['pairs']==cell['pairs']
        assert len(batch['outcomes'])==len(batch['state_hashes'])==1728
        for index,code in enumerate(batch['outcomes']):
            assert code in '01d'
            pair=cell['pairs'][(index//2)%36];first=index%2;seed=1014100+index//72
            condition=(tuple(cell['versions']),tuple(pair),first,seed)
            assert condition not in physical;physical.add(condition)
            digest=batch['state_hashes'][index]
            assert len(digest)==64 and set(digest)<=set('0123456789abcdef');hashes+=1
            report={'completed':True,'winner':None if code=='d' else int(code),'decks':pair,'first':first,'seed':seed}
            for view in cell['views']:
                if view['pair']==pair:views[view['focal_version'],view['candidate']].append({**view,'report':report})
    assert len(physical)==hashes==6912 and sum(map(len,views.values()))==7680
    for (version,role),rows in views.items():
        assert len(rows)==960 and sum(r['report']['first']==r['side'] for r in rows)==480
        assert summary(rows)==result['groups'][version+'__'+role]['overall']
    for family,old,new in (('water','water-v1.0','water-v1.1'),('lucario','lucario-v2.1','lucario-v2.2')):
        for role in ('C','F'):
            saved=result['version_comparisons'][family+'__'+role]
            assert paired(views[new,role],views[old,role])==saved['score_difference']
            assert paired(views[new,role],views[old,role],True)==saved['win_difference']
        f=differences(views[new,'F'],views[old,'F']);c=differences(views[new,'C'],views[old,'C'])
        clusters=defaultdict(list)
        for k in f:clusters[k[-1]].append(f[k]-c[k])
        values=[mean(v) for _,v in sorted(clusters.items())]
        saved=result['AI_change_sensitivity_interactions'][family]
        assert 100*mean(values)==saved['F_version_delta_minus_C_version_delta_pt'] and interval(values)==saved['seed_95pct_pt']
    out={'schema':'s12-version-zero-match-verification-1','additional_games':0,
         'unique_physical_conditions_recomputed':6912,'logical_views_recomputed':7680,
         'four_version_by_AI_score_and_win_intervals_recomputed':True,'two_AI_interaction_intervals_recomputed':True,
         'source_bytes_verified_from':'archive' if archive else 'current_worktree','plan_hash':content_hash(plan)}
    if not archive:write_json(BENCH/'S12_VERSION_VERIFICATION.json',out)
    import json
    print(json.dumps(out))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--archive',action='store_true')
    main(parser.parse_args().archive)

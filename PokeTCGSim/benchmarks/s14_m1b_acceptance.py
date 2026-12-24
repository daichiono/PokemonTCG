"""Read-only M1B evidence checks; never run the sizing probe, train or deploy."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
REPO=ROOT.parent
sys.path.insert(0,str(ROOT/'benchmarks'))
from collection_support_acceptance import main as prior_acceptance


def main(write=False):
    protected=['PokeTCGSim/src','PokeTCGSim/tests','PokeTCGSim/pyproject.toml','PokeTCGDashboard','Shared',
               'package.json','pnpm-lock.yaml','wrangler.jsonc','wrangler.production.jsonc']
    retained=[p for p in (ROOT/'benchmarks').glob('S14_*.json') if not p.name.startswith('S14_M1B_')]
    retained += list((ROOT/'docs').glob('S14_M1_*.md'))
    subprocess.run(['git','diff','--quiet','8235645','--',*protected,*[p.relative_to(REPO).as_posix() for p in retained]],cwd=REPO,check=True)
    hashes={p.relative_to(REPO).as_posix():sha256(p.read_bytes()).hexdigest() for p in retained}
    stream=io.StringIO()
    with redirect_stdout(stream):prior_acceptance()
    previous=json.loads(stream.getvalue())
    resources=[]
    for label in ('A','C'):
        data=json.loads((ROOT/f'benchmarks/S14_M1B_RESOURCE_{label}.json').read_text(encoding='utf-8'))
        assert data['scripted_steps']==data['verified_decisions']==120
        assert data['replay_roundtrip_equal'] and data['compression']['decompress_bytes_equal']
        assert data['processes']==1 and not data['Qt_loaded'] and not data['Linux_measured']
        assert data['training_executions']==data['human_records_collected']==data['full_strength_matches']==0
        resources.append({'ai':label,'steps':120,'fixture_seed':data['fixture_seed'],
                          'play_peak_bytes':data['stages_bytes']['after_script']['PeakWorkingSetSize'],
                          'all_peak_bytes':data['stages_bytes']['compression_peak']['PeakWorkingSetSize']})
    model=json.loads((ROOT/'benchmarks/S14_M1B_COST_MODEL.json').read_text(encoding='utf-8'))
    for row in model['storage']:
        t=row['games_month']*row['teacher_MB_game']/1000
        assert row['teacher_GB_month']==round(t,2)
        assert row['VM_with_one_local_backup_GB']==round(10.75+2.6*t,2)
    for row in model['containers_basic_1GiB_4GB']:
        hours=row['games_month']*50/60
        usd=5+max(0,hours-25)*3600*.0000025+max(0,hours*4-200)*3600*.00000007
        assert row['USD_month_before_tax']==round(usd,4)
    names=('LOW_COST_FEASIBILITY','COST_COMPARISON','REVISED_IMPLEMENTATION_PLAN')
    for name in names:
        document=ROOT/f'docs/S14_M1B_{name}.md'
        for target in re.findall(r'\]\(([^)]+)\)',document.read_text(encoding='utf-8')):
            if target.startswith(('https:','http:','#')):continue
            assert (document.parent/target.split('#')[0]).exists(),target
    assert hashes=={p.relative_to(REPO).as_posix():sha256(p.read_bytes()).hexdigest() for p in retained}
    evidence={'schema':'s14-m1b-acceptance-1','baseline_commit':'8235645','mode':'research_design_only',
              'protected_paths_unchanged':protected,'existing_compatibility':previous['existing_compatibility'],
              'prior_evidence_sha256':hashes,'resource_probes':resources,'cost_arithmetic_and_local_links':'passed',
              'Linux_API_connector_measured':False,'training_executions':0,'new_strength_matches':0,
              'human_records_collected':0,'cloud_accounts_or_resources_created':0,'contracts_charges_deployment':False,
              'OS_WSL_Docker_settings_changed':False,'M2_implemented':False,'S12_seconds_unchanged':4955.549,
              'full_regression':'not rerun; existing 403/403 retained from approved GUI, production code unchanged'}
    if write:(ROOT/'benchmarks/S14_M1B_ACCEPTANCE.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(evidence,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

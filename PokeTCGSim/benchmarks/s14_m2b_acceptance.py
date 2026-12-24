"""Read-only compatibility checks for quota preparation. No cloud/matches."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parent;BASELINE='770ac03'
sys.path.insert(0,str(ROOT/'benchmarks'))
from collection_support_acceptance import main as existing_compatibility
from poketcgsim.server.budget import POLICY,empty_control
from poketcgsim.server.common import digest
from poketcgsim.server.service import source_identity


def main(write=False):
    names=subprocess.check_output(['git','ls-tree','-r','--name-only',BASELINE,'--',
        'PokeTCGSim/src','PokeTCGSim/tests','PokeTCGSim/benchmarks','PokeTCGSim/docs','PokeTCGSim/infra',
        'PokeTCGSim/pyproject.toml','PokeTCGSim/server-requirements.lock','PokeTCGSim/server-cloud-requirements.lock',
        'PokeTCGDashboard','Shared','tests','src','migrations','package.json','pnpm-lock.yaml',
        'wrangler.jsonc','wrangler.production.jsonc'],cwd=REPO,text=True).splitlines()
    allowed={'PokeTCGSim/src/poketcgsim/server/'+n for n in ('app.py','__main__.py','cloud_store.py')}
    allowed.add('PokeTCGSim/docs/S14_M2_B_DEPLOYMENT_PLAN.md')
    protected=[n for n in names if n not in allowed]
    subprocess.run(['git','diff','--quiet',BASELINE,'--',*protected],cwd=REPO,check=True)
    hashes={n:sha256((REPO/n).read_bytes()).hexdigest() for n in protected}
    stream=io.StringIO()
    with redirect_stdout(stream):existing_compatibility()
    old=json.loads(stream.getvalue())
    assert hashes=={n:sha256((REPO/n).read_bytes()).hexdigest() for n in protected}
    template=json.loads((ROOT/'infra/cloud-run/budget-control.disabled.json.example').read_text(encoding='utf-8'))
    assert template==empty_control() and template['policy_hash']==digest(POLICY)
    assert POLICY['requests_month']==6000 and POLICY['games_month']==10
    cost=json.loads((ROOT/'benchmarks/S14_M2_B_COST.json').read_text(encoding='utf-8'))
    assert cost['Cloudflare_status']['plan']=='Free' and cost['Cloudflare_status']['current_total_JPY']==0
    assert all(x['fits_1000_model'] for x in cost['typical_10_games_6000_requests'])
    assert cost['stress_planning_envelope']['fits_1000_model']
    assert cost['CF_Paid_if_required']['typical_no_GCP_free_total_JPY']>1000
    document=ROOT/'docs/S14_M2_B_PREPARATION.md'
    for target in re.findall(r'\]\(([^)]+)\)',document.read_text(encoding='utf-8')):
        if target.startswith(('http:','https:','#')):continue
        path=document.parent/target.split('#')[0]
        assert path.exists() or path.name=='S14_M2_B_PREPARATION_RESULTS.json',target
    engine=source_identity()['engine']
    assert engine==json.loads((ROOT/'benchmarks/S14_M2_A2_ACCEPTANCE.json').read_text(encoding='utf-8'))['new_release_identity']['engine']
    result={'schema':'s14-m2b-preparation-acceptance-1','baseline_commit':BASELINE,
        'protected_baseline_files':len(protected),'protected_sha256':sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest(),
        'allowed_baseline_changes':sorted(allowed),'existing_compatibility':old['existing_compatibility'],
        'existing_teacher_archives':old['teacher_archives_found'],'engine_AI_effects_collector_unchanged':True,
        'release_identity':source_identity(),'policy':POLICY,'new_controls_default_disabled':True,
        'Cloudflare_current_cost_source':'User attestation: Free/current 0 JPY, not account API or invoice',
        'total_1000_JPY_model_fits':True,'actual_bill_or_Free_binding_entitlement_verified':False,
        'cloud_resources_billing_production_auth_OS_changes':False,'actual_deployment_started':False,
        'training_executions':0,'new_strength_matches':0,'real_human_records':0,'S12_seconds_unchanged':4955.549}
    if write:(ROOT/'benchmarks/S14_M2_B_ACCEPTANCE.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

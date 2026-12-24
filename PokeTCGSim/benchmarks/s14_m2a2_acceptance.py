"""A2 read-only compatibility/evidence checks; no cloud or match execution."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parent;BASELINE='1328375'
sys.path.insert(0,str(ROOT/'benchmarks'))
from collection_support_acceptance import main as existing_compatibility
from poketcgsim.server.service import source_identity


def main(write=False):
    names=subprocess.check_output(['git','ls-tree','-r','--name-only',BASELINE,'--',
        'PokeTCGSim/src','PokeTCGSim/tests','PokeTCGSim/benchmarks','PokeTCGSim/docs',
        'PokeTCGSim/pyproject.toml','PokeTCGSim/server-requirements.lock','PokeTCGSim/server-cloud-requirements.lock',
        'PokeTCGDashboard','Shared','src','tests','migrations','package.json','pnpm-lock.yaml',
        'wrangler.jsonc','wrangler.production.jsonc'],cwd=REPO,text=True).splitlines()
    allowed={'PokeTCGSim/src/poketcgsim/server/cloud_store.py'}
    protected=[n for n in names if n not in allowed]
    subprocess.run(['git','diff','--quiet',BASELINE,'--',*protected],cwd=REPO,check=True)
    hashes={n:sha256((REPO/n).read_bytes()).hexdigest() for n in protected}
    stream=io.StringIO()
    with redirect_stdout(stream):existing_compatibility()
    old=json.loads(stream.getvalue())
    assert hashes=={n:sha256((REPO/n).read_bytes()).hexdigest() for n in protected}
    probe=json.loads((ROOT/'benchmarks/S14_M2_A2_LOCAL_PROBE.json').read_text(encoding='utf-8'))
    assert probe['capacity']['SQLite_backup_restore_GET_equal'] and probe['capacity']['teacher_choices_replayed']==19
    contract=json.loads((ROOT/'benchmarks/S14_M2_A2_COMPATIBILITY.json').read_text(encoding='utf-8'))
    assert contract['functional_boundaries']==40 and len(contract['fixtures'])==5 and not contract['Qt_loaded']
    cost=json.loads((ROOT/'benchmarks/S14_M2_A2_COST.json').read_text(encoding='utf-8'))
    from s14_m2a2_cost import estimate
    for item in cost['scenarios']+cost['new_CF_Paid_sensitivity']:
        assert item==estimate(item['games_month'],item['mean_request_seconds_assumed'],item['shared_free_allowance_assumed'],item['new_CF_plan_USD'])
    infra=ROOT/'infra/cloud-run'
    service=json.loads((infra/'service.yaml.example').read_text(encoding='utf-8'))
    assert service['metadata']['annotations']['run.googleapis.com/minScale']=='0'
    assert service['metadata']['annotations']['run.googleapis.com/maxScale']=='1'
    assert service['spec']['template']['spec']['containerConcurrency']==1
    role=json.loads((infra/'iam-gcs-runtime.json.example').read_text(encoding='utf-8'))
    assert set(role['includedPermissions'])=={'storage.objects.create','storage.objects.get'}
    binding=json.loads((infra/'worker-binding.json.example').read_text(encoding='utf-8'))['federated_credentials'][0]
    assert binding['provider']=='gcp' and 'target_url' in binding and not {'scopes','subject'}&set(binding)
    schema=json.loads((REPO/'node_modules/wrangler/config-schema.json').read_text(encoding='utf-8'))
    assert 'target_url' in schema['definitions']['GcpFederatedCredential']['properties']
    for name in ('S14_M2_A2_VALIDATION.md','S14_M2_B_DEPLOYMENT_PLAN.md'):
        document=ROOT/'docs'/name
        for target in re.findall(r'\]\(([^)]+)\)',document.read_text(encoding='utf-8')):
            if not target.startswith(('http:','https:','#')):
                # The machine report is being created by this command.
                path=document.parent/target.split('#')[0]
                assert path.exists() or path.name=='S14_M2_A2_VALIDATION.json',target
    summary={'schema':'s14-m2a2-compatibility-acceptance-1','baseline_commit':BASELINE,
        'existing_compatibility':old['existing_compatibility'],'existing_teacher_archives':old['teacher_archives_found'],
        'protected_baseline_files':len(protected),'protected_baseline_sha256':sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest(),
        'allowed_existing_runtime_changes':sorted(allowed),'new_release_identity':source_identity(),
        'original_engine_AI_rules_effects_collector_equal':source_identity()['engine']==json.loads((ROOT/'benchmarks/S14_M2_A_ACCEPTANCE.json').read_text(encoding='utf-8'))['release_identity']['engine'],
        'cost_scenarios_recomputed':len(cost['scenarios'])+len(cost['new_CF_Paid_sensitivity']),
        'config_static_checks':'JSON syntax (valid YAML) parsed locally; placeholders retained; no Cloud Run API validation',
        'Wrangler_target_url_schema_present':True,'local_document_links':'passed',
        'training_executions':0,'new_strength_evaluations':0,'human_teacher_records':0,'S12_seconds_unchanged':4955.549,
        'cloud_resources_billing_production_auth_OS_changes':False,'S14_M2_B_started':False}
    assert summary['original_engine_AI_rules_effects_collector_equal']
    if write:(ROOT/'benchmarks/S14_M2_A2_ACCEPTANCE.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

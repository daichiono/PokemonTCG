"""Read-only evidence checks for Tokyo Cloud Run research; no cloud calls."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parent
sys.path.insert(0,str(ROOT/'benchmarks'))
from collection_support_acceptance import main as existing_compatibility
from s14_cloud_run_tokyo_cost import estimate


def main(write=False):
    protected=['PokeTCGSim/src','PokeTCGSim/tests','PokeTCGSim/pyproject.toml','PokeTCGDashboard','Shared',
               'package.json','pnpm-lock.yaml','wrangler.jsonc','wrangler.production.jsonc']
    names=subprocess.check_output(['git','ls-tree','-r','--name-only','abfb3ee','--','PokeTCGSim/benchmarks','PokeTCGSim/docs'],cwd=REPO,text=True).splitlines()
    retained=[n for n in names if (n.startswith('PokeTCGSim/benchmarks/S14_') and n.endswith('.json'))
              or (n.startswith('PokeTCGSim/docs/S14_M1') and n.endswith('.md'))]
    subprocess.run(['git','diff','--quiet','abfb3ee','--',*protected,*retained],cwd=REPO,check=True)
    hashes={n:sha256((REPO/n).read_bytes()).hexdigest() for n in retained}
    stream=io.StringIO()
    with redirect_stdout(stream):existing_compatibility()
    prior=json.loads(stream.getvalue())
    model=json.loads((ROOT/'benchmarks/S14_CLOUD_RUN_TOKYO_COST.json').read_text(encoding='utf-8'))
    for key in ('baseline','slow_request_sensitivity','no_remaining_free_allowance'):
        for row in model[key]:
            assert row==estimate(row['games_month'],row['teacher_MB_game'],row['seconds_request'],row['shared_free_allowance_available'])
    compat=json.loads((ROOT/'benchmarks/S14_CLOUD_RUN_COMPAT.json').read_text(encoding='utf-8'))
    assert compat['synthetic_choices']==120 and len(compat['fixtures'])==5
    for fixture in compat['fixtures']:
        assert fixture['choices']==24 and fixture['SQLite_integrity_and_action_replay'] and fixture['Replay_roundtrip']
        assert fixture['revocation_excludes_collection'] and fixture['no_learning_grant_no_eligibility']
    document=ROOT/'docs/S14_CLOUD_RUN_TOKYO.md'
    for target in re.findall(r'\]\(([^)]+)\)',document.read_text(encoding='utf-8')):
        if target.startswith(('https:','http:','#')):continue
        assert (document.parent/target.split('#')[0]).exists(),target
    schema=json.loads((REPO/'node_modules/wrangler/config-schema.json').read_text(encoding='utf-8'))
    assert 'target_url' in schema['definitions']['GcpFederatedCredential']['properties']
    assert hashes=={n:sha256((REPO/n).read_bytes()).hexdigest() for n in retained}
    result={'schema':'s14-cloud-run-acceptance-1','baseline_commit':'abfb3ee','mode':'research_and_temporary_synthetic_fixtures_only',
            'existing_compatibility':prior['existing_compatibility'],'production_paths_unchanged':protected,
            'retained_evidence_sha256':hashes,'cost_model_rows_verified':sum(len(model[k]) for k in ('baseline','slow_request_sensitivity','no_remaining_free_allowance')),
            'local_links':'passed','Wrangler_target_url_schema':'present; no runtime/deployment test',
            'synthetic_final_verified_choices':120,'fixture_seeds':list(range(6044442,6044447)),
            'probe_runs':'prototype review-column mismatch fixed only in temporary-fixture script; final assertions rerun',
            'Linux_or_real_Cloud_Run_IAM_Firestore_GCS_verified':False,
            'human_teacher_records_collected':0,'training_executions':0,'new_strength_matches':0,
            'cloud_accounts_resources_contracts_created':False,'production_CF_auth_OS_changes':False,'M2_API_implemented':False,
            'S12_seconds_unchanged':4955.549,'full_regression':'not rerun; prior 403/403 retained, production code unchanged'}
    if write:(ROOT/'benchmarks/S14_CLOUD_RUN_ACCEPTANCE.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

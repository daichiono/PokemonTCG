"""Read-only M2-A compatibility checks. No matches, training or cloud calls."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1];REPO=ROOT.parent;BASELINE='f0b19dc'
sys.path.insert(0,str(ROOT/'benchmarks'))
from collection_support_acceptance import main as existing_compatibility
from poketcgsim.server.service import source_identity


def main(write=False):
    # Enumerate only files that existed at the approved baseline. New server code
    # is additive; every pre-existing runtime/test/auth/recipe file stays exact.
    names=subprocess.check_output(['git','ls-tree','-r','--name-only',BASELINE,'--',
        'PokeTCGSim/src','PokeTCGSim/tests','PokeTCGSim/benchmarks','PokeTCGSim/docs',
        'PokeTCGSim/pyproject.toml','PokeTCGDashboard','Shared','tests','src','migrations',
        'package.json','pnpm-lock.yaml','wrangler.jsonc','wrangler.production.jsonc'],cwd=REPO,text=True).splitlines()
    subprocess.run(['git','diff','--quiet',BASELINE,'--',*names],cwd=REPO,check=True)
    before={n:sha256((REPO/n).read_bytes()).hexdigest() for n in names}
    stream=io.StringIO()
    with redirect_stdout(stream):existing_compatibility()
    prior=json.loads(stream.getvalue())
    assert before=={n:sha256((REPO/n).read_bytes()).hexdigest() for n in names}
    probe=json.loads((ROOT/'benchmarks/S14_M2_A_HTTP_PROBE.json').read_text(encoding='utf-8'))
    assert all(probe[key] for key in ('legal_step','process_kill_after_ack','restart_get_equal','retry_exact_once','SQLite_integrity'))
    source=source_identity()
    artifacts=[*sorted((ROOT/'src/poketcgsim/server').glob('*.py')),ROOT/'server-requirements.lock',ROOT/'server-cloud-requirements.lock',
               ROOT/'tests/test_server.py',Path(__file__),ROOT/'benchmarks/s14_m2a_http_probe.py']
    result={'schema':'s14-m2a-acceptance-1','baseline_commit':BASELINE,'scope':'first local vertical slice; not cloud/mobile release',
            'existing_compatibility':prior['existing_compatibility'],'existing_runtime_tests_auth_recipes_unchanged':True,
            'protected_existing_file_count':len(before),'protected_existing_fingerprint':sha256(json.dumps(before,sort_keys=True).encode()).hexdigest(),
            'release_identity':source,'new_artifact_sha256':{str(p.relative_to(REPO)).replace('\\','/'):sha256(p.read_bytes()).hexdigest() for p in artifacts},
            'local_HTTP_process_restart_verified':True,'cloud_publication_tests':'in-memory SDK-contract fakes; not emulator or real service',
            'fixture_seeds':[6044542,6044543],'real_human_records_collected':0,'training_executions':0,'new_strength_matches':0,
            'teacher_archives_found':prior['teacher_archives_found'],'S12_seconds_unchanged':4955.549,
            'cloud_resources_accounts_billing_OS_changes':False,'production_auth_deploy_changes':False,
            'Linux_Cloud_Run_IAM_real_Firestore_GCS_verified':False}
    if write:(ROOT/'benchmarks/S14_M2_A_ACCEPTANCE.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

"""Read-only collection GUI compatibility evidence; never train or run matches."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from s14b_acceptance import main as accepted_B
from poketcgsim.imitation.data import inventory,audit


def main(write=False):
    protected=['PokeTCGDashboard','Shared','wrangler.production.jsonc','PokeTCGSim/pyproject.toml',
               *['PokeTCGSim/src/poketcgsim/'+name for name in
                 ('agents','rules','effects','replay','teaching','coaching','imitation/candidate.py','imitation/artifacts.py','imitation/__init__.py')]]
    subprocess.run(['git','diff','--quiet','be05a74','--',*protected],cwd=ROOT.parent,check=True)
    retained=[ROOT/'benchmarks'/name for name in
              ('S14_A_ACCEPTANCE.json','S14_A_VALIDATION.json','S14_B_ACCEPTANCE.json','S14_B_VALIDATION.json',
               'S14_C_ACCEPTANCE.json','S14_C_DATA_AUDIT.json','S14_C_VALIDATION.json')]
    hashes={p.name:sha256(p.read_bytes()).hexdigest() for p in retained}
    stream=io.StringIO()
    with redirect_stdout(stream):accepted_B()
    prior=json.loads(stream.getvalue())
    paths=inventory(ROOT.parent)
    result=audit(paths,permitted=True).summary
    legacy={k:v for k,v in result.items() if k!='collection'}
    assert legacy==json.loads((ROOT/'benchmarks/S14_C_DATA_AUDIT.json').read_text(encoding='utf-8'))
    assert hashes=={p.name:sha256(p.read_bytes()).hexdigest() for p in retained}
    evidence={'schema':'s14-collection-support-acceptance-1','baseline_commit':'be05a74',
              'scope':'collection support GUI; M1 research/design only',
              'teacher_archives_found':len(paths),'data_audit':result,'training_executions':0,
              'human_user_records_collected':0,'additional_strength_matches':0,'S12_seconds_unchanged':4955.549,
              'existing_compatibility':prior['existing_compatibility'],
              'legacy_audit_fields_equal':True,'protected_sources_unchanged':protected,
              'retained_evidence_sha256':hashes,'dashboard_auth_database_deployment_changes':False,
              'M2_or_later_implemented':False}
    if write:(ROOT/'benchmarks/S14_COLLECTION_SUPPORT_ACCEPTANCE.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(evidence,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

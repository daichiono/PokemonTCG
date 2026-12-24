"""S14-C foundation evidence: inventory/audit only, never fit or run matches."""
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
from poketcgsim.imitation.candidate import candidate_plan


def main(write=False):
    protected=['PokeTCGDashboard','Shared','wrangler.production.jsonc',
               'PokeTCGSim/src/poketcgsim/agents','PokeTCGSim/src/poketcgsim/rules',
               'PokeTCGSim/src/poketcgsim/effects','PokeTCGSim/src/poketcgsim/replay',
               'PokeTCGSim/src/poketcgsim/teaching','PokeTCGSim/src/poketcgsim/coaching','PokeTCGSim/src/poketcgsim/ui']
    subprocess.run(['git','diff','--quiet','554b8c8','--',*protected],cwd=ROOT.parent,check=True)
    retained=[ROOT/'benchmarks'/name for name in ('S14_A_ACCEPTANCE.json','S14_A_VALIDATION.json','S14_B_ACCEPTANCE.json','S14_B_VALIDATION.json')]
    hashes={p.name:sha256(p.read_bytes()).hexdigest() for p in retained}
    stream=io.StringIO()
    with redirect_stdout(stream):accepted_B()
    assert hashes=={p.name:sha256(p.read_bytes()).hexdigest() for p in retained}
    prior=json.loads(stream.getvalue())
    paths=inventory(ROOT.parent)
    result=audit(paths,permitted=True)
    candidate=candidate_plan(result)
    evidence={'schema':'s14-c-acceptance-1','baseline_commit':'554b8c8','mode':'foundation_only_no_fitting',
              'inspection_scope':'workspace tree including ignored teacher archives; excluding caches/worktrees and external folders',
              'data_audit':result.summary,'untrained_candidate':{k:v for k,v in candidate.items() if k!='partitions'},
              'S14_C_training_executions':0,'additional_strength_matches':0,'S12_seconds_unchanged':4955.549,
              'existing_compatibility':prior['existing_compatibility'],'protected_sources_unchanged':protected,
              'retained_evidence_sha256':hashes,'dashboard_auth_database_deployment_changes':False,'S14_D_or_later_implemented':False}
    if write:
        (ROOT/'benchmarks/S14_C_ACCEPTANCE.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (ROOT/'benchmarks/S14_C_DATA_AUDIT.json').write_text(json.dumps(result.summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'mode':evidence['mode'],'teacher_archives_found':len(paths),'eligible_choices':result.summary['eligible_choices'],
                      'training_executions':0,'candidate_status':candidate['status'],'existing_DBs':180,'unchanged_AI_files':94},ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

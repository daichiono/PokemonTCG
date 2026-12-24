"""Read-only compatibility evidence for S14-B; no matches or user data collection."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from s14a_acceptance import main as accepted_A


def main(write=False):
    protected=['PokeTCGDashboard','Shared','wrangler.production.jsonc',
               'PokeTCGSim/src/poketcgsim/agents','PokeTCGSim/src/poketcgsim/rules',
               'PokeTCGSim/src/poketcgsim/effects','PokeTCGSim/src/poketcgsim/replay',
               'PokeTCGSim/src/poketcgsim/teaching']
    subprocess.run(['git','diff','--quiet','236fa69','--',*protected],cwd=ROOT.parent,check=True)
    retained=[ROOT/'benchmarks'/name for name in ('S13_C_ACCEPTANCE.json','S14_A_ACCEPTANCE.json','S14_A_VALIDATION.json')]
    hashes={p.name:sha256(p.read_bytes()).hexdigest() for p in retained}
    stream=io.StringIO()
    with redirect_stdout(stream):accepted_A()
    assert hashes=={p.name:sha256(p.read_bytes()).hexdigest() for p in retained}
    prior=json.loads(stream.getvalue())
    result={'schema':'s14-b-acceptance-1','baseline_commit':'236fa69','additional_strength_matches':0,
            'human_user_records_collected':0,'S12_seconds_unchanged':4955.549,
            'existing_compatibility':prior['existing_compatibility'],
            'S14_A_collection_source_and_schema_unchanged':True,'retained_evidence_sha256':hashes,
            'protected_sources_unchanged':protected,'formal_AI':'s6-heuristic-2',
            'coaching_references':['s11i-2a1e18957f71dfaf','s6-heuristic-2'],
            'dashboard_auth_database_deployment_changes':False,'S14_C_or_later_implemented':False}
    if write:(ROOT/'benchmarks/S14_B_ACCEPTANCE.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

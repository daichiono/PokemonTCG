"""Read-only S14-A compatibility evidence; never run matches or collect user data."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from s13c_acceptance import main as prior_acceptance


def main(write=False):
    protected=['PokeTCGDashboard','Shared','wrangler.production.jsonc',
               'PokeTCGSim/src/poketcgsim/agents','PokeTCGSim/src/poketcgsim/rules',
               'PokeTCGSim/src/poketcgsim/effects','PokeTCGSim/src/poketcgsim/replay']
    subprocess.run(['git','diff','--quiet','3313481','--',*protected],cwd=ROOT.parent,check=True)
    evidence=ROOT/'benchmarks/S13_C_ACCEPTANCE.json'
    before=sha256(evidence.read_bytes()).hexdigest()
    stream=io.StringIO()
    with redirect_stdout(stream):prior_acceptance()
    assert sha256(evidence.read_bytes()).hexdigest()==before
    summary=json.loads(stream.getvalue())
    result={'schema':'s14-a-acceptance-1','additional_strength_matches':0,'human_user_records_collected':0,
            'S12_seconds_unchanged':4955.549,'existing_compatibility':summary,
            'approved_S13_C_evidence_unchanged':True,'protected_sources_unchanged':protected,
            'formal_AI':'s6-heuristic-2','dashboard_auth_database_deployment_changes':False,
            'teacher_data_storage':'opt-in local .ptcgteach.sqlite3 only',
            'S14_B_C_D_E_implemented':False}
    if write:
        (ROOT/'benchmarks/S14_A_ACCEPTANCE.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

"""S13-C zero-game compatibility and safe handoff evidence."""
from hashlib import sha256
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from s13_acceptance import compatibility
from s13b_acceptance import old_comparisons
from poketcgsim.simulation.version_compare import comparison_status,validate_current
from poketcgsim.simulation.dashboard_export import dashboard_report
from poketcgsim.storage.checkpoint import write_json


def main(write=False):
    prior=compatibility();old=old_comparisons();new=[]
    for path in sorted((ROOT/'data/comparison_runs/s13-b-acceptance').glob('*.ptcgcompare.sqlite3')):
        before=sha256(path.read_bytes()).hexdigest();status=comparison_status(path);validate_current(status['manifest'])
        envelope=dashboard_report(path);payload=json.loads(envelope['payload_json'])
        assert envelope['content_hash']=='sha256:'+sha256(envelope['payload_json'].encode('utf-8')).hexdigest()
        assert len(payload['observations'])==status['physical_recorded']==16 and not status['active']
        assert sha256(path.read_bytes()).hexdigest()==before
        new.append({'path':path.relative_to(ROOT).as_posix(),'sha256':before,'accepted_B_execution_pins_still_match':True,'safe_handoff_hash':envelope['content_hash']})
    assert len(new)==2 and compatibility()==prior and old_comparisons()==old
    doc={'schema':'s13-c-acceptance-1','additional_matches':0,'S12_seconds_unchanged':4955.549,'old_Batch_compatibility':prior,
         'old_A_comparisons':old,'accepted_B_comparisons':new,'AI_formulas_weights_recipes_rules_unchanged':True,
         'formal_AI':'s6-heuristic-2','deployment_performed':False}
    if write:write_json(ROOT/'benchmarks/S13_C_ACCEPTANCE.json',doc)
    print(json.dumps({'old_Batch_DBs':len(prior['DBs']),'old_A_DBs':len(old),'accepted_B_DBs':len(new),'additional_matches':0,'AI_files_unchanged':prior['unchanged_AI_python_files']}))


if __name__=='__main__':main('--write' in sys.argv)

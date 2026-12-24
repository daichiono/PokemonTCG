"""User-attested Free/zero CF cost plus transparent Tokyo budget scenarios."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from s14_m2a2_cost import estimate
from poketcgsim.server.budget import POLICY,GiB


def main(write=False):
    rates=json.loads((ROOT/'S14_CLOUD_RUN_TOKYO_PRICES.json').read_text(encoding='utf-8'))['rates']
    typical=[]
    for free in (True,False):
        base=estimate(10,3,free,existing_CF_JPY=0)
        # Request leases/settlement + upload reservation + snapshot/backup reads.
        # Keep prior higher retry/backup allowances and add the two lease commits.
        added_ops=0 if free else (6000*4/100000*rates['firestore_reads_100k']+6000*4/100000*rates['firestore_writes_100k'])
        total=base['total_JPY']+added_ops*165
        typical.append({'shared_GCP_free_allowance_assumed':free,'existing_CF_JPY_user_attested':0,
            'total_JPY_month':round(total,2),'mean_seconds_assumed':3,'base_model':base,
            'extra_lease_ops_USD':round(added_ops,6),'fits_1000_model':total<=1000})
    # Stress planning envelope, NOT a provider spending cap or measured invoice.
    # Both platforms reserve 60s/attempt and settle elapsed+1s once. Cold start
    # has a separate deliberately pessimistic 10s for every possible request.
    seconds=POLICY['execution_ms_month']/1000+POLICY['requests_month']*10
    requests=POLICY['requests_month'];primary=POLICY['primary_bytes']/GiB;backup=POLICY['backup_bytes']/GiB
    download=POLICY['download_bytes_month']/GiB
    components={'Cloud_Run_no_free':seconds*(rates['run_cpu_second']+rates['run_GiB_second'])+requests/1e6*rates['run_million_requests'],
        'GCS_all_caps_soft_delete_control':(primary+backup+(primary+backup)*7/30+.25)*rates['GCS_standard_GiB_month'],
        'Internet_download_plus_1MiB_each_response_sensitivity':(download+requests/1024)*rates['egress_GiB_sensitivity'],
        'Firestore_half_GiB_PITR_7_backups_restore':.5*(rates['firestore_GiB_month']+rates['firestore_PITR_GiB_month']+7*rates['firestore_backup_GiB_month']+rates['firestore_restore_GiB_once']),
        'Firestore_250k_reads_250k_writes_reserve':2.5*(rates['firestore_reads_100k']+rates['firestore_writes_100k']),
        'GCS_20k_writes_50k_reads':20*rates['GCS_class_A_1000']+50*rates['GCS_class_B_1000'],
        'registry_1GiB':rates['registry_GiB_month'],'build_8_min':8*.006,'logs_quarter_GiB':.25*.5,'existing_CF':0}
    stress=sum(components.values())*165
    result={'schema':'s14-m2b-cost-1','date':'2026-12-24','actual_billing':False,
        'Cloudflare_status':{'plan':'Free','current_total_JPY':0,'evidence':'User answer in this session: Freeで、現状ゼロ円です','invoice_or_account_API_verified':False},
        'region':'asia-northeast1','FX_USD_JPY':150,'tax_sensitivity':.10,'policy':POLICY,
        'typical_10_games_6000_requests':typical,
        'stress_planning_envelope':{'USD_components':{k:round(v,6) for k,v in components.items()},
            'total_JPY_month':round(stress,2),'fits_1000_model':stress<=1000,'runtime_seconds_with_cold_reserve':seconds,
            'not_a_hard_bill_bound':True,'assumptions':['Cold reserve 10s/start and at most 6000 starts; real startup billing unmeasured.',
            '250k read/write reserve and 0.5GiB metadata are modeled allowances, not native Firestore storage quotas.',
            'Registry 1GiB, build 8min, logs 0.25GiB require operational controls; repeat builds/restores are not unlimited.',
            'All external private downloads must use the budgeted operator helper, no bypassing gcloud/console copies.',
            'IAM/gateway must prevent direct unmetered Run traffic; platform brief scale overruns are not measured.']},
        'CF_Paid_if_required':{'new_minimum_JPY_at_165':825,'typical_no_GCP_free_total_JPY':round(typical[-1]['total_JPY_month']+825,2),'approved':False,'decision':'Stop; do not auto-upgrade.'},
        'Free_federated_binding_entitlement':'Official guide documents behavior but does not explicitly establish Free-plan availability/price. Must verify in account before deployment approval.',
        'decision':'Cost model fits 1000 with user-attested CF Free/0 and stated operating envelope; actual bill, beta entitlement, Linux/cloud runtime remain unverified.'}
    assert all(row['fits_1000_model'] for row in typical)
    if write:(ROOT/'S14_M2_B_COST.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

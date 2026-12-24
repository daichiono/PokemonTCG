"""Revised all-history storage model; assumptions are not a billing cap."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent


def estimate(games,seconds,free_available,CF_extra=0,existing_CF_JPY=None):
    rates=json.loads((ROOT/'S14_CLOUD_RUN_TOKYO_PRICES.json').read_text(encoding='utf-8'))['rates']
    sample=json.loads((ROOT/'S14_M2_A2_LOCAL_PROBE.json').read_text(encoding='utf-8'))['capacity']
    commits=300;requests=games*600
    # Full Replay at every boundary: model quadratic cumulative growth, plus
    # 50% guard for an unrepresentative 45-boundary scripted fixture.
    game_bytes=sample['gzip_bytes_sum']*(commits/sample['boundaries'])**2*1.5
    primary=games*game_bytes/2**30;backup=primary*1.35;soft=(primary+backup)*7/30
    active=requests*seconds+games*30
    cpu=max(0,active-(rates['run_free_cpu_seconds'] if free_available else 0))
    memory=max(0,active-(rates['run_free_GiB_seconds'] if free_available else 0))
    run=cpu*rates['run_cpu_second']+memory*rates['run_GiB_second']+max(0,requests-(rates['run_free_requests'] if free_available else 0))/1e6*rates['run_million_requests']
    database=.1+games*4/1024
    # Includes future strongly-consistent admission counters, retries and backup
    # scans; these quotas are a deployment prerequisite, not implemented here.
    reads=games*2400;writes=games*1800
    db_ops=(max(0,reads-(50000*30 if free_available else 0))/1e5*rates['firestore_reads_100k']
            +max(0,writes-(20000*30 if free_available else 0))/1e5*rates['firestore_writes_100k'])
    egress=(backup+games*9/1024)*rates['egress_GiB_sensitivity']
    components={'Cloud_Run':run,'Firestore_ops_with_admission_and_backup_reserve':db_ops,
        'Firestore_live':max(0,database-(1 if free_available else 0))*rates['firestore_GiB_month'],
        'Firestore_PITR':database*rates['firestore_PITR_GiB_month'],
        'Firestore_7_daily_backups':database*7*rates['firestore_backup_GiB_month'],
        'GCS_primary_backup_soft_delete':(primary+backup+soft+.25)*rates['GCS_standard_GiB_month'],
        'GCS_operations':games*commits*1.35/1000*rates['GCS_class_A_1000']+games*1200/1000*rates['GCS_class_B_1000'],
        'incremental_PC_backup_download_egress_sensitivity':egress,
        'Artifact_Registry':(1-(.5 if free_available else 0))*rates['registry_GiB_month'],
        'Cloud_Build_8_min':0 if free_available else 8*.006,
        'Logging_quarter_GiB':0 if free_available else .25*.50,
        'one_restore_month_reserve':database*rates['firestore_restore_GiB_once'],
        'CF_new_plan_if_required':CF_extra}
    delta=sum(components.values())*165
    return {'games_month':games,'requests_month':requests,'mean_request_seconds_assumed':seconds,
            'shared_free_allowance_assumed':free_available,'new_CF_plan_USD':CF_extra,
            'projected_gzip_MiB_game':round(game_bytes/2**20,3),'GCS_primary_GiB':round(primary,4),
            'GCS_backup_GiB':round(backup,4),'GCS_soft_delete_reserve_GiB':round(soft,4),
            'within_initial_design_caps':requests<=20000 and games<=30 and primary<=20 and backup<=27,
            'USD_components':{k:round(v,6) for k,v in components.items()},'additional_JPY_at_165':round(delta,2),
            'existing_CF_JPY':existing_CF_JPY,'total_JPY':None if existing_CF_JPY is None else round(delta+existing_CF_JPY,2),
            'maximum_existing_CF_JPY_for_target':round(1000-delta,2),'total_1000_JPY_demonstrated':existing_CF_JPY is not None and delta+existing_CF_JPY<=1000}


def main(write=False):
    result={'schema':'s14-m2a2-cost-1','date':'2026-12-24','region':'asia-northeast1','actual_billing':False,
        'rate_source':'retained same-day official Tokyo rows S14_CLOUD_RUN_TOKYO_PRICES.json; price pages revisited',
        'FX_USD_JPY':150,'tax_sensitivity':.10,'run':'request-based 1 vCPU/1 GiB; min0/max1; startup boost disabled',
        'assumptions':{'commits_game':300,'requests_game':600,'cold_start_reserve_seconds_game':30,
            'payload_model':'45-boundary local fixture cumulative gzip bytes * (300/45)^2 * 1.5; not full-game measurement',
            'retention':'one month accumulation; no automatic cleanup or retention guarantee',
            'backup':'one incremental copy of each published object; base64/manifest 1.35x; 7d soft-delete reserve; one logical restore',
            'egress':'all incremental PC backup bytes + 9 MiB/game at $0.12/GiB; route/real JPY SKU unverified',
            'excluded':'paid NAT/LB/SQL/domain/Secret scanning/CMEK not in proposed resources; none silently enabled',
            'C0':'existing Cloudflare cost unknown; total cannot be established from additional cost alone'},
        'scenarios':[estimate(n,t,f) for n in (10,30,90) for t in (1,3,5,60) for f in (True,False)],
        'new_CF_Paid_sensitivity':[estimate(30,3,False,5)],
        'old_157_yen_model_applicability':'Not applicable to current full-Replay-per-commit storage. Old evidence retained unchanged.',
        'alerts_are_not_caps':True,'max_instances_is_not_spending_cap':True,
        'daily_free_quota_note':'Even spreading assumed. Design daily 1800 requests still needs real operation-count measurement and burst reserve.',
        'decision':'Conditional 30-games/month trial design only; verify C0/CF plan, Linux latency/memory and enforce admission/storage reservations before human traffic.'}
    if write:(ROOT/'S14_M2_A2_COST.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

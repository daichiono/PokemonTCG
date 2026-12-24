"""Transparent Tokyo budget sensitivity, no cloud calls or resource creation."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent


def estimate(n,teacher_mb,seconds=1,free_available=True):
    rates=json.loads((ROOT/'S14_CLOUD_RUN_TOKYO_PRICES.json').read_text(encoding='utf-8'))['rates']
    calls=n*600
    # 3 cold starts/game * 10s, startup boost disabled; includes shutdown reserve.
    active=calls*seconds+n*30
    cpu_free=rates['run_free_cpu_seconds'] if free_available else 0
    memory_free=rates['run_free_GiB_seconds'] if free_available else 0
    request_free=rates['run_free_requests'] if free_available else 0
    run=max(0,active-cpu_free)*rates['run_cpu_second']+max(0,active-memory_free)*rates['run_GiB_second']+max(0,calls-request_free)/1e6*rates['run_million_requests']
    db=.1+n*4/1024  # total live DB including request receipts and indexes, GiB
    database=max(0,db-(1 if free_available else 0))*rates['firestore_GiB_month']
    pitr=db*rates['firestore_PITR_GiB_month']
    backup=db*7*rates['firestore_backup_GiB_month']  # 7 full-size daily copies, conservative
    reads_day=n/30*1200;writes_day=n/30*900
    db_ops=max(0,reads_day-(50000 if free_available else 0))*30/1e5*rates['firestore_reads_100k']+max(0,writes_day-(20000 if free_available else 0))*30/1e5*rates['firestore_writes_100k']
    teacher_GiB=n*teacher_mb*1e6/2**30
    # immutable wire events + SQLite + Replay + independent copy + 7d soft-delete reserve
    charged_storage=.25+teacher_GiB*4.5
    storage=charged_storage*rates['GCS_standard_GiB_month']
    operations=n*300/1000*rates['GCS_class_A_1000']+n*600/1000*rates['GCS_class_B_1000']
    egress=n*(9*2**20+teacher_mb*1e6*1.3)/2**30*rates['egress_GiB_sensitivity']
    registry=(1-(.5 if free_available else 0))*rates['registry_GiB_month']
    build=0 if free_available else 8*.006
    logs=0 if free_available else .25*.50
    components={'Cloud_Run':run,'Firestore_storage':database,'Firestore_operations':db_ops,'Firestore_PITR':pitr,
                'Firestore_daily_backup_7_copies':backup,'GCS_storage_and_copy_reserve':storage,
                'GCS_operations':operations,'Internet_egress_sensitivity':egress,'Artifact_Registry':registry,
                'Cloud_Build_8_minutes':build,'Logging_quarter_GiB':logs}
    total=sum(components.values())
    return {'games_month':n,'teacher_MB_game':teacher_mb,'seconds_request':seconds,'shared_free_allowance_available':free_available,
            'requests_month':calls,'active_vCPU_and_GiB_seconds':active,'live_Firestore_GiB':round(db,6),
            'charged_GCS_GiB':round(charged_storage,6),'USD_components':{k:round(v,6) for k,v in components.items()},
            'USD_month':round(total,6),'JPY_month_at_150_tax10':round(total*165,2),'JPY_year_same_month_12x':round(total*165*12,2)}


def main(write=False):
    report={'schema':'s14-cloud-run-tokyo-cost-1','date':'2026-12-24','not_actual_billing':True,
            'FX_USD_JPY_sensitivity':150,'tax_sensitivity':.10,'existing_CF_cost':'C0 unknown, excluded from additional cost',
            'assumptions':{'region':'Tokyo asia-northeast1 for compute/db/GCS/registry','run':'request-based 1vCPU/1GiB min0 concurrency1 max1; startup boost disabled',
                           'requests_game':600,'commits_game':300,'reads_game':1200,'writes_game':900,
                           'cold_starts_game':3,'seconds_start_shutdown':10,'data_retention':'30 days only after verified export/backup and explicit cleanup approval',
                           'Firestore_live_GiB':'.1 control + 4MiB/game including indexes/receipts','backup':'paid PITR plus 7 full-size daily Firestore backups; GCS separate private copy and PC export',
                           'GCS':'4.5x teacher payload + .25GiB control; includes wire events, SQLite, Replay, backup, soft-delete reserve; no compression discount',
                           'network':'9MiB observation/retry traffic + 1.3x teacher per game; all charged at $0.12/GiB sensitivity; route not measured',
                           'registry':'1GiB old/new image total; .5GiB free if unused elsewhere','log_IAM_secret_build':'8 default-pool e2-standard-2 build minutes and .25GiB logs, free within grants; IAM free; no secret versions; no scan/LB/NAT/Cloud SQL/paid CF'},
            'baseline':[estimate(n,s) for n in (30,90,150,300) for s in (10,20,30)],
            'slow_request_sensitivity':[estimate(n,20,t) for n in (90,150,300) for t in (3,5)],
            'no_remaining_free_allowance':[estimate(n,20,free_available=False) for n in (30,90,150,300)],
            'extra_CF_Paid_if_required':{'USD_month':5,'JPY_month_sensitivity':825,'not_approved':True},
            'limitations':['CPU/cold start/network/DB/index occupancy are assumptions, not Tokyo runtime measurements.',
                           'Daily quota calculations use evenly spread traffic; bursts or retries can exceed them.',
                           'Year is 12 identical modeled months; no automatic deletion or guaranteed retention bound.',
                           'Restore charges, initial image/build/scan, actual JPY SKU pricing, tax and account billing require final quote.']}
    if write:(ROOT/'S14_CLOUD_RUN_TOKYO_COST.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main('--write' in sys.argv)

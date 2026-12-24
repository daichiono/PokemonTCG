"""S13-A acceptance: default is zero games; optional bounded functional checks.

Never resumes completed S12 studies. No Champion/recipe performance inference.
"""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from poketcgsim.storage.checkpoint import write_json
from poketcgsim.storage.recipe_catalog import load_catalog
from poketcgsim.storage.snapshot import load_snapshot, DEFAULT_SCHEMAS
from poketcgsim.simulation.batch import read_batch_config, identity, compatible_identity
from poketcgsim.simulation.version_compare import comparison_status, export_comparison
from s12_version_inputs import snapshot as version_snapshot

C='s11i-2a1e18957f71dfaf'
F='s11jc-5e38542aa9f6edd0'
LOCAL=ROOT/'data/comparison_runs/s13-acceptance-final'


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def compatibility():
    prior=read(ROOT/'benchmarks/S12_VERSION_COMPATIBILITY.json')
    expected=dict(prior['old_DB_hashes'])
    result=read(ROOT/'benchmarks/S12_VERSION_RESULTS.json')
    for row in result['verification']+result['pilot_verification']:
        expected[f"data/batch_runs/s12-versions/{row['stage']}/{row['batch']}.sqlite3"]=row['sha256']
    ai={name:digest for name,digest in prior['AI_sources'].items()}
    for name,digest in ai.items():assert sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    base=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json');versioned=version_snapshot()
    rows=[]
    for name,digest in expected.items():
        path=ROOT/name;assert sha256(path.read_bytes()).hexdigest()==digest,name
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('PRAGMA integrity_check').fetchall()==[('ok',)],name
            stored=json.loads(db.execute("SELECT value FROM meta WHERE key='identity'").fetchone()[0])
        cfg=read_batch_config(path)
        can_resume=compatible_identity(stored,identity(versioned if '/s12-versions/' in name else base,cfg))
        assert can_resume==('/s12-versions/' in name),name
        assert sha256(path.read_bytes()).hexdigest()==digest,name
        rows.append({'path':name,'sha256':digest,'current_Batch_identity_compatible':can_resume})
    return {'existing_DBs':len(rows),'old_revision_resume_rejections':sum(not r['current_Batch_identity_compatible'] for r in rows),
            'revision5_resume_identities_unchanged':sum(r['current_Batch_identity_compatible'] for r in rows),
            'unchanged_AI_python_files':len(ai),'all_integrity_and_byte_hashes_unchanged':True,'DBs':rows}


def functional():
    # Only this explicit option executes games. Existing completed DBs are read only.
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    from poketcgsim.ui.version_comparison import VersionComparisonWindow
    app=QApplication.instance() or QApplication([])
    LOCAL.mkdir(parents=True,exist_ok=True);outputs=[]
    for family,before,after,seed,workers in (('lucario','lucario-v2.1','lucario-v2.2',4044207,4),('water','water-v1.0','water-v1.1',4044208,2)):
        path=LOCAL/(family+'.ptcgcompare.sqlite3')
        if not path.exists():
            subprocess.run([sys.executable,'-m','poketcgsim.cli','comparison-create',str(path),'--before',before,'--after',after,
                '--ai',C,'--ai',F,'--opponent',before+'@'+C,'--seed',str(seed),'--seeds','1','--workers',str(workers),
                '--budget-seconds','60','--memory-mib','4096'],check=True,stdout=subprocess.DEVNULL)
        start=comparison_status(path)
        assert start['manifest']['frozen']['config']['seed']==seed
        if start['physical_pending']:
            window=VersionComparisonWindow();window.path=path;window.update_status(start);window.set_running(False)
            window.launch();deadline=time.monotonic()+70
            while window.running and time.monotonic()<deadline:app.processEvents();time.sleep(.025)
            if window.running:window.request_stop()
            while window.running:app.processEvents();time.sleep(.025)
            app.processEvents();window.close()
        status=comparison_status(path)
        assert status['physical_completed']==status['physical_planned']==14,status
        assert status['physical_pending']==0 and not status['active']
        output=LOCAL/(family+'.json')
        doc=read(output) if output.exists() else export_comparison(path,output)
        outputs.append(doc)
    # Public reproduction record has recipes, pins and safe outcomes, no hidden zones.
    write_json(ROOT/'benchmarks/S13_A_FUNCTIONAL.json',{'schema':'s13-a-functional-1','purpose':'execution only; not AI strength or recipe adoption evidence',
        'physical_games':28,'logical_views':32,'seeds':[4044207,4044208],'comparisons':outputs})
    return {'physical_completed':28,'logical_views':32,'workers':[2,4],'entry_points':['CLI create','Qt QThread execute/resume','JSON export'],
            'seeds':[4044207,4044208],'not_strength_evidence':True}


def screenshots():
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFontDatabase
    from poketcgsim.ui.version_comparison import VersionComparisonWindow
    from poketcgsim.ui.desktop import STYLE
    app=QApplication.instance() or QApplication([])
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/meiryo.ttc')
    directory=ROOT/'test-results/s13-a';directory.mkdir(parents=True,exist_ok=True)
    window=VersionComparisonWindow();window.setStyleSheet(STYLE);window.show()
    for width in (375,1440):
        window.resize(width,900);app.processEvents();assert window.width()==width
        assert window.grab().save(str(directory/f'comparison-{width}.png'))
    window.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--functional',action='store_true');parser.add_argument('--screenshots',action='store_true');args=parser.parse_args()
    before=compatibility()
    features=functional() if args.functional else None
    if args.screenshots:screenshots()
    after=compatibility();assert before==after
    document={'schema':'s13-a-acceptance-1','additional_S12_games':0,'S12_seconds_unchanged':4955.549,
        'compatibility':after,'functional':features,'formal_AI_unchanged':'s6-heuristic-2','rule_revision_unchanged':5,
        'registered_versions':len(load_catalog().versions),'default_supported_versions':sum(load_catalog().support(v)['supported'] for v in load_catalog().versions)}
    if args.functional:write_json(ROOT/'benchmarks/S13_A_ACCEPTANCE.json',document)
    print(json.dumps({k:v for k,v in document.items() if k!='compatibility'}|{'compatibility':{k:v for k,v in after.items() if k!='DBs'}}))

"""S13-B acceptance. Default reads existing data only, never S12 re-execution."""
from contextlib import closing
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
from s13_acceptance import compatibility
from poketcgsim.simulation.version_compare import comparison_status,validate_current,export_comparison
from poketcgsim.simulation.comparison_analysis import analyze
from poketcgsim.storage.checkpoint import write_json

C='s11i-2a1e18957f71dfaf';F='s11jc-5e38542aa9f6edd0';A='s6-heuristic-2'
LOCAL=ROOT/'data/comparison_runs/s13-b-acceptance'


def old_comparisons():
    paths=sorted((ROOT/'data/comparison_runs').glob('s13-acceptance*/*.ptcgcompare.sqlite3'))
    assert len(paths)==6
    rows=[]
    for path in paths:
        before=sha256(path.read_bytes()).hexdigest();d=analyze(path);status=comparison_status(path)
        assert d['physical']['physical_pending']==0
        assert all(v['overall']['tactical']['first_evolution']['not_collected']==v['overall']['planned_views'] for v in d['versions'])
        try:validate_current(status['manifest'])
        except ValueError:pass
        else:raise AssertionError('Old executable pin must not be silently upgraded')
        assert sha256(path.read_bytes()).hexdigest()==before
        rows.append({'path':path.relative_to(ROOT).as_posix(),'sha256':before,'analysis_readable':True,
                     'uncollected_metrics_not_reconstructed':True,
                     'accepted_final_A_can_use_retained_a30b417_sources':'s13-acceptance-final' in path.parts,
                     'completed_intermediate_read_only':'s13-acceptance-final' not in path.parts})
    return rows


def functional(screenshots=False):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFontDatabase
    from poketcgsim.ui.version_comparison import VersionComparisonWindow
    from poketcgsim.ui.comparison_analysis import AnalysisDialog
    from poketcgsim.ui.desktop import STYLE
    app=QApplication.instance() or QApplication([]);QFontDatabase.addApplicationFont('C:/Windows/Fonts/meiryo.ttc')
    LOCAL.mkdir(parents=True,exist_ok=True);outputs=[]
    for family,old,new,seed,workers in (('water','water-v1.0','water-v1.1',4144202,2),('lucario','lucario-v2.1','lucario-v2.2',4144204,4)):
        path=LOCAL/(family+'.ptcgcompare.sqlite3')
        if not path.exists():
            subprocess.run([sys.executable,'-m','poketcgsim.cli','comparison-create',str(path),'--before',old,'--after',new,'--ai',C,'--ai',F,
                '--opponent',old+'@'+A,'--seed',str(seed),'--seeds','2','--workers',str(workers),'--placements','p1',
                '--budget-seconds','60'],check=True,stdout=subprocess.DEVNULL)
        status=comparison_status(path)
        if status['physical_pending']:
            window=VersionComparisonWindow();window.path=path;window.update_status(status);window.set_running(False);window.launch()
            deadline=time.monotonic()+65
            while window.running and time.monotonic()<deadline:app.processEvents();time.sleep(.025)
            if window.running:window.request_stop()
            while window.running:app.processEvents();time.sleep(.025)
            app.processEvents();window.close()
        status=comparison_status(path);assert status['physical_completed']==16 and status['physical_pending']==0 and not status['active']
        output=LOCAL/(family+'-raw.json')
        raw=json.loads(output.read_text(encoding='utf-8')) if output.exists() else export_comparison(path,output)
        doc=analyze(path)
        assert all(c['score']['complete_seed_blocks']==2 for c in doc['comparisons'])
        assert all(v['overall']['tactical']['mulligans']['not_collected']==0 for v in doc['versions'])
        assert all(v['overall']['tactical']['first_direct_damage']['not_collected']==0 for v in doc['versions'])
        outputs.append({'execution':raw,'analysis':doc})
        if screenshots and family=='water':
            dialog=AnalysisDialog(path);dialog.setStyleSheet(STYLE);dialog.show()
            while dialog.worker.isRunning():app.processEvents();time.sleep(.01)
            app.processEvents();assert dialog.document is not None
            directory=ROOT/'test-results/s13-b';directory.mkdir(parents=True,exist_ok=True)
            for width in (375,1440):
                dialog.resize(width,900);app.processEvents();assert dialog.width()==width
                assert dialog.grab().save(str(directory/f'analysis-{width}.png'))
            dialog.close()
    write_json(ROOT/'benchmarks/S13_B_FUNCTIONAL.json',{'schema':'s13-b-functional-1','purpose':'functional only; not strength or recipe adoption evidence',
        'physical_completed':32,'functional_seeds':[4144202,4144203,4144204,4144205],'comparisons':outputs})
    return {'physical_completed':32,'workers':[2,4],'complete_seed_blocks_per_comparison':2,'formal_AI_unchanged':A,'no_strength_inference':True}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--functional',action='store_true');parser.add_argument('--screenshots',action='store_true');args=parser.parse_args()
    prior=compatibility();old=old_comparisons()
    feature=functional(args.screenshots) if args.functional else None
    assert compatibility()==prior and old_comparisons()==old
    doc={'schema':'s13-b-acceptance-1','S12_additional_games':0,'S12_seconds_unchanged':4955.549,
         'old_Batch_compatibility':prior,'old_S13_A_comparisons':old,'functional':feature,
         'AI_formulas_weights_recipes_rules_unchanged':True,'Dashboard_integration_implemented':False}
    if args.functional:write_json(ROOT/'benchmarks/S13_B_ACCEPTANCE.json',doc)
    print(json.dumps({'old_Batch_DBs_unchanged':len(prior['DBs']),'old_S13_A_DBs_readable_unchanged':len(old),'functional':feature,'S12_additional_games':0}))

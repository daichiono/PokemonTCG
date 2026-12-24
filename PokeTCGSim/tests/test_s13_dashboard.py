"""Explicit handoff, no upload/AI execution, and unchanged source databases."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
import test_s13_analysis as fixtures
from poketcgsim.simulation.dashboard_export import dashboard_report,export_dashboard
from poketcgsim.simulation.comparison_analysis import analyze
from poketcgsim.ui.comparison_analysis import AnalysisDialog
from PySide6.QtWidgets import QApplication


class DashboardExportTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.AnalysisTests();self.case.setUp();self.addCleanup(self.case.doCleanups)

    def test_safe_compact_handoff_hash_and_database_invariance(self):
        self.case.fill();p=self.case.path;before=p.read_bytes();doc=dashboard_report(p)
        self.assertEqual(doc['content_hash'],'sha256:'+sha256(doc['payload_json'].encode('utf-8')).hexdigest())
        data=json.loads(doc['payload_json']);self.assertEqual(data['analysis']['schema'],'s13-dashboard-analysis-1')
        self.assertEqual(len(data['observations']),48);self.assertEqual(p.read_bytes(),before)
        self.assertNotIn('DO_NOT_PUBLISH_HANDS',doc['payload_json']);self.assertNotIn('unscored_conditions',data['analysis'])
        for v in data['analysis']['versions']:self.assertNotIn('seed',v['breakdowns'])
        for c in data['analysis']['comparisons']:self.assertNotIn('complete_seed_deltas_pt',c['score'])
        self.assertEqual(data['analysis']['comparisons'][0]['score']['joint_complete_delta_pt'],analyze(p)['comparisons'][0]['score']['joint_complete_delta_pt'])

    def test_legacy_nulls_and_partial_results_are_preserved(self):
        self.case.fill(skip=(0,),incomplete=(1,),legacy=True);data=json.loads(dashboard_report(self.case.path)['payload_json'])
        self.assertEqual(len(data['observations']),47);self.assertEqual(data['analysis']['physical']['physical_pending'],1)
        self.assertEqual(data['analysis']['physical']['incomplete_reasons']['step_limit'],1)
        self.assertTrue(all(r['tactical'] is None for r in data['observations']))
        self.assertTrue(all(v['overall']['tactical']['mulligans']['not_collected']>0 for v in data['analysis']['versions']))
        with patch('poketcgsim.simulation.dashboard_export.load_reference',side_effect=ValueError('changed reference')):
            unknown=json.loads(dashboard_report(self.case.path)['payload_json'])
        self.assertTrue(all(r['physical_printings_confirmed'] is None and '未確認' in r['reference_scope'] for r in unknown['reference_details']))

    def test_explicit_CLI_export_no_overwrite_or_network(self):
        self.case.fill();out=Path(self.case.folder.name)/'dashboard.json'
        r=subprocess.run([sys.executable,'-m','poketcgsim.cli','comparison-dashboard-export',str(self.case.path),str(out)],capture_output=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(out.read_text(encoding='utf-8')),dashboard_report(self.case.path))
        with self.assertRaises(ValueError):export_dashboard(self.case.path,self.case.path)
        with self.assertRaises(ValueError):export_dashboard(self.case.path,out)

    def test_Qt_explicit_background_export(self):
        app=QApplication.instance() or QApplication([]);self.case.fill();w=AnalysisDialog(self.case.path)
        deadline=time.monotonic()+10
        while w.worker.isRunning() and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
        app.processEvents();self.assertFalse(w.worker.isRunning());out=Path(self.case.folder.name)/'qt.json'
        with patch('poketcgsim.ui.comparison_analysis.QFileDialog.getSaveFileName',return_value=(str(out),'')):w.export_dashboard()
        while w.export_worker.isRunning() and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
        app.processEvents();self.assertTrue(out.exists());self.assertIn('送信はしていません',w.text.toPlainText());w.close()

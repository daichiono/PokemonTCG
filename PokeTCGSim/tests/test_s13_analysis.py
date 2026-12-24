"""Known-answer pairing, missingness, cluster units and public telemetry."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from poketcgsim.agents.versions import CURRENT as A, BASELINE as B
from poketcgsim.storage.recipe_catalog import load_catalog
from poketcgsim.simulation.version_compare import ComparisonConfig,create_comparison,connect,export_comparison,run_comparison,RecipePair
from poketcgsim.simulation.comparison_analysis import analyze,interval,delta_summary,export_analysis,tactical_summary
from poketcgsim.simulation.comparison_tactics import TacticalObserver,ObservedPair,public_tactics,SCHEMA
from poketcgsim.simulation.headless import PreparedDecks,run_headless


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.path=Path(self.folder.name)/'comparison.sqlite3'
        self.cfg=ComparisonConfig('water-v1.0','water-v1.1',(A,B),(('lucario-v2.1',A),),4144200,3,1,max_seconds=30,memory_mib=512)
        self.status=create_comparison(self.path,load_catalog(),self.cfg)

    def fill(self,*,skip=(),incomplete=(),legacy=False,draw=False):
        db,_=connect(self.path,True)
        with closing(db),db:
            for j in self.status['manifest']['frozen']['jobs']:
                if j['id'] in skip:continue
                view=j['views'][0];side=view['side'];new=view['focal']==self.cfg.after
                wins=new if view['ai']==A else not new
                r={'id':j['id'],'recipe_versions':j['recipes'],'decks':j['families'],'versions':j['ais'],'seed':j['seed'],'ai_seed':j['seed']+1000003,
                   'first':j['first'],'completed':j['id'] not in incomplete,'winner':None if draw or j['id'] in incomplete else side if wins else 1-side,
                   'reason':'step_limit' if j['id'] in incomplete else 'prizes','error':None,'first_attack':[3,4]}
                if not legacy:r['tactical']={'schema':SCHEMA,'mulligans':[0,1],'first_attack':[3,4],'first_evolution':[None,2],'first_direct_damage':[5,None]}
                r['private_secret']='DO_NOT_PUBLISH_HANDS'
                db.execute('INSERT INTO comparison_results(id,report) VALUES (?,?)',(j['id'],json.dumps(r)))

    def test_known_complete_difference_CI_breakdowns_and_AI_reversal(self):
        self.fill();d=analyze(self.path)
        self.assertEqual(d['physical']['physical_planned'],48)
        self.assertEqual([c['score']['joint_complete_delta_pt'] for c in d['comparisons']],[100,-100])
        for c in d['comparisons']:
            self.assertEqual(c['score']['complete_seed_blocks'],3)
            self.assertEqual(c['score']['planned_delta_bounds_pt'],[c['score']['joint_complete_delta_pt']]*2)
            self.assertEqual(len(c['breakdowns']['opponent_condition']),1)
            self.assertTrue(all(v['score']['complete_block_95pct_pt'] is None for v in c['breakdowns']['seed']))
        self.assertEqual(d['AI_interactions'][0]['joint_complete_delta_pt'],-200)
        self.assertTrue(d['AI_tendency_reversal_requires_review']);self.assertFalse(d['automatic_adoption'])
        self.assertNotIn('DO_NOT_PUBLISH',json.dumps(d))

    def test_draws_count_half_score_and_zero_win_and_no_reversal(self):
        self.fill(draw=True);d=analyze(self.path)
        self.assertTrue(all(v['overall']['score_rate']==.5 and v['overall']['win_rate']==0 for v in d['versions']))
        self.assertEqual(d['comparisons'][0]['score']['joint_complete_delta_pt'],0)
        self.assertFalse(d['AI_tendency_reversal_requires_review'])

    def test_missing_conditions_exclude_whole_partial_seed_from_CI(self):
        jobs=self.status['manifest']['frozen']['jobs'];missing=next(j['id'] for j in jobs if j['views'][0]['ai']==A and j['views'][0]['focal']==self.cfg.after)
        failure=next(j['id'] for j in jobs if j['views'][0]['ai']==B and j['views'][0]['focal']==self.cfg.before)
        self.fill(skip=(missing,),incomplete=(failure,));d=analyze(self.path)
        a=d['comparisons'][0]['score'];self.assertEqual((a['planned_pairs'],a['jointly_completed_pairs'],a['complete_seed_blocks']),(12,11,2))
        self.assertEqual(a['joint_complete_delta_pt'],100)
        self.assertAlmostEqual(a['planned_delta_bounds_pt'][0],1100/12)
        self.assertEqual(a['planned_delta_bounds_pt'][1],100)
        self.assertEqual(d['physical']['physical_pending'],1);self.assertEqual(d['physical']['physical_draws'],0)
        self.assertEqual(d['physical']['incomplete_reasons']['step_limit'],1)
        self.assertEqual({r['id'] for r in d['unscored_conditions']},{missing,failure})

    def test_empty_and_single_seed_have_no_invented_CI(self):
        d=analyze(self.path);c=d['comparisons'][0]['score']
        self.assertIsNone(c['joint_complete_delta_pt']);self.assertIsNone(c['complete_block_95pct_pt'])
        self.assertEqual(c['planned_delta_bounds_pt'],[-100,100])
        self.assertEqual(interval([.5]),None);self.assertEqual(interval([-1,0,1]),[-100,100])
        self.assertEqual(interval([.2,.4,.6]),interval([.2,.4,.6]))

    def test_one_sided_missing_bound_respects_known_score(self):
        s=delta_summary({('x',1):(None,0,1),('x',2):(.5,.5,.5)})
        self.assertEqual(s['planned_delta_bounds_pt'],[25,75]);self.assertEqual(s['joint_complete_delta_pt'],50)
        self.assertEqual(s['complete_seed_blocks'],1);self.assertIsNone(s['complete_block_95pct_pt'])

    def test_old_metrics_missing_and_read_export_are_byte_invariant(self):
        self.fill(legacy=True);before=sha256(self.path.read_bytes()).hexdigest();d=analyze(self.path)
        for v in d['versions']:
            self.assertEqual(v['overall']['tactical']['mulligans']['not_collected'],12)
            self.assertIsNone(v['overall']['tactical']['mulligans']['mulligan_rate'])
            self.assertEqual(v['overall']['tactical']['first_attack']['observed'],12)
        out=Path(self.folder.name)/'analysis.json';self.assertEqual(export_analysis(self.path,out),d)
        self.assertEqual(sha256(self.path.read_bytes()).hexdigest(),before)
        with self.assertRaises(ValueError):export_analysis(self.path,self.path)
        with self.assertRaises(ValueError):export_analysis(self.path,out)

    def test_mirror_physical_count_is_not_doubled(self):
        p=Path(self.folder.name)/'mirror.sqlite3'
        create_comparison(p,load_catalog(),replace(self.cfg,ais=(A,),opponents=(('water-v1.0',A),),seed_count=1))
        d=analyze(p)
        self.assertEqual((d['physical']['physical_planned'],d['physical']['logical_views']),(6,8))
        old=next(v for v in d['versions'] if v['recipe']==self.cfg.before)['overall']
        self.assertEqual((old['planned_views'],old['unique_physical_conditions']),(4,2))

    def test_invalid_metric_data_is_rejected(self):
        with self.assertRaises(ValueError):public_tactics({'schema':SCHEMA,'mulligans':[True,1]})
        self.fill();db,_=connect(self.path,True)
        with closing(db),db:
            r=json.loads(db.execute('SELECT report FROM comparison_results WHERE id=0').fetchone()[0]);r['tactical']['first_attack']=[-1,2]
            db.execute('UPDATE comparison_results SET report=? WHERE id=0',(json.dumps(r),))
        with self.assertRaises(ValueError):analyze(self.path)

    def test_CLI_read_only_analysis_export(self):
        self.fill();out=Path(self.folder.name)/'cli.json'
        process=subprocess.run([sys.executable,'-m','poketcgsim.cli','comparison-analyze',str(self.path),'--output',str(out)],capture_output=True,encoding='utf-8')
        self.assertEqual(process.returncode,0,process.stderr)
        self.assertEqual(json.loads(process.stdout),json.loads(out.read_text(encoding='utf-8')))


os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from poketcgsim.ui.desktop import STYLE
from poketcgsim.ui.comparison_analysis import AnalysisDialog,render


class AnalysisUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]);QFontDatabase.addApplicationFont('C:/Windows/Fonts/meiryo.ttc')

    def setUp(self):
        self.case=AnalysisTests();self.case.setUp();self.addCleanup(self.case.doCleanups);self.case.fill()

    def test_background_dialog_filter_and_Japanese_375_1440(self):
        w=AnalysisDialog(self.case.path);w.setStyleSheet(STYLE);w.show()
        deadline=time.monotonic()+10
        while w.worker.isRunning() and time.monotonic()<deadline:self.app.processEvents();time.sleep(.01)
        self.app.processEvents();self.assertFalse(w.worker.isRunning());self.addCleanup(w.close)
        self.assertIsNotNone(w.document);self.assertTrue(w.save.isEnabled());self.assertIn('95%区間',w.text.toPlainText())
        w.dimension.setCurrentIndex(w.dimension.findData('seed'));self.assertEqual(w.group.count(),3)
        self.assertIn('2つ以上の完全な対応seed',w.text.toPlainText())
        w.ai.setCurrentIndex(1);self.assertIn(B,w.text.toPlainText())
        for width in (375,1440):
            w.resize(width,900);self.app.processEvents();self.assertEqual(w.width(),width)
            self.assertLessEqual(w.minimumSizeHint().width(),375);self.assertLess(w.text.geometry().bottom(),w.height())

    def test_render_reports_AI_reversal_and_mismatch_of_CI_population(self):
        text=render(analyze(self.case.path),A)
        self.assertIn('評価の方向が異なります',text);self.assertIn('完走未成立',text)
        self.assertIn('対象が異なる場合',text);self.assertIn('未調整',text)


class TelemetryTests(unittest.TestCase):
    def inspect(self,observer,kind,turn,events=(),side=0):
        observer(NS(current=side,turn=turn),NS(selected=NS(action=NS(kind=kind))),{},None,events)

    def test_evolution_attack_copy_damage_and_counters_are_separate(self):
        t=TacticalObserver();t.start(NS(mulligans=(2,0)))
        self.inspect(t,'rare_candy',3);self.inspect(t,'evolve',5)
        self.inspect(t,'attack',3,[NS(kind='damage_counters',actor=0,value=2)])
        self.inspect(t,'copy_attack',5,[NS(kind='damage',actor=0,value=0)])
        self.inspect(t,'copy_attack',7,[NS(kind='damage',actor=0,value=120)])
        self.assertEqual(t.data['mulligans'],[2,0]);self.assertEqual(t.data['first_evolution'],[3,None])
        self.assertEqual(t.data['first_attack'],[3,None]);self.assertEqual(t.data['first_direct_damage'],[7,None])
        t.data['private_hand']='NEVER';self.assertNotIn('private_hand',public_tactics(t.data))

    def test_deferred_attack_targets_count_but_ability_damage_does_not(self):
        for kind in ('jet_bench','cruel_target'):
            t=TacticalObserver();self.inspect(t,'ability',2,[NS(kind='damage',actor=0,value=50)])
            self.assertIsNone(t.data['first_direct_damage'][0])
            self.inspect(t,kind,4,[NS(kind='damage',actor=0,value=50)])
            self.assertEqual(t.data['first_direct_damage'][0],4)

    def test_own_turn_and_missingness_are_not_dropped(self):
        rows=[{'side':0,'report':{'completed':True,'tactical':{'schema':SCHEMA,'first_attack':[3,None]}}},
              {'side':0,'report':{'completed':True,'tactical':{'schema':SCHEMA,'first_attack':[None,None]}}},
              {'side':0,'report':{'completed':False,'tactical':{'schema':SCHEMA,'first_attack':[None,None]}}},
              {'side':0,'report':{'completed':True}}, {'side':0,'report':None}]
        s=tactical_summary(rows)['first_attack']
        self.assertEqual([s[k] for k in ('observed','completed_without_event','incomplete_without_event','not_collected','pending')],[1]*5)
        self.assertEqual(s['own_turn_when_observed']['mean_when_observed'],2)
        self.assertAlmostEqual(s['not_observed_fraction'],2/3)

    def test_collector_preserves_old_headless_choice_and_hash_for_A(self):
        prepared=PreparedDecks(load_catalog().snapshot(),('water-v1.1','lucario-v2.1'))
        job={'families':('water','lucario'),'recipes':('water-v1.1','lucario-v2.1')}
        old=run_headless(RecipePair(prepared,job),job['families'],(A,A),4144201,0)
        t=TacticalObserver();new=run_headless(ObservedPair(RecipePair(prepared,job),t),job['families'],(A,A),4144201,0,on_decision=t)
        self.assertEqual((old['winner'],old['steps'],old['state_hash']),(new['winner'],new['steps'],new['state_hash']))
        self.assertEqual(new['first_attack'],t.data['first_attack']);self.assertIsNotNone(t.data['mulligans'])

    def test_old_A_archive_pins_exact_accepted_executor(self):
        root=Path(__file__).resolve().parents[1];doc=json.loads((root/'benchmarks/S13_A_SOURCE_ARCHIVE.json').read_text(encoding='utf-8'))
        archive=root.parent/doc['archive'];self.assertEqual(sha256(archive.read_bytes()).hexdigest(),doc['sha256'])
        with ZipFile(archive) as z:
            self.assertEqual(set(z.namelist()),set(doc['files']))
            for name,digest in doc['files'].items():self.assertEqual(sha256(z.read(name)).hexdigest(),digest)
            old=json.loads((root/'benchmarks/S13_A_FUNCTIONAL.json').read_text(encoding='utf-8'))
            for c in old['comparisons']:
                pins=c['summary']['manifest']['frozen']['fingerprints']['executor_sources']
                for name,digest in pins.items():self.assertEqual(doc['files'][name],digest)

"""S13-A immutable inputs, paired execution, safe resume and old-data isolation."""
from copy import deepcopy
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from poketcgsim.storage.recipe_catalog import RecipeCatalog, load_catalog, merge_catalogs, DEFAULT_CATALOG
from poketcgsim.storage.snapshot import content_hash, load_snapshot, DEFAULT_SCHEMAS
from poketcgsim.simulation.version_compare import (ComparisonConfig,make_manifest,create_comparison,run_comparison,
    comparison_status,export_comparison,validate_current,connect,put,validate_report,RecipePair,StatusTracker)
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.checkpoint import write_json

A='s6-heuristic-2'


class CatalogTests(unittest.TestCase):
    def test_registered_versions_preserve_original_recipe_hashes_and_parent(self):
        catalog=load_catalog();base=load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
        self.assertEqual(len(catalog.versions),8)
        for old in base.decks:self.assertEqual(catalog.version(old.version_id).recipe_hash,old.recipe_hash)
        self.assertEqual(sum(catalog.support(v)['supported'] for v in catalog.versions),7)
        self.assertFalse(catalog.support('old-water-v1.2')['supported'])
        self.assertFalse(catalog.support('lucario-v2.2')['physical_printings_confirmed'])
        self.assertEqual(next(v['parent_version_id'] for v in catalog.payload['versions'] if v['id']=='water-v1.1'),'water-v1.0')

    def test_dashboard_backup_reads_history_and_discards_private_tables(self):
        payload=deepcopy(load_catalog().payload)
        rows=[]
        for v in payload.pop('versions'):
            items=v.pop('items');payload.setdefault('deck_versions',[]).append(v)
            rows.extend({'version_id':v['id'],'position':i,**item} for i,item in enumerate(items))
        payload['recipe_items']=list(reversed(rows))
        for d in payload['decks']:d['family']=d.pop('ai_family')
        payload['inventory']=[{'secret':'DO_NOT_IMPORT_INVENTORY'}]
        payload['matches']=[{'notes':'DO_NOT_IMPORT_HUMAN_RECORD'}]
        doc={'schema_version':'1.2.0','source':'dashboard-backup','payload':payload,'content_hash':content_hash(payload)}
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'backup.json';write_json(p,doc);catalog=load_catalog(p)
        self.assertEqual(len(catalog.versions),8)
        text=json.dumps(catalog.document())
        self.assertNotIn('DO_NOT_IMPORT',text)
        self.assertTrue(catalog.support('water-v1.1')['supported'])

    def test_legacy_exchange_hash_corruption_and_unsafe_id_rejected(self):
        doc=json.loads((DEFAULT_SCHEMAS.parent/'seed/dashboard.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'input.json';write_json(p,doc)
            self.assertEqual(len(load_catalog(p).versions),6)
            envelope={'schema_version':'1.1.0','payload':doc,'content_hash':content_hash(doc)}
            write_json(p,envelope);self.assertEqual(len(load_catalog(p).versions),6)
            envelope['content_hash']='bad';write_json(p,envelope)
            with self.assertRaises(ValueError):load_catalog(p)
        raw=load_catalog().payload;raw['versions'][0]['id']='../outside'
        with self.assertRaises(ValueError):RecipeCatalog(raw)

    def test_immutable_merge_and_unsupported_versions(self):
        catalog=load_catalog();self.assertEqual(len(merge_catalogs([catalog,catalog]).versions),8)
        raw=deepcopy(catalog.payload);raw['cards'][0]['name']='another name'
        with self.assertRaises(ValueError):merge_catalogs([catalog,RecipeCatalog(raw)])
        raw=deepcopy(catalog.payload);v=next(v for v in raw['versions'] if v['id']=='water-v1.1')
        v['id']='water-v99.0'
        other=RecipeCatalog(raw)
        self.assertFalse(other.support('water-v99.0')['supported'])
        cfg=ComparisonConfig('water-v1.0','water-v99.0',(A,),(('water-v1.0',A),))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'must-not-exist.sqlite3'
            with self.assertRaises(ValueError):create_comparison(path,other,cfg)
            self.assertFalse(path.exists())


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.catalog=load_catalog();self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'compare.sqlite3'
        self.config=ComparisonConfig('water-v1.0','water-v1.1',(A,),(('water-v1.0',A),),4044200,1,1,max_seconds=30,memory_mib=512)

    def test_balanced_new_mirror_really_keeps_old_opponent_and_deduplicates_only_exact_jobs(self):
        manifest=make_manifest(self.catalog,self.config);jobs=manifest['frozen']['jobs']
        self.assertIn('PokeTCGSim/src/poketcgsim/rules/engine.py',manifest['frozen']['fingerprints']['executor_sources'])
        self.assertEqual(len(jobs),6);self.assertEqual(sum(len(j['views']) for j in jobs),8)
        conditions=set();counts={}
        for job in jobs:
            conditions.add((tuple(job['recipes']),tuple(job['ais']),job['seed'],job['first']))
            for view in job['views']:
                self.assertEqual(job['recipes'][view['side']],view['focal'])
                self.assertEqual(job['recipes'][1-view['side']],'water-v1.0')
                k=view['focal'],job['first']==view['side'];counts[k]=counts.get(k,0)+1
        self.assertEqual(len(conditions),6);self.assertEqual(set(counts.values()),{2})

    def test_invalid_conditions_limits_and_existing_SQLite_never_overwritten(self):
        for kwargs in ({'workers':5},{'memory_mib':8192},{'seed_count':0},{'max_seconds':float('nan')},{'before':'water-v1.1'},{'after':'lucario-v2.2'}):
            with self.assertRaises(ValueError):make_manifest(self.catalog,replace(self.config,**kwargs))
        with closing(sqlite3.connect(self.path)) as db:db.execute('CREATE TABLE meta(key TEXT,value TEXT)');db.commit()
        before=self.path.read_bytes()
        with self.assertRaises(ValueError):create_comparison(self.path,self.catalog,self.config)
        with self.assertRaises(ValueError):comparison_status(self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_source_tamper_blocks_resume_but_status_still_readable(self):
        create_comparison(self.path,self.catalog,self.config)
        db,manifest=connect(self.path,True)
        manifest['frozen']['fingerprints']['AI_sources']['agents/policy.py']='changed'
        manifest['content_hash']=content_hash(manifest['frozen'])
        with db:put(db,'manifest',manifest)
        db.close();self.assertEqual(comparison_status(self.path)['physical_recorded'],0)
        with self.assertRaises(ValueError):run_comparison(self.path)
        self.assertEqual(comparison_status(self.path)['physical_recorded'],0)

    def test_incomplete_is_never_draw_and_duplicate_records_cannot_replace(self):
        value=create_comparison(self.path,self.catalog,self.config);job=value['manifest']['frozen']['jobs'][0]
        report={'id':job['id'],'recipe_versions':job['recipes'],'decks':job['families'],'versions':job['ais'],
                'seed':job['seed'],'ai_seed':job['seed']+1000003,'first':job['first'],'completed':False,'winner':None,'reason':'step_limit','error':None}
        validate_report(job,report)
        db,_=connect(self.path,True)
        with db:db.execute('INSERT INTO comparison_results(id,report) VALUES (?,?)',(job['id'],json.dumps(report)))
        with self.assertRaises(sqlite3.IntegrityError):
            with db:db.execute('INSERT INTO comparison_results(id,report) VALUES (?,?)',(job['id'],json.dumps(report)))
        db.close();s=comparison_status(self.path)
        self.assertEqual((s['physical_recorded'],s['physical_completed'],s['physical_draws'],s['incomplete_reasons']['step_limit']),(1,0,0,1))
        self.assertTrue(all(g['draws']==0 for g in s['groups'].values()))
        report['winner']=0
        with self.assertRaises(ValueError):validate_report(job,report)

    def test_real_pause_resume_retains_completed_IDs_and_frozen_config(self):
        start=create_comparison(self.path,self.catalog,self.config)
        first=run_comparison(self.path,invocation_limit=1)
        self.assertEqual((first['physical_recorded'],first['physical_pending']),(1,5))
        with closing(sqlite3.connect(self.path)) as db:before=db.execute('SELECT report FROM comparison_results WHERE id=0').fetchone()[0]
        final=run_comparison(self.path)
        self.assertEqual((final['physical_recorded'],final['physical_pending'],final['physical_completed']),(6,0,6))
        with closing(sqlite3.connect(self.path)) as db:self.assertEqual(db.execute('SELECT report FROM comparison_results WHERE id=0').fetchone()[0],before)
        self.assertEqual(start['manifest'],final['manifest'])
        with self.assertRaises(ValueError):run_comparison(self.path)
        out=Path(self.temp.name)/'export.json';doc=export_comparison(self.path,out)
        self.assertFalse(doc['human_match_records_included']);self.assertEqual(len(doc['results']),6)
        self.assertEqual(len(doc['results']),doc['summary']['physical_recorded'])
        self.assertNotIn('worker_pid',json.dumps(doc));self.assertNotIn('known_top',json.dumps(doc))
        before=self.path.read_bytes()
        with self.assertRaises(ValueError):export_comparison(self.path,self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_progress_write_failure_keeps_SQLite_and_resume_only_pending(self):
        create_comparison(self.path,self.catalog,self.config)
        progress=Path(str(self.path)+'.progress.json');progress.mkdir()
        paused=run_comparison(self.path)
        self.assertEqual(paused['stop_reason'],'progress_io')
        self.assertGreater(paused['physical_recorded'],0)
        self.assertGreater(paused['physical_pending'],0)
        with closing(sqlite3.connect(self.path)) as db:before=db.execute('SELECT id,report FROM comparison_results ORDER BY id').fetchall()
        progress.rmdir()
        final=run_comparison(self.path)
        self.assertEqual(final['physical_completed'],6)
        with closing(sqlite3.connect(self.path)) as db:after=dict(db.execute('SELECT id,report FROM comparison_results'))
        self.assertTrue(all(after[i]==raw for i,raw in before))

    def test_two_workers_and_early_user_stop(self):
        cfg=replace(self.config,workers=2,first='first',placements='p1',seed=4044201)
        create_comparison(self.path,self.catalog,cfg)
        paused=run_comparison(self.path,stop_requested=lambda:True)
        self.assertEqual(paused['status'],'paused');self.assertFalse(paused['active'])
        final=run_comparison(self.path)
        self.assertEqual(final['physical_pending'],0);self.assertEqual(final['physical_completed'],2)

    def test_existing_Headless_old_recipe_decisions_unchanged_through_adapter(self):
        snap=self.catalog.snapshot();seed=4044202
        prepared=PreparedDecks(snap,('water-v1.0','lucario-v2.1'))
        job={'families':['water','lucario'],'recipes':['water-v1.0','lucario-v2.1']}
        direct=run_headless(PreparedDecks(snap,('water','lucario')),('water','lucario'),(A,A),seed,0)
        mapped=run_headless(RecipePair(prepared,job),('water','lucario'),(A,A),seed,0)
        self.assertEqual((direct['winner'],direct['state_hash'],direct['steps']),(mapped['winner'],mapped['state_hash'],mapped['steps']))

    def test_budget_and_cooldown_are_not_reset_on_resume(self):
        create_comparison(self.path,self.catalog,self.config);db,_=connect(self.path,True)
        with db:put(db,'elapsed',self.config.max_seconds)
        db.close()
        with self.assertRaisesRegex(ValueError,'時間上限'):run_comparison(self.path)
        db,_=connect(self.path,True)
        with db:put(db,'elapsed',0);put(db,'cooldown_until',10**12)
        db.close()
        with self.assertRaisesRegex(ValueError,'冷却'):run_comparison(self.path)

    def test_supervisor_process_exit_recovers_committed_IDs_and_charges_gap(self):
        cfg=replace(self.config,seed_count=10,max_seconds=60)
        create_comparison(self.path,self.catalog,cfg)
        child=subprocess.Popen([sys.executable,'-m','poketcgsim.cli','comparison-run',str(self.path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            deadline=time.monotonic()+10
            while not comparison_status(self.path)['active'] and child.poll() is None and time.monotonic()<deadline:time.sleep(.025)
            self.assertTrue(comparison_status(self.path)['active'])
            time.sleep(.7)
        finally:
            if child.poll() is None:child.terminate()
            child.wait(timeout=5)
        with closing(sqlite3.connect(self.path)) as db:before=dict(db.execute('SELECT id,report FROM comparison_results'))
        result=run_comparison(self.path,invocation_limit=1)
        self.assertFalse(result['active']);self.assertGreaterEqual(result['elapsed_seconds'],10.)
        with closing(sqlite3.connect(self.path)) as db:after=dict(db.execute('SELECT id,report FROM comparison_results'))
        self.assertTrue(all(after[i]==raw for i,raw in before.items()))
        self.assertGreater(len(after),len(before))

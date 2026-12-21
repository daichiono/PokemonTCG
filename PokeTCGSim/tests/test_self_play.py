import json
import multiprocessing as mp
import os
from dataclasses import asdict, replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from poketcgsim.agents import evaluation
from poketcgsim.agents.optimize import SeedRange, group_summary
from poketcgsim.agents.search.config import SearchConfig
from poketcgsim.agents.training import pipeline, league
from poketcgsim.agents.training.pipeline import TrainingConfig, run_pipeline, read_state, read_config, accepted
from poketcgsim.agents.training.resources import run_training, Job
from poketcgsim.agents.versions import CURRENT, BASELINE
from test_s5 import SNAPSHOT


def tiny(**changes):
    return replace(TrainingConfig(), decks=('dragapult',), generations=2, candidates=1,
        train=SeedRange(81000, 1), validation=SeedRange(82000, 2), final=SeedRange(83000, 2),
        workers=1, analysis_games=1, scenarios=1, comparison_steps=2,
        search=SearchConfig(mode='hybrid', steps=2, iterations=1, samples=1, depth=1, rollout=1), **changes)


def fake_evaluate(snapshot, version, split, pairs, opponents, directory, label, config, stop, progress):
    records = []
    for opponent in opponents:
        for seed in sorted(split.values()):
            for side in (0, 1):
                for first in (0, 1):
                    records.append({'opponent': opponent, 'decks': list(pairs[0]), 'seed': seed, 'side': side,
                        'first': first, 'completed': True, 'winner': side if version != CURRENT else 1-side,
                        'first_attack': 5, 'reason': 'prizes', 'state_hash': 'test'})
    return {'version': version, 'records': records, 'summary': {'overall': group_summary(records)}}


def memory_probe(gate):
    gate.wait()
    try:
        allocation = bytearray(256*1024**2)
        os._exit(9 if allocation else 8)
    except MemoryError:
        os._exit(0)


class SelfPlayTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.directory = Path(self.folder.name)
        self.patches = [patch.object(evaluation, 'DIRECTORY', self.directory/'versions'),
            patch('poketcgsim.agents.search.config.DIRECTORY', self.directory/'versions')]
        for p in self.patches:
            p.start()
        evaluation.cached_parameters.cache_clear()

    def tearDown(self):
        evaluation.cached_parameters.cache_clear()
        for p in reversed(self.patches):
            p.stop()
        self.folder.cleanup()

    def test_split_validation_and_roundtrip(self):
        config = tiny()
        self.assertEqual(config, pipeline.config_from_dict(asdict(config)))
        for invalid in (replace(config, train=config.final), replace(config, final=SeedRange(46100, 1)),
            replace(config, validation=SeedRange(81001, 1)), replace(config, workers=0),
            replace(config, decks=('unknown',)), replace(config, search=replace(config.search, milliseconds=1)),
            replace(config, max_memory_mib=127), replace(config, generations=True)):
            with self.assertRaises(ValueError):
                invalid.validate()

    def test_generation_accept_reject_freeze_and_resume(self):
        config = tiny()
        directory = self.directory/'run'
        with patch.object(pipeline, 'evaluate', side_effect=fake_evaluate), patch.object(pipeline, 'analyze', return_value=[]):
            first = run_pipeline(SNAPSHOT, directory, config, generation_limit=1)
            self.assertEqual(first['status'], 'paused')
            self.assertTrue(first['generations'][0]['decision']['accepted_for_training'])
            self.assertNotEqual(first['parent'], CURRENT)
            self.assertNotIn('final_assessment', first)
            self.assertEqual(read_config(directory), config)
            final = run_pipeline(SNAPSHOT, directory, config)
            self.assertEqual(final['status'], 'finished')
            self.assertFalse(final['generations'][1]['decision']['accepted_for_training'])
            self.assertEqual(final['parent'], first['parent'])
            self.assertEqual(final['formal_ai'], CURRENT)
            self.assertFalse(final['final_assessment']['formal_adoption'])
            self.assertGreater(len(final['league']), 3)
            self.assertIn(first['parent'], final['generations'][1]['opponents'])
            self.assertEqual(final, run_pipeline(SNAPSHOT, directory, config))
            with self.assertRaises(ValueError):
                run_pipeline(SNAPSHOT, directory, replace(config, candidates=2))

    def test_fault_recovery_keeps_candidate_and_parent_rollback(self):
        config = tiny()
        directory = self.directory/'fault'
        calls = []
        def fail(*args):
            calls.append(args[6])
            if 'train-0' in args[6]:
                raise RuntimeError('interrupted')
            return fake_evaluate(*args)
        with patch.object(pipeline, 'analyze', return_value=[]), patch.object(pipeline, 'evaluate', side_effect=fail):
            with self.assertRaises(RuntimeError):
                run_pipeline(SNAPSHOT, directory, config)
        saved = read_state(directory)
        version = saved['generations'][0]['candidates'][0]
        with patch.object(pipeline, 'analyze', return_value=[]), patch.object(pipeline, 'evaluate', side_effect=fake_evaluate):
            result = run_pipeline(SNAPSHOT, directory, config)
            self.assertEqual(result['generations'][0]['candidates'], [version])
            rollback = run_pipeline(SNAPSHOT, self.directory/'rollback', replace(config, initial_parent=version))
            self.assertEqual(rollback['generations'][0]['parent'], version)

    def test_incomplete_and_regression_reject(self):
        config = tiny()
        args = (SNAPSHOT, CURRENT, config.validation, config.pairs, (BASELINE,), self.directory, 'x', config, lambda: False, lambda _: None)
        control = fake_evaluate(*args)
        candidate = fake_evaluate(SNAPSHOT, 'candidate', *args[2:])
        self.assertTrue(accepted(candidate, control)['accepted_for_training'])
        candidate['records'][0]['completed'] = False
        self.assertFalse(accepted(candidate, control)['accepted_for_training'])

    def test_real_small_pipeline_resume_and_s7(self):
        config = tiny()
        directory = self.directory/'real'
        result = run_pipeline(SNAPSHOT, directory, config, generation_limit=1)
        self.assertEqual(result['status'], 'paused')
        self.assertEqual(len(result['generations']), 1)
        self.assertFalse(result['generations'][0]['decision']['formal_adoption'])
        resumed = run_pipeline(SNAPSHOT, directory, config)
        self.assertEqual(resumed['status'], 'finished')
        self.assertEqual(len(resumed['generations']), 2)
        self.assertEqual(resumed['formal_ai'], CURRENT)
        self.assertEqual({row['role'] for row in resumed['league']} >= {'fixed'}, True)
        self.assertEqual(json.loads((directory/'self-play-result.json').read_text(encoding='utf-8'))['status'], 'finished')

    def test_stop_before_work_and_league_validation(self):
        result = run_pipeline(SNAPSHOT, self.directory/'pause', tiny(), stop_requested=lambda: True)
        self.assertEqual(result['status'], 'paused')
        self.assertEqual(result['generations'], [])
        with self.assertRaises(ValueError):
            league.entry('missing-version', 'fixed')

    @unittest.skipUnless(os.name == 'nt', 'Windows Job Object')
    def test_process_tree_memory_limit(self):
        context = mp.get_context('spawn')
        gate = context.Event()
        process = context.Process(target=memory_probe, args=(gate,))
        job = Job(128)
        try:
            process.start()
            job.assign(process)
            gate.set()
            process.join(15)
            self.assertFalse(process.is_alive())
            self.assertEqual(process.exitcode, 0)
        finally:
            job.close()
            process.join(5)

    @unittest.skipUnless(os.name == 'nt', 'Windows resource supervisor')
    def test_supervisor_time_limit_keeps_checkpoint(self):
        config = replace(tiny(), max_seconds=2)
        directory = self.directory/'time'
        # Prepare a checkpoint before spawning, so even startup time is bounded.
        run_pipeline(SNAPSHOT, directory, config, stop_requested=lambda: True)
        result = run_training(SNAPSHOT, directory, config)
        self.assertEqual(result['status'], 'paused')
        self.assertEqual(result['stop_reason'], 'time_budget')
        self.assertGreaterEqual(result['elapsed_seconds'], 2)
        self.assertEqual(read_config(directory), config)
        with self.assertRaises(ValueError):
            run_training(SNAPSHOT, directory, config)


if __name__ == '__main__':
    unittest.main()

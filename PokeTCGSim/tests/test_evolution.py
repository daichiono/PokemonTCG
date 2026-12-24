from dataclasses import replace, asdict
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from poketcgsim.agents import evaluation
from poketcgsim.agents.evolution import operators, pipeline
from poketcgsim.agents.evolution.config import EvolutionConfig, from_dict
from poketcgsim.agents.optimize import SeedRange, group_summary
from poketcgsim.agents.versions import CURRENT
from poketcgsim.agents.search.config import SearchConfig
from test_s5 import SNAPSHOT


def tiny(mode='C'):
    return EvolutionConfig(mode=mode, decks=('dragapult',), generations=2, candidates=2,
        train=SeedRange(201000, 1), validation=SeedRange(202000, 2), final=SeedRange(203000, 2),
        workers=1, analysis_games=1, scenarios=1, comparison_steps=2, crossover_rate=100,
        search=SearchConfig(mode='hybrid', width=1, depth=1, steps=2, samples=1, iterations=1, rollout=1))


def fake_evaluate(snapshot, version, split, pairs, opponents, directory, label, config, stop, progress):
    records = [{'opponent': opponent, 'decks': list(pairs[0]), 'seed': seed, 'side': side,
                'first': first, 'completed': True, 'winner': side if version != CURRENT else 1-side,
                'first_attack': 5, 'reason': 'prizes', 'state_hash': 'fixture'}
               for opponent in opponents for seed in sorted(split.values()) for side in (0, 1) for first in (0, 1)]
    return {'version': version, 'records': records, 'summary': {'overall': group_summary(records)}}


class EvolutionTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.patches = [patch.object(evaluation, 'DIRECTORY', self.root/'versions'),
                       patch('poketcgsim.agents.search.config.DIRECTORY', self.root/'versions')]
        for p in self.patches:
            p.start()
        evaluation.cached_parameters.cache_clear()

    def tearDown(self):
        evaluation.cached_parameters.cache_clear()
        for p in reversed(self.patches):
            p.stop()
        self.folder.cleanup()

    def test_uniform_and_block_inheritance_effective_decks(self):
        left, right = evaluation.default_parameters(), evaluation.default_parameters()
        right['common'] = {k: (200 if v else 100) for k, v in right['common'].items()}
        left['decks']['dragapult'] = {'energy': 75, 'hp': 25}
        right['decks']['dragapult'] = {'energy': 225, 'hp': 150}
        original = deepcopy((left, right))
        for kind in ('uniform', 'block'):
            child, trace = operators.crossover(left, right, ('dragapult',), kind, 77)
            self.assertEqual((child, trace), operators.crossover(left, right, ('dragapult',), kind, 77))
            self.assertEqual((left, right), original)
            for deck in (None, 'dragapult'):
                a = left['common'] if deck is None else evaluation.effective_weights(left, deck)
                b = right['common'] if deck is None else evaluation.effective_weights(right, deck)
                c = child['common'] if deck is None else evaluation.effective_weights(child, deck)
                self.assertTrue(all(c[k] in (a[k], b[k]) for k in c))
                if kind == 'block':
                    self.assertIn(c, (a, b))
            if kind == 'uniform':
                self.assertGreater(min(trace['parent_gene_counts']), 0)
            self.assertEqual(sum(trace['parent_gene_counts']), 2*len(child['common']))
            evaluation.validate_parameters(child)

    def test_crossover_zero_equals_population_mutation_and_rate_100(self):
        config = tiny('B')
        pool, _ = operators.initial_pool(config)
        b = operators.offspring(config, 0, 0, pool, set(pool))
        c = operators.offspring(replace(config, mode='C', crossover_rate=0), 0, 0, pool, set(pool))
        self.assertEqual(b, c)
        crossed = [operators.offspring(tiny(), 0, i, pool, set(pool)) for i in range(2)]
        self.assertEqual({c['crossover']['kind'] for c in crossed}, {'uniform', 'block'})
        for c in crossed:
            self.assertEqual(len(set(c['parents'])), 2)
            self.assertNotIn(c['version'], pool)

    def test_elites_archive_phenotypes_and_diversity(self):
        config = tiny()
        pool, _ = operators.initial_pool(config)
        version = evaluation.register_parameters(operators.parameters(pool[1]))
        reused, origins = operators.initial_pool(replace(config, initial_population=(version, pool[2])))
        self.assertEqual(set(reused), set(pool))
        self.assertTrue(all(value['origin'] == 'reused' for value in origins.values()))
        child = operators.offspring(config, 0, 0, pool, set(pool))['version']
        ranked = [child, *pool]
        selected, log = operators.select_population(ranked, pool[0], config)
        self.assertIn(child, selected)
        self.assertIn(pool[0], selected)
        self.assertEqual(log['elites'], [child])
        self.assertEqual(log['diversity']['unique_phenotypes'], 3)
        self.assertGreater(log['diversity']['mean_distance'], 0)
        self.assertGreater(log['diversity']['mean_allele_entropy'], 0)

    def test_budget_roundtrip_and_seed_rejection(self):
        for mode in 'ABC':
            config = tiny(mode)
            self.assertEqual(from_dict(asdict(config)), config)
            parent_slots = 1 if mode == 'A' else config.population_size
            self.assertEqual(parent_slots+config.offspring_count, config.training_slots)
        for config in (replace(tiny(), population_size=2), replace(tiny(), crossover_rate=101),
                       replace(tiny(), elites=2), replace(tiny(), final=SeedRange(201000, 1))):
            with self.assertRaises(ValueError):
                config.validate()

    def test_shared_profile_publication_is_idempotent(self):
        config = tiny().search
        with ThreadPoolExecutor(max_workers=3) as pool:
            versions = list(pool.map(pipeline.ensure_search, [config]*3))
        self.assertEqual(len(set(versions)), 1)
        path = self.root/'versions'/f'{versions[0]}.json'
        before = path.read_bytes(), path.stat().st_mtime_ns
        with patch.object(pipeline, 'register', side_effect=AssertionError('must reuse existing profile')):
            self.assertEqual(pipeline.ensure_search(config), versions[0])
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)

    def test_abc_equal_actual_games_initial_conditions_and_resume(self):
        results = {}
        with patch.object(pipeline, 'evaluate', side_effect=fake_evaluate), patch.object(pipeline, 'analyze', return_value=[]):
            for mode in 'ABC':
                config, directory = tiny(mode), self.root/mode
                first = pipeline.run_pipeline(SNAPSHOT, directory, config, generation_limit=1)
                self.assertEqual(first['status'], 'paused')
                self.assertNotIn('frozen', first)
                frozen_children = list(first['generations'][0]['children'])
                result = pipeline.run_pipeline(SNAPSHOT, directory, config)
                state = pipeline.read_state(directory)
                self.assertEqual(result['status'], 'finished')
                self.assertEqual(result['generations'][0]['children'], frozen_children)
                self.assertFalse(result['formal_adoption'])
                self.assertEqual(result['formal_ai'], CURRENT)
                self.assertEqual(result, pipeline.run_pipeline(SNAPSHOT, directory, config))
                games = sum(e['summary']['overall']['games'] for e in state['evaluations'].values())
                results[mode] = (result, games)
                with self.assertRaises(ValueError):
                    pipeline.run_pipeline(SNAPSHOT, directory, replace(config, crossover_rate=0))
        self.assertEqual(len({v[1] for v in results.values()}), 1)
        self.assertEqual(results['A'][0]['initial_population'], results['B'][0]['initial_population'])
        self.assertEqual(results['B'][0]['initial_population'], results['C'][0]['initial_population'])
        self.assertEqual(results['A'][0]['fixed_opponents'], results['C'][0]['fixed_opponents'])
        for mode in 'BC':
            r = results[mode][0]
            for g in r['generations']:
                self.assertTrue(set(g['selection']['elites']) <= set(g['population_selected']))

    def test_failure_after_genotype_commit_and_population_not_formal(self):
        directory, config = self.root/'fault', tiny()
        def interrupted(*args):
            if '-child-0' in args[6]:
                raise RuntimeError('fault')
            return fake_evaluate(*args)
        with patch.object(pipeline, 'analyze', return_value=[]), patch.object(pipeline, 'evaluate', side_effect=interrupted):
            with self.assertRaises(RuntimeError):
                pipeline.run_pipeline(SNAPSHOT, directory, config)
        before = pipeline.read_state(directory)['generations'][0]['children']
        with patch.object(pipeline, 'analyze', return_value=[]), patch.object(pipeline, 'evaluate', side_effect=fake_evaluate):
            result = pipeline.run_pipeline(SNAPSHOT, directory, config)
        self.assertEqual(result['generations'][0]['children'], before+result['generations'][0]['children'][len(before):])
        self.assertNotEqual(result['generations'][0]['population_selected'], result['generations'][0]['population_before'])
        self.assertFalse(result['formal_adoption'])


if __name__ == '__main__':
    unittest.main()

import json
import os
import sqlite3
from dataclasses import replace
from pathlib import Path
from random import Random
import tempfile
import unittest
from contextlib import closing

from poketcgsim.agents import evaluation
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.policy import Heuristic, choose as old_choose
from poketcgsim.agents.tactical.features import features
from poketcgsim.agents.tactical.policy import config, choose, from_document, load, version_for
from poketcgsim.agents.tactical.projection import active_route, goal_missing, project
from poketcgsim.agents.tactical.projection import actual_followups
from poketcgsim.agents.tactical.features import acceleration_bound
from poketcgsim.agents.versions import CURRENT, choose_version
from poketcgsim.replay.history import ReplayHistory
from poketcgsim.rules.engine import apply_action, legal_actions
from poketcgsim.simulation.batch import BatchConfig, BatchStore, compatible_identity, identity, run_batch
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.ui.session import ManualMatch
from test_s5 import SNAPSHOT, scenario
from test_s4_batch import batch_fixture


def evaluator(match, deck='rayquaza'):
    return Heuristic(agent_observation(match._state, 0), deck, 'deck')


class TacticalTests(unittest.TestCase):
    def test_energy_projections_match_shared_engine_without_mutation(self):
        matches = [batch_fixture('golden_flame'), batch_fixture('retreat'),
            scenario(('rayquaza', 'lucario'), ({'active': ['50396'], 'energy': ['50609', '50610'],
                'bench': [['48543']], 'hand': ['49354', '50609']}, {'active': ['43761']}))]
        seen = set()
        for match in matches:
            before = match._state
            e = evaluator(match)
            for action in legal_actions(before):
                if action.kind not in ('attach', 'golden_flame', 'energy_switch', 'retreat'):
                    continue
                projected = project(e, action)
                after, _ = apply_action(before, action)
                actual = Heuristic(agent_observation(after, 0), 'rayquaza', 'deck')
                self.assertEqual(projected.active, actual.active)
                self.assertEqual(set(projected.field), set(actual.field))
                self.assertEqual(projected.hand, actual.hand)
                self.assertEqual(projected.o['attached_energy'], actual.o['attached_energy'])
                self.assertEqual(match._state, before)
                seen.add(action.kind)
        self.assertEqual(seen, {'attach', 'golden_flame', 'energy_switch', 'retreat'})

    def test_retreat_does_not_destroy_near_ready_rayquaza_but_protection_survives(self):
        match = scenario(('rayquaza', 'lucario'), ({'active': ['50396'], 'energy': ['50609', '50609'],
            'bench': [['48543']]}, {'active': ['43761']}))
        e = evaluator(match)
        action = next(a for a in e.o['actions'] if a.kind == 'retreat')
        self.assertEqual(goal_missing(e, e.active), 1)
        self.assertLess(sum(f.value for f in features(e, action) if f.code == 'route_preservation'), -100)
        result = choose(e.o, 'rayquaza', 'deck', 42, config(CURRENT))
        self.assertNotEqual(result.selected.action.kind, 'retreat')
        # A real switch to a ready attacker is not blocked by a blanket rule.
        rescue = scenario(('rayquaza', 'lucario'), ({'active': ['50396'], 'energy': ['50609', '50609'],
            'damage': 250, 'bench': [['50396']], 'hand': ['50609', '50610', '50610']}, {'active': ['43761']}))
        board = rescue._state.players[0]
        ready = replace(board.bench[0], attached=board.hand)
        changed = rescue._state.board(0, replace(board, hand=(), bench=(ready,)))
        obs = agent_observation(changed, 0)
        candidate = choose(obs, 'rayquaza', 'deck', 42, config(CURRENT))
        self.assertEqual(candidate.selected.action.kind, 'retreat')
        self.assertEqual(candidate.selected.action.target, ready.stack[0])

    def test_typed_colors_and_known_hand_attachment_route(self):
        match = scenario(('rayquaza', 'lucario'), ({'active': ['50396'], 'energy': ['50609', '50609'],
            'hand': ['50610']}, {'active': ['43761']}))
        e = evaluator(match)
        self.assertTrue(active_route(e))
        obs = {**e.o, 'attached_energy': True}
        self.assertFalse(active_route(Heuristic(obs, 'rayquaza', 'deck')))
        # Enough total cards with the wrong colors is still not an attack route.
        player = match._state.players[0]
        electric = player.hand[0]
        changed = match._state.board(0, replace(player, hand=(), active=replace(player.active, attached=(electric,))))
        self.assertFalse(active_route(Heuristic(agent_observation(changed, 0), 'rayquaza', 'deck')))

    def test_hidden_permutation_and_rng_do_not_change_candidate(self):
        match = scenario(('rayquaza', 'lucario'), ({'active': ['50396'], 'energy': ['50609', '50609'],
            'bench': [['48543']], 'hand': ['50610']}, {'active': ['43761']}))
        original = match._state
        other = original.players[1]
        changed = original.board(1, replace(other, deck=tuple(reversed(other.deck)), prizes=tuple(reversed(other.prizes)), hand=tuple(reversed(other.hand))))
        changed = replace(changed, rng=Random(777).getstate())
        c = config(CURRENT)
        self.assertEqual(choose(agent_observation(original, 0), 'rayquaza', 'deck', 4, c),
                         choose(agent_observation(changed, 0), 'rayquaza', 'deck', 4, c))

    def test_fatal_bomb_refused_and_immediate_win_kept(self):
        match = scenario(('lucario', 'rayquaza'), ({'active': ['43761', '50912'], 'energy': ['50752', '50752'],
            'bench': [['45893', '46726']]}, {'active': ['50396']}))
        state = match._state
        other = state.players[1]
        state = state.board(1, replace(other, prizes=other.prizes[:1], deck=other.deck+other.prizes[1:]))
        obs = agent_observation(state, 0)
        self.assertNotEqual(choose(obs, 'lucario', 'deck', 4, config(CURRENT)).selected.action.kind, 'bomb')
        # The old exact-win factors take priority over all new tactical features.
        target = state.players[1].active
        state = state.board(1, replace(state.players[1], active=replace(target, damage=250)))
        own = state.players[0]
        state = state.board(0, replace(own, prizes=own.prizes[:1], deck=own.deck+own.prizes[1:]))
        obs = agent_observation(state, 0)
        result = choose(obs, 'lucario', 'deck', 4, config(CURRENT))
        self.assertTrue(any(f.code == 'win' and f.value >= 500 for f in result.selected.factors))

    def test_public_bomb_availability_and_no_private_hand_assumption(self):
        match = scenario(('water', 'lucario'), ({'active': ['49653', '49654'], 'energy': ['47905'], 'damage': 300},
            {'active': ['43761'], 'bench': [['45893', '46726']]}))
        e = evaluator(match, 'water')
        attack = next(a for a in e.o['actions'] if a.kind == 'attack')
        self.assertTrue(any(f.code == 'public_bomb' and f.value < 0 for f in features(e, attack)))
        disabled = Heuristic({**e.o, 'ability_enabled': {k: False for k in e.o['ability_enabled']}}, 'water', 'deck')
        self.assertFalse(any(f.code == 'public_bomb' for f in features(disabled, attack)))

    def test_copy_route_uses_only_legally_known_top(self):
        match = scenario(('slowking', 'rayquaza'), ({'active': ['45977', '45978'], 'energy': ['48307', '48307']}, {'active': ['50396']}))
        e = evaluator(match, 'slowking')
        attack = next(a for a in e.o['actions'] if a.kind == 'attack' and e.definition(e.active.stack[-1]).attack.effect == 'inspiration')
        unknown = sum(f.value for f in features(e, attack) if f.code == 'copy_route')
        known = Heuristic({**e.o, 'known_top': ('official:45922',)}, 'slowking', 'deck')
        self.assertGreater(sum(f.value for f in features(known, attack) if f.code == 'copy_route'), unknown)

    def test_draw_horizon_includes_shuffle_back_and_lock_transition(self):
        match = scenario(('dragapult', 'rayquaza'), ({'active': ['46779', '46780'], 'hand': ['50855']}, {'active': ['50396']}))
        e = evaluator(match, 'dragapult')
        draw = next(a for a in e.o['actions'] if a.kind == 'scouting_orders')
        low = Heuristic({**e.o, 'players': ({**e.own, 'deck_count': 1}, e.other)}, 'dragapult', 'deck')
        self.assertTrue(any(f.code == 'deck_horizon' for f in features(low, draw)))
        self.assertFalse(any(f.code == 'deck_horizon' for f in features(e, draw)))
        lillie = next(a for a in e.o['actions'] if a.kind == 'lillie')
        # A shuffle-back is counted, rather than treating all draws as discard.
        plenty = {**low.own, 'hand': low.hand*10, 'hand_count': len(low.hand)*10}
        reshuffle = Heuristic({**low.o, 'players': (plenty, low.other)}, 'dragapult', 'deck')
        self.assertFalse(any(f.code == 'deck_horizon' for f in features(reshuffle, lillie)))

    def test_real_followups_do_not_assume_future_evolution_or_unlock(self):
        match = scenario(('water', 'lucario'), ({'active': ['49653', '49654'], 'energy': ['47905', '47905', '47905'],
            'bench': [['46705']], 'hand': ['47905']}, {'active': ['43761']}))
        board = match._state.players[0]
        board = replace(board, hand=(), bench=(replace(board.bench[0], attached=board.hand),))
        state = match._state.board(0, board)
        e = Heuristic(agent_observation(state, 0), 'water', 'deck')
        self.assertEqual(goal_missing(e, e.field[1]), 0)
        self.assertEqual(actual_followups(e), 0)
        # Switching out clears the original active's attack lock, like the engine.
        state = state.board(0, replace(board, active=replace(board.active, attack_lock_turn=state.turn)))
        e = Heuristic(agent_observation(state, 0), 'water', 'deck')
        move = next(a for a in e.o['actions'] if a.kind == 'retreat')
        after = project(e, move)
        old = next(p for p in after.field if p.stack[0] == board.active.stack[0])
        self.assertEqual(old.attack_lock_turn, 0)

    def test_public_acceleration_is_bounded_by_observed_sources(self):
        match = scenario(('lucario', 'rayquaza'), ({'active': ['43761']},
            {'active': ['50396'], 'energy': ['50609', '50610'], 'bench': [['48543']]}))
        e = evaluator(match, 'lucario')
        self.assertGreater(acceleration_bound(e, e.active), 0)
        disabled = Heuristic({**e.o, 'ability_enabled': {k: False for k in e.o['ability_enabled']}}, 'lucario', 'deck')
        self.assertEqual(acceleration_bound(disabled, disabled.active), 0)

    def test_gui_displays_candidate_and_new_factor_labels(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from poketcgsim.ui.desktop import MatchWindow, REASON_NAMES
        from poketcgsim.agents.tactical.features import NAMES
        app = QApplication.instance() or QApplication([])
        window = MatchWindow(SNAPSHOT)
        window.images.online = False
        version = version_for(CURRENT)
        window.session = ManualMatch(SNAPSHOT, ('rayquaza', 'lucario'), 713002,
                                     controllers=('ai', 'ai'), policy=version)
        for _ in range(30):
            if window.session.can_ai_step:
                window.session.ai_step()
        window.session.set_full_info(True)
        window.render()
        self.assertTrue(all(REASON_NAMES[k] == v for k, v in NAMES.items()))
        self.assertEqual(window.session.history.ai_version, version)
        window.close()
        app.processEvents()

    def test_version_parser_replay_and_tamper_rejection(self):
        version = version_for(CURRENT)
        self.assertEqual(load(version), config(CURRENT))
        with self.assertRaises(ValueError):
            load('s11h-'+'0'*16)
        match = ManualMatch(SNAPSHOT, ('rayquaza', 'lucario'), 713000, controllers=('ai', 'ai'), policy=version)
        for _ in range(30):
            if match.can_ai_step:
                match.ai_step()
        doc = match.history.document()
        restored = ReplayHistory.from_document(doc)
        self.assertEqual(restored.current.hash, match.history.current.hash)
        sample = next(n['decision'] for n in doc['snapshots'].values() if n.get('decision'))
        self.assertEqual(from_document(sample).document(), sample)
        sample['candidates'][0]['factors'] = (*sample['candidates'][0]['factors'], {'code': 'invented', 'value': 1})
        with self.assertRaises(ValueError):
            from_document(sample)

    def test_batch_resume_fingerprint_and_retained_current(self):
        version = version_for(CURRENT)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'tactical.ptcgbatch.sqlite3'
            cfg = BatchConfig(2, (('rayquaza', 'lucario'),), (version, CURRENT), seed=713001)
            run_batch(SNAPSHOT, cfg, path, workers=1, invocation_limit=1)
            result = run_batch(SNAPSHOT, cfg, path, workers=1)
            self.assertEqual(result['processed'], 2)
            parallel = Path(folder)/'parallel.ptcgbatch.sqlite3'
            run_batch(SNAPSHOT, cfg, parallel, workers=2, chunk_size=1)
            def hashes(db):
                with closing(sqlite3.connect(db)) as con:
                    return [json.loads(r[0])['state_hash'] for r in con.execute('select report from results order by id')]
            self.assertEqual(hashes(path), hashes(parallel))
            fingerprint = identity(SNAPSHOT, cfg)
            changed = json.loads(json.dumps(fingerprint))
            changed['sources']['agents/tactical/features.py'] = 'tampered'
            self.assertFalse(compatible_identity(changed, fingerprint))
        e = evaluator(batch_fixture('golden_flame'))
        self.assertEqual(choose_version(CURRENT, e.o, 'rayquaza', 'deck', 42), old_choose(e.o, 'rayquaza', 'deck', 42))

    def test_audited_old_search_dispatch_is_compatible_but_source_tamper_is_not(self):
        from poketcgsim.agents.search.config import defaults
        search = next(iter(defaults()))
        current = identity(SNAPSHOT, BatchConfig(2, (('rayquaza', 'lucario'),), (CURRENT, search), seed=713003))
        old = json.loads(json.dumps(current))
        from poketcgsim.simulation import batch
        compatibility = json.loads(Path(batch.__file__).with_name('s8_compatibility.json').read_text(encoding='utf-8'))
        old['sources']['agents/versions.py'] = compatibility['s10']['agents/versions.py']
        self.assertTrue(compatible_identity(old, current))
        key = next(k for k in old['sources'] if k.startswith('agents/search/'))
        old['sources'][key] = 'tampered'
        self.assertFalse(compatible_identity(old, current))

    def test_new_candidate_cannot_be_silently_used_as_s9_weights(self):
        version = version_for(CURRENT)
        with self.assertRaises(ValueError):
            evaluation.load_version(version)
        self.assertFalse(load(version)['optimized'])
        # Candidate configuration must not hand out the retained base's cache.
        try:
            working = config('s9-8ba8620b63aa239f')
        except ValueError:
            return  # A fresh clone can have only the formal-base candidate.
        before = evaluation.cached_parameters('s9-8ba8620b63aa239f')['common']['risk']
        working['base_parameters']['common']['risk'] = -1
        self.assertEqual(evaluation.cached_parameters('s9-8ba8620b63aa239f')['common']['risk'], before)


if __name__ == '__main__':
    unittest.main()

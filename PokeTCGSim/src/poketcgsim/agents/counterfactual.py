"""Paired information-set rollouts on the shared engine, with bounded budgets."""
from dataclasses import dataclass, asdict
from math import log, sqrt
from random import Random
from statistics import mean

from poketcgsim.agents.analysis import inspect_decision, remaining_prizes
from poketcgsim.agents.common_strategy import selected_attack
from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.observation import known_top
from poketcgsim.agents.sampling import sample_decision_state, public_known_hand, supported_phase
from poketcgsim.agents.versions import observe_version, choose_version
from poketcgsim.rules.engine import apply_action, legal_actions
from poketcgsim.replay.snapshot import state_hash


@dataclass(frozen=True)
class RolloutEntry:
    state: object
    action: object
    events: tuple


def rollout(state, first_action, history, actor, known, seed, limit):
    initial = state
    entries = []
    first_attack = None
    action = first_action
    for _ in range(limit):
        if state.phase == 'finished':
            break
        if action is None:
            obs = observe_version(history.ai_version, state, state.current, entries)
            # Only the original actor's known top is available at the root;
            # the hypothetical opponent starts with no private past history.
            obs['known_top'] = known_top(entries, state.current, known if state.current == actor else ())
            choice = choose_version(history.ai_version, obs, history.decks[state.current]['deck_id'], history.ai_config['policy'], seed)
            action = choice.selected.action
        if action.actor == actor and action.kind == 'attack' and first_attack is None:
            first_attack = state.turn
        state, events = apply_action(state, action)
        entries.append(RolloutEntry(state, action, events))
        action = None
    return {'finished': state.phase == 'finished', 'winner': state.winner if state.phase == 'finished' else None,
            'reason': state.reason if state.phase == 'finished' else 'step_limit', 'steps': state.step-initial.step,
            'prizes_taken': remaining_prizes(initial, actor)-remaining_prizes(state, actor),
            'prizes_lost': remaining_prizes(initial, 1-actor)-remaining_prizes(state, 1-actor),
            'first_attack_turn': first_attack}


def wilson(wins, n):
    if not n:
        return None
    z = 1.96
    p = wins/n
    centre = (p+z*z/(2*n))/(1+z*z/n)
    half = z*sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return [max(0, centre-half), min(1, centre+half)]


def summarize_pairs(pairs, actor):
    complete = [p for p in pairs if p['original']['finished'] and p['alternative']['finished']]
    n = len(complete)
    result = {'paired_complete': n, 'paired_incomplete': len(pairs)-n}
    for key in ('original', 'alternative'):
        wins = sum(p[key]['winner'] == actor for p in complete)
        draws = sum(p[key]['winner'] is None for p in complete)
        attacks = [p[key]['first_attack_turn'] for p in complete if p[key]['first_attack_turn'] is not None]
        result[key] = {'wins': wins, 'losses': n-wins-draws, 'draws': draws, 'win_rate': wins/n if n else None,
                       'win_interval_95': wilson(wins, n), 'mean_prizes_taken': mean(p[key]['prizes_taken'] for p in complete) if n else None,
                       'mean_prizes_lost': mean(p[key]['prizes_lost'] for p in complete) if n else None,
                       'mean_first_attack_turn': mean(attacks) if attacks else None, 'attack_observed': len(attacks)}
    differences = [int(p['alternative']['winner'] == actor)-int(p['original']['winner'] == actor) for p in complete]
    delta = mean(differences) if n else None
    half = sqrt(2*log(40)/n) if n else None
    result['win_rate_difference'] = delta
    # Bounded paired differences in [-1, 1]; conservative even if every
    # observed pair agrees, so a small sample never implies zero uncertainty.
    result['paired_difference_interval_95_hoeffding'] = ([max(-1, delta-half), min(1, delta+half)] if half is not None else None)
    result['mean_prizes_taken_difference'] = mean(p['alternative']['prizes_taken']-p['original']['prizes_taken'] for p in complete) if n else None
    result['mean_prizes_lost_difference'] = mean(p['alternative']['prizes_lost']-p['original']['prizes_lost'] for p in complete) if n else None
    attack_differences = [p['alternative']['first_attack_turn']-p['original']['first_attack_turn'] for p in complete
                          if p['alternative']['first_attack_turn'] is not None and p['original']['first_attack_turn'] is not None]
    result['mean_first_attack_turn_difference'] = mean(attack_differences) if attack_differences else None
    result['paired_attack_observed'] = len(attack_differences)
    return result


def compare_decision(history, position, alternative_index, *, samples=8, seed=7001, step_limit=400, cancelled=None):
    if type(samples) is not int or not 2 <= samples <= 64 or type(step_limit) is not int or not 1 <= step_limit <= 1000:
        raise ValueError('サンプル2〜64、各展開1〜1000ステップを指定してください')
    context = inspect_decision(history, position)
    if not supported_phase(context['phase']):
        raise ValueError('未確認サイドの位置選択・終了状態は比較対象外です。判断境界を指定してください')
    decision = context['decision']
    if type(alternative_index) is not int or not 0 <= alternative_index < len(decision.candidates) or alternative_index == decision.selected_index:
        raise ValueError('別の合法手を指定してください')
    state = history.path[position-1].state
    original, alternative = decision.selected.action, decision.candidates[alternative_index].action
    obs = dict(context['observation'])
    actor = context['actor']
    obs['known_opponent_hand'] = public_known_hand(history.path[:position], 1-actor)
    evaluator = Heuristic(obs, history.decks[actor]['deck_id'], 'deck')
    def describe(action):
        def printing(card):
            if card not in obs['visible_definitions']:
                return None
            pokemon = next((p for p in evaluator.field+evaluator.opposing if card in p.stack), None)
            return obs['visible_definitions'][pokemon.stack[-1] if pokemon else card].id
        return {'attack': selected_attack(evaluator, action).name if action.kind in ('attack', 'copy_attack') else None,
                'printings': [value for card in (action.card, action.target, *action.payment) if (value := printing(card))]}
    pairs = []
    rejected = 0
    rng = Random(seed)
    for _ in range(samples):
        if cancelled and cancelled():
            raise ValueError('比較をキャンセルしました')
        sample_seed = rng.getrandbits(64)
        sampled = sample_decision_state(state, obs, sample_seed)
        legal = legal_actions(sampled)
        if original not in legal or alternative not in legal:
            rejected += 1
            continue
        ai_seed = rng.getrandbits(64)
        pair = {'sample_seed': sample_seed, 'ai_seed': ai_seed, 'sample_hash': state_hash(sampled)}
        for key, action in (('original', original), ('alternative', alternative)):
            pair[key] = rollout(sampled, action, history, actor, obs.get('known_top', ()), ai_seed, step_limit)
        pairs.append(pair)
    return {'position': position, 'turn': state.turn, 'actor': actor, 'ai_version': history.ai_version,
            'source_state_hash': state_hash(state), 'original_action': asdict(original), 'alternative_action': asdict(alternative),
            'original_detail': describe(original), 'alternative_detail': describe(alternative),
            'alternative_index': alternative_index, 'sample_seed': seed, 'requested_samples': samples, 'rejected_samples': rejected,
            'step_limit': step_limit, 'model': 'registered-recipes/public-zones/own-hand/public-reveals/known-top',
            'summary': summarize_pairs(pairs, actor), 'pairs': pairs}

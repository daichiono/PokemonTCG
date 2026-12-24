"""S12 research-only copy of shared Headless: recipe keys map to unchanged AI family profiles.
Only profile-name mapping differs; no policy/evaluation changes.
"""
import os
from time import perf_counter, process_time

from poketcgsim.agents.observation import KnownTopTracker
from poketcgsim.agents.policy import AI_STEP_LIMIT
from poketcgsim.agents.versions import is_supported, observe_version, choose_version
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.rules.engine import start_game, apply_action
from poketcgsim.simulation.metrics import peak_rss_bytes
from poketcgsim.simulation.official_match import compile_deck, available_definitions


class PreparedDecks:
    """Compile official printing references once per worker, not per match."""
    def __init__(self, snapshot, deck_ids):
        self.recipes = {name: compile_deck(snapshot.deck(name)) for name in sorted(set(deck_ids))}
        self.definitions = available_definitions()
        self.pairs = {}
        self.profile_ids = {name: snapshot.deck(name).deck_id for name in sorted(set(deck_ids))}

    def start(self, decks, seed, first):
        if decks not in self.pairs:
            cards = tuple(self.recipes[deck] for deck in decks)
            definitions = tuple(self.definitions[key] for key in sorted(set(cards[0]+cards[1])))
            self.pairs[decks] = cards, definitions
        cards, definitions = self.pairs[decks]
        return start_game(cards, definitions, seed, first)


def run_headless(prepared, decks, versions, seed, first, *, strategy='deck', ai_seed=None, step_limit=AI_STEP_LIMIT,
                 timeout_seconds=None, log_actions=False, on_decision=None):
    if len(versions) != 2 or any(not is_supported(version) for version in versions):
        raise ValueError('AIバージョンが不正です')
    if type(step_limit) is not int or not 1 <= step_limit <= AI_STEP_LIMIT:
        raise ValueError(f'ステップ上限は1〜{AI_STEP_LIMIT}です')
    if timeout_seconds is not None and timeout_seconds <= 0:
        raise ValueError('タイムアウトは正の秒数を指定してください')
    started = perf_counter()
    cpu_started = process_time()
    state = prepared.start(tuple(decks), seed, first)
    setup_seconds = perf_counter()-started
    trackers = (KnownTopTracker(0), KnownTopTracker(1))
    ai_seed = seed+1000003 if ai_seed is None else ai_seed
    error = None
    timed_out = False
    first_attack = [None, None]
    decision_seconds = [0.0, 0.0]
    decisions = [0, 0]
    apply_seconds = 0.0
    action_log = [] if log_actions else None
    search_seconds = [0.0, 0.0]
    search_transitions = [0, 0]
    search_history = []
    has_search = any(v.startswith('s10-') for v in versions)
    has_planner = any(v.startswith(('s11j-', 's11jb-', 's11j2-', 's11j3-', 's11jc-', 's11j4-')) for v in versions)
    if has_planner and not has_search:
        from poketcgsim.agents.planner.adapter import PlannerEntry
        search_history.append(PlannerEntry(state, None, ()))
    while state.phase != 'finished' and state.step < step_limit:
        if timeout_seconds is not None and perf_counter()-started >= timeout_seconds:
            timed_out = True
            break
        before = state
        actor = before.current
        try:
            clock = perf_counter()
            observation = observe_version(versions[actor], before, actor, search_history)
            observation['known_top'] = trackers[actor].known
            decision = choose_version(versions[actor], observation, prepared.profile_ids[decks[actor]], strategy, ai_seed)
            if hasattr(decision, 'search'):
                search_seconds[actor] += decision.search['seconds']
                search_transitions[actor] += decision.search['transitions']
            decision_duration = perf_counter()-clock
            decision_seconds[actor] += decision_duration
            observation['_headless_decision_ms'] = 1000*decision_duration
            decisions[actor] += 1
            action = decision.selected.action
            clock = perf_counter()
            state, events = apply_action(before, action)
            apply_seconds += perf_counter()-clock
        except (ValueError, RuntimeError) as exc:
            error = str(exc)
            break
        for tracker in trackers:
            tracker.advance(state, action, events)
        if has_search:
            from poketcgsim.agents.search.core import Entry
            search_history.append(Entry(state, action, events))
        elif has_planner:
            from poketcgsim.agents.planner.adapter import PlannerEntry
            search_history.append(PlannerEntry(state, action, events, decision))
        if action.kind == 'attack' and first_attack[actor] is None:
            first_attack[actor] = before.turn
        if action_log is not None:
            action_log.append({'step': state.step, 'turn': before.turn, 'actor': actor, 'kind': action.kind,
                               'events': [{'kind': e.kind, 'actor': e.actor, 'value': e.value, 'count': len(e.cards)}
                                          for e in events[1:] if e.kind in ('damage', 'damage_counters', 'knockout', 'draw', 'attach', 'coin')]})
        if on_decision:
            on_decision(before, decision, observation, state, events)
    completed = state.phase == 'finished'
    reason = state.reason if completed else 'error' if error else 'timeout' if timed_out else 'step_limit'
    report = {'decks': list(decks), 'versions': list(versions), 'seed': seed, 'ai_seed': ai_seed, 'first': first,
              'completed': completed, 'winner': state.winner if completed else None, 'error': error, 'reason': reason,
              'steps': state.step, 'turns': state.turn, 'first_attack': first_attack, 'decision_seconds': decision_seconds,
              'decisions': decisions, 'apply_seconds': apply_seconds, 'setup_seconds': setup_seconds,
              'state_hash': state_hash(state), 'seconds': perf_counter()-started, 'cpu_seconds': process_time()-cpu_started,
              'worker_pid': os.getpid(), 'peak_rss_bytes': peak_rss_bytes(), 'search_seconds': sum(search_seconds) if has_search else None}
    if has_search:
        report.update(search_seconds_by_player=search_seconds, search_transitions=search_transitions)
    if action_log is not None:
        report['action_log'] = action_log
    return report

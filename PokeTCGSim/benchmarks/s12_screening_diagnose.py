"""One bounded functional reproduction of the saved Baseline step-limit case.

Never overwrite screening DBs or add independent seeds. Full private zones are
not exported. The last public actions and state counts are diagnostic evidence.
"""
import ctypes
import json
import multiprocessing as mp
import sqlite3
from collections import Counter, deque
from contextlib import closing

from s12_screening import ROOT, LOCAL, snapshot, prepare
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.training.resources import Job
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.replay.snapshot import validate_state


def child(gate, ack):
    gate.wait()
    try:
        prepare()
        path = LOCAL / 'screening/Baseline__Baseline.sqlite3'
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            old = next(json.loads(row[0]) for row in db.execute('select report from results order by id')
                       if not json.loads(row[0])['completed'])
        tail = deque(maxlen=40); kinds = Counter()

        def inspect(before, decision, observation, after, events):
            validate_state(after)
            kind = decision.selected.action.kind
            kinds[kind] += 1
            tail.append({'turn': before.turn, 'actor': before.current, 'action': kind,
                         'phase': before.phase,
                         'active_printings': [before.definition(b.active.stack[-1]).id if b.active else None for b in before.players],
                         'deck_counts': [len(b.deck) for b in before.players],
                         'prize_counts': [len(b.prizes) for b in before.players]})

        result = run_headless(PreparedDecks(snapshot(), old['decks']), tuple(old['decks']), tuple(old['versions']),
                              old['seed'], old['first'], on_decision=inspect, timeout_seconds=90)
        assert (result['state_hash'], result['reason'], result['steps']) == (old['state_hash'], old['reason'], old['steps'])
        assert result['reason'] == 'step_limit' and result['error'] is None
        document = {
            'schema': 's12-screening-diagnosis-1', 'source_batch': path.name, 'source_id': old['id'],
            'seed': old['seed'], 'state_hash_matches': True, 'reason': result['reason'],
            'steps': result['steps'], 'turns': result['turns'], 'all_transitions_validated': True,
            'action_counts': dict(kinds), 'last_public_actions': list(tail),
            'seconds': result['seconds'], 'functional_replay_games': 1, 'new_independent_games': 0,
            'screening_rows_overwritten': 0,
            'interpretation': 'Retained Baseline policy reaches the fixed step limit through legal actions; not an engine exception.'}
        write_json(LOCAL / 'baseline-step-limit-functional-trace.json', document)
        public = {k: v for k, v in document.items() if k != 'last_public_actions'}
        public['terminal_window_action_counts'] = dict(Counter(r['action'] for r in tail))
        public['private_trace_git_excluded'] = True
        write_json(ROOT / 'benchmarks/S12_SCREENING_DIAGNOSIS.json', public)
        ack.value = 1
    except BaseException as exc:
        write_json(LOCAL / 'diagnosis-error.json', {'error': str(exc)})
        ack.value = -1


def main():
    ctx = mp.get_context('spawn'); gate, ack = ctx.Event(), ctx.Value('i', 0)
    job = Job(4096); job.info.Basic.Flags |= 0x20; job.info.Basic.Priority = 0x4000
    if not job.api.SetInformationJobObject(job.handle, 9, ctypes.byref(job.info), ctypes.sizeof(job.info)):
        raise ctypes.WinError(ctypes.get_last_error())
    process = ctx.Process(target=child, args=(gate, ack))
    try:
        process.start(); job.assign(process); gate.set(); process.join(30)
        if process.is_alive():
            job.terminate(); process.join(2)
            raise ValueError('Diagnostic functional cap reached')
        assert ack.value == 1, 'Diagnostic reproduction failed; see local error'
    finally:
        job.close()
    print('DIAGNOSED one functional replay, zero screening overwrites', flush=True)


if __name__ == '__main__':
    main()

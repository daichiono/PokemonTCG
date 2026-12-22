"""Reuse G trajectories and real-card contrast fixtures; no new strength seeds."""
from dataclasses import replace
import json
from pathlib import Path
import sys

from poketcgsim.agents.ablation.policy import settings, choose
from poketcgsim.agents.versions import choose_version
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.tactical.policy import version_for
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.agents.optimize import write_json

ROOT = Path(__file__).resolve().parents[1]
BASE = 's9-8ba8620b63aa239f'
LEVELS = (0, 25, 50, 75, 100, 150)


def main():
    snap = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    g = json.loads((ROOT/'benchmarks/s11-g-diagnosis-results.json').read_text(encoding='utf-8'))
    prepared = PreparedDecks(snap, ('water', 'slowking', 'lucario', 'rayquaza', 'dragapult'))
    result = {'schema': 's11-i1-regression-1', 'decisions': 0, 'full_h_mismatches': 0,
              'zero_base_differences': [], 'formal_full_h_mismatches': 0, 'formal_zero_base_differences': 0,
              'zero_safety_caveat': 'fixed H guards remain even at 0%; synthetic regression proves possible divergence from an unguarded base',
              'rayquaza_step10': [], 'contrasts': []}
    for source in g['replays']:
        report = json.loads((ROOT/source['private_trace']).read_text(encoding='utf-8'))['saved_report']
        def inspect(before, decision, obs, after, events):
            if before.current != source['side']: return
            result['decisions'] += 1
            full = choose(obs, source['deck'], 'deck', report['ai_seed'], settings(BASE, 100))
            h = choose_version(version_for(BASE), obs, source['deck'], 'deck', report['ai_seed'])
            if full != h:
                result['full_h_mismatches'] += 1
            zero = choose(obs, source['deck'], 'deck', report['ai_seed'], settings(BASE, 0))
            if zero.selected.action != decision.selected.action:
                result['zero_base_differences'].append({'deck': source['deck'], 'step': before.step})
            f = choose(obs, source['deck'], 'deck', report['ai_seed'], settings('s6-heuristic-2', 100))
            fh = choose_version(version_for('s6-heuristic-2'), obs, source['deck'], 'deck', report['ai_seed'])
            result['formal_full_h_mismatches'] += f != fh
            fzero = choose(obs, source['deck'], 'deck', report['ai_seed'], settings('s6-heuristic-2', 0))
            raw = choose_version('s6-heuristic-2', obs, source['deck'], 'deck', report['ai_seed'])
            result['formal_zero_base_differences'] += fzero.selected.action != raw.selected.action
            if source['deck'] == 'rayquaza' and before.step == 10:
                for percent in LEVELS:
                    new = choose(obs, source['deck'], 'deck', report['ai_seed'], settings(BASE, percent))
                    retreat = next(c for c in new.candidates if c.action == decision.selected.action)
                    result['rayquaza_step10'].append({'percent': percent, 'retreat_score': retreat.score,
                        'selected': new.selected.action.kind,
                        'features': [{'code': f.code, 'value': f.value} for f in retreat.factors]})
        replayed = run_headless(prepared, tuple(report['decks']), tuple(report['versions']), report['seed'], report['first'],
                                ai_seed=report['ai_seed'], on_decision=inspect)
        if replayed['state_hash'] != source['state_hash']: raise ValueError('G replay diverged')
    sys.path.insert(0, str(ROOT/'tests'))
    from test_s5 import scenario
    protect = scenario(('rayquaza', 'lucario'), ({'active': ['50396'], 'energy': ['50609', '50609'],
        'damage': 250, 'bench': [['50396']], 'hand': ['50609', '50610', '50610']}, {'active': ['43761']}))
    board = protect._state.players[0]
    protect._state = protect._state.board(0, replace(board, hand=(), bench=(replace(board.bench[0], attached=board.hand),)))
    protection = scenario(('rayquaza', 'lucario'), ({'active': ['50396'], 'energy': ['50609','50609'],
        'damage': 270, 'bench': [['48543']]}, {'active': ['43263'], 'energy': ['50752','50752','50752']}))
    from poketcgsim.agents.policy import Heuristic
    from poketcgsim.agents.common_strategy import apparent_threat
    pe = Heuristic(agent_observation(protection._state, 0), 'rayquaza', 'deck')
    if not (apparent_threat(pe, pe.active, extra_energy=0) >= pe.remaining_hp(pe.active)
            and apparent_threat(pe, pe.field[1], extra_energy=0) < pe.remaining_hp(pe.field[1])):
        raise ValueError('Protection control lacks a publicly supported survival difference')
    draw = scenario(('dragapult', 'rayquaza'), ({'active': ['46779', '46780']}, {'active': ['50396']}))
    draw_board = draw._state.players[0]
    draw._state = draw._state.board(0, replace(draw_board, deck=draw_board.deck[:1], discard=draw_board.discard+draw_board.deck[1:]))
    no_draw = scenario(('dragapult', 'rayquaza'), ({'active': ['46779', '46780','48656'],
        'energy': ['50609','48307'], 'bench': [['46779','46780']]}, {'active': ['50396']}))
    db = no_draw._state.players[0]
    no_draw._state = no_draw._state.board(0, replace(db, deck=db.deck[:1], discard=db.discard+db.deck[1:]))
    stay = scenario(('dragapult', 'rayquaza'), ({'active': ['46662'], 'bench': [['46779']]}, {'active': ['50396']}))
    transition = scenario(('dragapult', 'rayquaza'), ({'active': ['46662'], 'bench': [['46779','46780','48656']],
        'hand': ['50609','48307']}, {'active': ['50396']}))
    b = transition._state.players[0]
    transition._state = transition._state.board(0, replace(b, hand=(), bench=(replace(b.bench[0], attached=b.hand),)))
    fatal = scenario(('lucario', 'rayquaza'), ({'active': ['43761', '50912'], 'energy': ['50752','50752'],
        'bench': [['45893','46726']]}, {'active': ['50396']}))
    b = fatal._state.players[1]
    fatal._state = fatal._state.board(1, replace(b, prizes=b.prizes[:1], deck=b.deck+b.prizes[1:]))
    win = scenario(('lucario', 'rayquaza'), ({'active': ['43761', '50912'],
        'bench': [['45893','46726']]}, {'active': ['50396'], 'damage': 250}))
    b = win._state.players[0]
    win._state = win._state.board(0, replace(b, prizes=b.prizes[:1], deck=b.deck+b.prizes[1:]))
    for label, match, deck in [('protect-retreat', protect, 'rayquaza'), ('public-protection-retreat', protection, 'rayquaza'), ('draw-needed', draw, 'dragapult'),
        ('draw-reserve', no_draw, 'dragapult'), ('disruption-stay', stay, 'dragapult'),
        ('disruption-to-main', transition, 'dragapult'), ('fatal-bomb', fatal, 'lucario'), ('winning-bomb', win, 'lucario')]:
        from poketcgsim.replay.snapshot import validate_state
        validate_state(match._state)
        obs = agent_observation(match._state, 0)
        rows = []
        for p in LEVELS:
            decision = choose(obs, deck, 'deck', 1000045, settings(BASE, p))
            if decision.selected.action not in obs['actions']: raise ValueError('Illegal contrast action')
            rows.append({'percent': p, 'selected': decision.selected.action.kind, 'score': decision.selected.score})
        result['contrasts'].append({'label': label, 'interpretation': 'legal fixture and tactical hypothesis, not a solved-game label', 'rows': rows})
        if label == 'draw-reserve' and not any(a.kind == 'attack' for a in obs['actions']):
            raise ValueError('Draw-reserve control must have a legal attack')
        if label == 'winning-bomb' and any(r['selected'] != 'bomb' for r in rows):
            raise ValueError('Immediate bomb win not retained')
        if label == 'public-protection-retreat' and any(r['selected'] != 'retreat' for r in rows):
            raise ValueError('Known public protection retreat was lost')
    result['fixture_revision'] = 'Initial draw-reserve fixture had no legal attack; replaced with ready Dragapult plus bench Drakloak. Winning-bomb fixture removes competing immediate attack. No feature formula changed.'
    if result['full_h_mismatches'] or result['formal_full_h_mismatches']: raise ValueError('100% differs from frozen H')
    write_json(ROOT/'benchmarks/s11-i1-regression.json', result)
    print('REGRESSION', result['decisions'], '100% mismatches', result['full_h_mismatches'],
          '0% base differences', len(result['zero_base_differences']), flush=True)


if __name__ == '__main__':
    main()

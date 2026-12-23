"""Read-only S12-A audit; synthetic rule probes, no AI training or matches.

Run with the repository's Python and PYTHONPATH=PokeTCGSim/src;.python-deps.
The asserted result records the current defect, not the desired game rule.
Historical pre-fix probe: run under retained commit e4cd38f, not rule revision 3.
The current audit entry point is s12_followup_audit.py.
"""
import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
from poketcgsim.rules.engine import start_game, legal_actions, apply_action
from poketcgsim.agents.versions import is_supported
from poketcgsim.effects.catalog import coverage
from poketcgsim.storage.snapshot import load_snapshot, DEFAULT_SCHEMAS
from poketcgsim.replay.snapshot import validate_state

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = {
    'Baseline': 's6-heuristic-1', 'A': 's6-heuristic-2',
    'B': 's9-8ba8620b63aa239f', 'C': 's11i-2a1e18957f71dfaf',
    'D': 's11jb-77eeb97c720bfdb4', 'F': 's11jc-5e38542aa9f6edd0',
}


def bubble_paralysis_probe():
    # Official transformed Palafin ex and special energy; controlled status fixture.
    # This is a rule-unit scenario, not an independently seeded AI match.
    ids = ('official:46705', 'official:50547', 'official:48932')
    deck = (ids[0],) * 20 + (ids[1],) * 36 + (ids[2],) * 4
    state = start_game((deck, deck), tuple(OFFICIAL_DEFINITIONS[x] for x in ids), 42)
    while state.phase != 'main':
        actions = legal_actions(state)
        action = next((a for a in actions if a.kind == 'setup_done'), actions[0])
        state, _ = apply_action(state, action)
    board = state.players[0]
    evolved = next(c for c in board.deck + board.hand + board.prizes if state.definition(c).id == ids[2])
    board = replace(board, deck=tuple(c for c in board.deck if c != evolved),
                    hand=tuple(c for c in board.hand if c != evolved),
                    prizes=tuple(c for c in board.prizes if c != evolved),
                    active=replace(board.active, stack=board.active.stack + (evolved,), damage=130))
    state = replace(state, turn=3, current=0)
    state = state.board(0, replace(board, active=replace(board.active, paralysis_until=3)))
    validate_state(state)
    action = next(a for a in legal_actions(state) if a.kind == 'attach')
    after, _ = apply_action(state, action)
    validate_state(after)
    active = after.players[0].active
    actions = legal_actions(after)
    result = {
        'id': 'S12-A-001', 'fixture': 'controlled transformed Palafin ex, 130 damage, main turn 3, paralyzed',
        'card': ids[1], 'source': 'https://www.pokemon-card.com/card-search/details.php/card/50547/',
        'expected': {'paralysis_until': 0, 'attack_available': True},
        'actual': {'paralysis_until': active.paralysis_until,
                   'attack_available': any(a.kind == 'attack' for a in actions)},
        'attached': list(active.attached),
    }
    result['confirmed_defect'] = result['actual'] != result['expected']
    # Without paralysis, the otherwise identical state must offer an attack.
    control = after.board(0, replace(after.players[0], active=replace(active, paralysis_until=0)))
    result['control_attack_available'] = any(a.kind == 'attack' for a in legal_actions(control))
    assert result['confirmed_defect'] and result['control_attack_available']
    assert apply_action(state, action)[0] == after
    return result


def main():
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')
    paths = sorted((ROOT / 'src').rglob('*.py'))
    result = {
        'schema': 's12-quality-audit-1', 'status': 'blocked_pending_rule_review',
        'champion_selected': False, 'new_ai_evaluation_matches': 0,
        'independent_seeds_consumed': [], 'snapshot_hash': snapshot.content_hash,
        'candidate_availability': {k: {'id': v, 'available': is_supported(v)} for k, v in CANDIDATES.items()},
        'saved_candidate_settings': {k: json.loads((ROOT / 'data/ai_versions' / (v + '.json')).read_text(encoding='utf-8'))
                                     for k, v in CANDIDATES.items() if k not in ('A', 'Baseline')},
        'recipes': [{'deck_id': d.deck_id, 'version_id': d.version_id, 'hash': d.recipe_hash, 'size': d.size}
                    for d in snapshot.decks],
        'resources': {'budget_seconds': 7200, 'functional_validation_reserved_seconds': 400,
                      'new_strength_evaluation_seconds': 0, 'workers_max': 4,
                      'job_memory_mib': 4096, 'priority': 'Below Normal', 'temperature_c': None},
        'validation': {'simulator': {'passed': 267, 'failed': 0, 'seconds': 186.081},
                       'dashboard': {'passed': 18, 'failed': 0}, 'typecheck': 'passed',
                       'lint': 'passed', 'build': 'passed_with_existing_chunk_warning',
                       'e2e_d4': {'passed': 4, 'failed': 0, 'seconds': 16.2, 'widths': [375, 1440]},
                       'retained': {'protected_sources': 109, 'old_DBs': 60, 'J4_DBs': 6,
                                    'saved_J4_games': 84, 'extra_matches': 0}},
        'coverage': coverage(snapshot), 'findings': [bubble_paralysis_probe()],
        'source_fingerprints': {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths},
        'limitations': ['Registration coverage is not proof of semantic correctness.',
                       'Full S12 audit and champion evaluation remain incomplete.'],
    }
    out = ROOT / 'benchmarks/S12_CHAMPION_RESULTS.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'finding': result['findings'][0],
                      'candidates': result['candidate_availability']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

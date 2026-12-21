"""Cursed Bomb scenario using synthetic Pokemon and the official FAQ."""
from dataclasses import replace
from poketcgsim.domain.game import Action, Event
from poketcgsim.effects.abilities import ability_enabled
from poketcgsim.effects.continuous import field_cards, maximum_hp

BOMB = {"test-bomb-5": 50, "test-bomb-13": 130, "official:46726": 50, "official:48596": 130}
REFERENCE = "https://www.pokemon-card.com/card-search/details.php/card/49895"
FAQ = "https://www.pokemon-card.com/rules/faq/search.php?freeword=サマヨール&regulation=all"


def _field(board):
    return ((board.active,) if board.active else ()) + board.bench


def _remove_pokemon(board, p):
    return replace(board, active=None if board.active == p else board.active,
                   bench=tuple(x for x in board.bench if x != p),
                   discard=board.discard+field_cards(p))


def legal_bomb(state):
    actor = state.current
    board = state.players[actor]
    if state.phase == "main":
        return tuple(Action(actor, "bomb", target.stack[0], source.stack[0])
                     for source in _field(board) if state.definition(source.stack[-1]).id in BOMB and ability_enabled(state, source)
                     for target in _field(state.players[1-actor]))
    if state.phase == "bomb_prize":
        return tuple(Action(actor, "bomb_prize", target=str(i)) for i in range(len(board.prizes)))
    if state.phase == "bomb_promote":
        return tuple(Action(actor, "bomb_promote", target=p.stack[0]) for p in board.bench)
    return ()


def _advance(state, events):
    turn = state.resume_player
    # Resolve outstanding prize choices before deciding victory.
    for player in (turn, 1-turn):
        if state.pending[player]:
            return replace(state, current=player, phase="bomb_prize")
    scores = []
    for owner, board in enumerate(state.players):
        scores.append(int(not board.prizes) + int(not _field(state.players[1-owner])))
    if max(scores):
        winner = None if scores[0] == scores[1] else int(scores[1] > scores[0])
        return replace(state, phase="finished", winner=winner,
                       reason="simultaneous_draw" if winner is None else "bomb_win",
                       pending=(), resume_player=None, end_after_knockouts=False)
    for player in (1-turn, turn):
        if state.players[player].active is None:
            return replace(state, current=player, phase="bomb_promote")
    if state.end_after_knockouts:
        from poketcgsim.rules.engine import begin_turn
        return begin_turn(replace(state, end_after_knockouts=False), 1-turn, events)
    return replace(state, current=turn, phase="main", pending=(), resume_player=None)


def resolve_all_knockouts(state, actor, events, end_turn=True):
    prizes = [0, 0]
    for owner in (actor, 1-actor):
        board = state.players[owner]
        for pokemon in _field(board):
            definition = state.definition(pokemon.stack[-1])
            if pokemon.damage >= maximum_hp(state, pokemon):
                board = replace(_remove_pokemon(board, pokemon), last_knockout_turn=state.turn)
                events.append(Event("knockout", owner, field_cards(pokemon)))
                prizes[1-owner] += definition.prizes
        state = state.board(owner, board)
    prizes = tuple(min(count, len(state.players[p].prizes)) for p, count in enumerate(prizes))
    return _advance(replace(state, pending=prizes, resume_player=actor, end_after_knockouts=end_turn), events)


def resolve_bomb(state, action, events):
    actor = action.actor
    board = state.players[actor]
    if action.kind == "bomb":
        from poketcgsim.rules.engine import update_pokemon
        other = state.players[1-actor]
        source = next(p for p in _field(board) if p.stack[0] == action.card)
        target = next(p for p in _field(other) if p.stack[0] == action.target)
        damage = BOMB[state.definition(source.stack[-1]).id]
        marked = replace(target, damage=target.damage+damage)
        state = state.board(1-actor, update_pokemon(other, marked))
        state = state.board(actor, replace(_remove_pokemon(board, source), last_knockout_turn=state.turn))
        events.append(Event("damage_counters", actor, (target.stack[0],), damage//10))
        events.append(Event("knockout", actor, field_cards(source)))
        prizes = [0, 0]
        prizes[1-actor] = min(len(other.prizes), state.definition(source.stack[-1]).prizes)
        if marked.damage >= maximum_hp(state, marked):
            state = state.board(1-actor, replace(_remove_pokemon(state.players[1-actor], marked), last_knockout_turn=state.turn))
            events.append(Event("knockout", 1-actor, field_cards(target)))
            prizes[actor] = min(len(board.prizes), state.definition(target.stack[-1]).prizes)
        return _advance(replace(state, pending=tuple(prizes), resume_player=actor, end_after_knockouts=False), events)
    if action.kind == "bomb_prize":
        index = int(action.target)
        card = board.prizes[index]
        state = state.board(actor, replace(board, prizes=board.prizes[:index]+board.prizes[index+1:],
                                           hand=board.hand+(card,)))
        remaining = list(state.pending)
        remaining[actor] -= 1
        return _advance(replace(state, pending=tuple(remaining)), events)
    if action.kind == "bomb_promote":
        target = next(p for p in board.bench if p.stack[0] == action.target)
        state = state.board(actor, replace(board, active=target, bench=tuple(p for p in board.bench if p != target)))
        return _advance(state, events)
    raise ValueError("unsupported bomb action")

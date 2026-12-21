"""Verified Pokemon ability handlers for the supported official printings."""
from dataclasses import replace
from poketcgsim.domain.game import Action, Event
from poketcgsim.effects.continuous import field_cards


def ability_enabled(state, pokemon):
    definition = state.definition(pokemon.stack[-1])
    if definition.has_rule and not definition.future and any(b.active and state.definition(b.active.stack[-1]).ability == "initialize" for b in state.players):
        return False
    if state.stadium and state.definition(state.stadium).id in ("official:50411-left", "official:50411-right"):
        if state.definition(pokemon.stack[-1]).kind == "evolution":
            return False
    return True


def legal_abilities(state):
    if state.phase == "scouting_choice":
        return tuple(Action(state.current, "scouting_choice", card=c)
                     for c in sorted(state.players[state.current].deck[:2]))
    if state.phase in ("hadou_choice", "meowth_choice"):
        return tuple(Action(state.current, state.phase, card=c)
                     for c in sorted(state.players[state.current].deck)
                     if state.definition(c).kind == "supporter") + (Action(state.current, state.phase),)
    if state.phase == "roar_offer":
        return (Action(state.current, "roar_accept"), Action(state.current, "roar_decline"))
    if state.phase == "mighty_offer":
        return (Action(state.current, "mighty_accept"), Action(state.current, "mighty_decline"))
    if state.phase == "meowth_offer":
        return (Action(state.current, "meowth_accept"), Action(state.current, "meowth_decline"))
    if state.phase == "mighty_choice":
        return tuple(Action(state.current, "mighty_choice", card=c)
                     for c in sorted(state.players[state.current].deck)
                     if state.definition(c).id == "official:48932") + (Action(state.current, "mighty_choice"),)
    if state.phase == "runaway_promote":
        return tuple(Action(state.current, "runaway_promote", target=p.stack[0]) for p in state.players[state.current].bench)
    if state.phase == "roar_choice":
        return tuple(Action(state.current, "roar_choice", card=c) for c in sorted(state.players[state.current].deck[:4])
                     if state.definition(c).kind == "energy" and state.definition(c).basic_energy) + (Action(state.current, "roar_choice"),)
    if state.phase != "main":
        return ()
    actor = state.current
    board = state.players[actor]
    field = ((board.active,) if board.active else ()) + board.bench
    actions = tuple(Action(actor, "scouting_orders", target=p.stack[0])
                 for p in field if state.definition(p.stack[-1]).ability == "scouting_orders"
                 and p.ability_used_turn != state.turn and ability_enabled(state, p) and board.deck)
    if board.deck and board.active and state.definition(board.active.stack[-1]).ability == "errand_dash" and not board.kangaskhan_used and ability_enabled(state, board.active):
        actions += (Action(actor, "errand_dash", target=board.active.stack[0]),)
    if len(board.bench) < 5 and any(state.definition(p.stack[-1]).is_ex and state.definition(p.stack[-1]).prizes == 3 and state.definition(p.stack[-1]).pokemon_type == "none" for p in field):
        actions += tuple(Action(actor, "excite_dive", card=c) for c in board.hand if state.definition(c).ability == "excite_dive")
    from itertools import combinations
    fire_energy = tuple(c for c in board.hand if state.definition(c).kind == "energy" and state.definition(c).basic_energy and state.definition(c).energy_type == "fire")
    actions += tuple(Action(actor, "golden_flame", target=target.stack[0], card=source.stack[0], payment=payment)
                     for source in field if state.definition(source.stack[-1]).ability == "golden_flame" and ability_enabled(state, source) and source.ability_used_turn != state.turn
                     for target in board.bench if state.definition(target.stack[-1]).id == "official:48543"
                     for count in (1, 2) for payment in combinations(fire_energy, count))
    if board.deck and board.active and state.definition(board.active.stack[-1]).ability == "hadou_seeker" and board.active.ability_used_turn != state.turn and ability_enabled(state, board.active):
        actions += (Action(actor, "hadou_seeker", target=board.active.stack[0]),)
    actions += tuple(Action(actor, "runaway_draw", target=p.stack[0]) for p in field
                     if state.definition(p.stack[-1]).ability == "runaway_draw" and p.ability_used_turn != state.turn and ability_enabled(state, p) and board.deck)
    if board.deck and state.turn > 1 and board.last_knockout_turn == state.turn-1 and not board.fez_used:
        actions += tuple(Action(actor, "fez_draw", target=p.stack[0]) for p in field
                         if state.definition(p.stack[-1]).ability == "fez_draw" and ability_enabled(state, p))
    other = state.players[1-actor]
    other_field = ((other.active,) if other.active else ()) + other.bench
    actions += tuple(Action(actor, "adrena_brain", target=target.stack[0], card=source.stack[0], payment=(damaged.stack[0], str(count)))
                     for source in field if state.definition(source.stack[-1]).ability == "adrena_brain"
                     and source.ability_used_turn != state.turn and ability_enabled(state, source)
                     and any(state.definition(c).energy_type == "dark" for c in source.attached)
                     for damaged in field for target in other_field for count in range(1, min(3, damaged.damage//10)+1))
    return actions


def resolve_ability(state, action, events):
    from poketcgsim.rules.engine import find_pokemon, update_pokemon
    board = state.players[action.actor]
    if action.kind == "errand_dash":
        drawn=board.deck[:2]
        events.append(Event("draw", action.actor, drawn))
        return state.board(action.actor, replace(board, deck=board.deck[2:], hand=board.hand+drawn, kangaskhan_used=True))
    if action.kind == "excite_dive":
        from poketcgsim.domain.game import Pokemon
        return state.board(action.actor, replace(board, hand=tuple(c for c in board.hand if c != action.card),
                                                 bench=board.bench+(Pokemon((action.card,), entered_turn=state.turn),)))
    if action.kind == "golden_flame":
        source = find_pokemon(board, action.card)
        board = update_pokemon(board, replace(source, ability_used_turn=state.turn))
        target = find_pokemon(board, action.target)
        board = update_pokemon(board, replace(target, attached=target.attached+action.payment))
        events.append(Event("attach", action.actor, action.payment))
        return state.board(action.actor, replace(board, hand=tuple(c for c in board.hand if c not in action.payment)))
    if action.kind == "fez_draw":
        drawn = board.deck[:3]
        events.append(Event("draw", action.actor, drawn))
        return state.board(action.actor, replace(board, deck=board.deck[3:], hand=board.hand+drawn, fez_used=True))
    if action.kind == "adrena_brain":
        from poketcgsim.effects.bomb import resolve_all_knockouts
        actor = action.actor
        damaged_id, count = action.payment
        amount = int(count)*10
        source = find_pokemon(board, action.card)
        board = update_pokemon(board, replace(source, ability_used_turn=state.turn))
        damaged = find_pokemon(board, damaged_id)
        board = update_pokemon(board, replace(damaged, damage=damaged.damage-amount))
        opponent = state.players[1-actor]
        target = find_pokemon(opponent, action.target)
        state = state.board(actor, board).board(1-actor, update_pokemon(opponent, replace(target, damage=target.damage+amount)))
        events.append(Event("move_damage_counters", actor, (damaged_id, action.target), int(count)))
        return resolve_all_knockouts(state, actor, events, end_turn=False)
    if action.kind == "runaway_draw":
        from random import Random
        pokemon = find_pokemon(board, action.target)
        drawn = board.deck[:3]
        deck = list(board.deck[3:]+field_cards(pokemon))
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        active_removed = board.active == pokemon
        board = replace(board, active=None if active_removed else board.active,
                        bench=tuple(p for p in board.bench if p != pokemon),
                        deck=tuple(deck), hand=board.hand+drawn)
        events.extend((Event("draw", action.actor, drawn), Event("shuffle", action.actor)))
        state = replace(state.board(action.actor, board), rng=rng.getstate())
        if active_removed and not board.bench:
            from poketcgsim.rules.engine import finish
            return finish(state, 1-action.actor, "no_pokemon")
        return replace(state, phase="runaway_promote" if active_removed else "main")
    if action.kind == "runaway_promote":
        target = find_pokemon(board, action.target)
        return replace(state.board(action.actor, replace(board, active=target, bench=tuple(p for p in board.bench if p != target))), phase="main")
    if action.kind in ("scouting_orders", "hadou_seeker"):
        pokemon = find_pokemon(board, action.target)
        board = update_pokemon(board, replace(pokemon, ability_used_turn=state.turn))
        return replace(state.board(action.actor, board), phase="scouting_choice" if action.kind == "scouting_orders" else "hadou_choice",
                       ability_source=action.target)
    if action.kind == "scouting_choice":
        remaining = tuple(c for c in board.deck[:2] if c != action.card)
        board = replace(board, deck=board.deck[2:]+remaining, hand=board.hand+(action.card,))
        events.append(Event("draw", action.actor, (action.card,)))
        return replace(state.board(action.actor, board), phase="main", ability_source=None)
    if action.kind in ("hadou_choice", "meowth_choice"):
        from random import Random
        deck = [c for c in board.deck if c != action.card]
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        hand = board.hand + ((action.card,) if action.card else ())
        if action.card:
            events.append(Event("reveal", action.actor, (action.card,)))
        events.append(Event("shuffle", action.actor))
        return replace(state.board(action.actor, replace(board, deck=tuple(deck), hand=hand)), rng=rng.getstate(), phase="main", ability_source=None)
    if action.kind == "meowth_decline":
        return replace(state, phase="main", ability_source=None)
    if action.kind == "meowth_accept":
        return replace(state.board(action.actor, replace(board, meowth_used=True)), phase="meowth_choice")
    if action.kind == "roar_decline":
        return replace(state, phase="main", ability_source=None)
    if action.kind == "mighty_decline":
        return replace(state, phase="main", ability_source=None)
    if action.kind == "mighty_accept":
        return replace(state, phase="mighty_choice")
    if action.kind == "mighty_choice":
        from random import Random
        deck = list(board.deck)
        if action.card:
            pokemon = find_pokemon(board, state.ability_source)
            deck.remove(action.card)
            deck.append(pokemon.stack[-1])
            board = update_pokemon(board, replace(pokemon, stack=pokemon.stack[:-1]+(action.card,)))
            events.append(Event("transform", action.actor, (pokemon.stack[-1], action.card)))
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        events.append(Event("shuffle", action.actor))
        return replace(state.board(action.actor, replace(board, deck=tuple(deck))),
                       phase="main", ability_source=None, rng=rng.getstate())
    if action.kind == "roar_accept":
        return replace(state, phase="roar_choice")
    if action.kind == "roar_choice":
        from random import Random
        rng = Random()
        rng.setstate(state.rng)
        remaining = [c for c in board.deck[:4] if c != action.card]
        rng.shuffle(remaining)
        if action.card:
            pokemon = find_pokemon(board, state.ability_source)
            board = update_pokemon(board, replace(pokemon, attached=pokemon.attached+(action.card,)))
            events.append(Event("attach", action.actor, (action.card, state.ability_source)))
        return replace(state.board(action.actor, replace(board, deck=board.deck[4:]+tuple(remaining))),
                       rng=rng.getstate(), phase="main", ability_source=None)
    raise ValueError("unsupported ability")

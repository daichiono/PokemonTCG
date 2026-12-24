"""Supported trainer effects on immutable S2 state, with explicit decision boundaries."""
from dataclasses import replace
from itertools import combinations
from random import Random

from poketcgsim.domain.game import Action, Event, Pokemon
from poketcgsim.effects.catalog import BY_ID


def _field(board):
    return ((board.active,) if board.active else ()) + board.bench


def _remove(items, card):
    return tuple(c for c in items if c != card)


def _pokemon(state, card):
    return state.definition(card).kind in ("basic", "evolution")


def _basic_energy(state, card):
    definition = state.definition(card)
    return definition.kind == "energy" and definition.basic_energy


def _search_group(state, card, mode):
    definition = state.definition(card)
    if mode == "touko_search":
        return definition.kind if definition.kind in ("evolution", "energy") else None
    if definition.kind == "basic":
        return "basic"
    if definition.kind == "evolution":
        if definition.copy_only or definition.direct_entry_only:
            return "stage2"
        predecessor = next(d for d in state.definitions if d.id in (definition.evolves_from,)+definition.alternate_predecessors)
        return "stage1" if predecessor.kind == "basic" else "stage2"
    return None


def legal_effects(state):
    actor = state.current
    board, other = state.players[actor], state.players[1-actor]
    if state.phase == "hammer_target":
        return tuple(Action(actor, "hammer_target", p.stack[0], card)
                     for p in _field(other) for card in p.attached)
    if state.phase in ("ultra_search", "pokepad_search"):
        return tuple(Action(actor, state.phase, card=card) for card in sorted(board.deck)
                     if _pokemon(state, card) and (state.phase == "ultra_search" or
                        not (state.definition(card).has_rule or state.definition(card).is_ex))) + (Action(actor, state.phase),)
    if state.phase == "cipher_search":
        return tuple(Action(actor, "cipher_search", card=c) for c in sorted(board.deck)
                     if c not in state.search_selection)
    if state.phase == "gilly_search":
        return tuple(Action(actor, "gilly_search", card=c) for c in sorted(board.deck)
                     if c not in state.search_selection
                     and state.definition(c).kind in ("supporter", "stadium")) + (Action(actor, "gilly_search"),)
    if state.phase == "prime_switch":
        return tuple(Action(actor, "prime_switch", target=p.stack[0]) for p in board.bench)
    if state.phase in ("lantern_search", "akamatsu_search"):
        selected_types = {state.definition(c).energy_type for c in state.search_selection}
        return tuple(Action(actor, state.phase, card=c) for c in sorted(board.deck)
                     if _basic_energy(state, c) and state.definition(c).energy_type is not None
                     and state.definition(c).energy_type not in selected_types
                     and (state.phase != "lantern_search" or state.definition(c).energy_type in ("fire", "electric"))) + (Action(actor, state.phase),)
    if state.phase == "akamatsu_attach":
        return tuple(Action(actor, "akamatsu_attach", target=p.stack[0], card=c)
                     for p in _field(board) for c in state.search_selection)
    if state.phase in ("hikari_search", "touko_search"):
        used = {_search_group(state, c, state.phase) for c in state.search_selection}
        return tuple(Action(actor, state.phase, card=c) for c in sorted(board.deck)
                     if _search_group(state, c, state.phase) not in used | {None}) + (Action(actor, state.phase),)
    if state.phase in ("gypso_energy", "mei_energy"):
        return tuple(Action(actor, state.phase, card=c) for c in board.discard if _basic_energy(state, c)
                     and (state.phase != "gypso_energy" or state.definition(c).energy_type == "steel")) + (Action(actor, state.phase),)
    if state.phase in ("poffin_search", "cyan_search"):
        def eligible(card):
            definition = state.definition(card)
            if state.phase == "poffin_search":
                return definition.kind == "basic" and definition.hp <= 70
            return _pokemon(state, card) and definition.is_ex
        return tuple(Action(actor, state.phase, card=c) for c in sorted(board.deck) if eligible(c)) + (Action(actor, state.phase),)
    if state.phase != "main":
        return ()
    actions = []
    for card in board.hand:
        definition = state.definition(card)
        effect = BY_ID.get(definition.id)
        if effect is None:
            continue
        if definition.kind == "goods" and board.goods_lock_turn == state.turn:
            continue
        if definition.kind == "supporter" and (board.supporter_used or state.turn == 1):
            continue
        if effect.handler == "switch":
            actions.extend(Action(actor, "switch", p.stack[0], card) for p in board.bench)
        elif effect.handler == "boss":
            actions.extend(Action(actor, "boss", p.stack[0], card) for p in other.bench)
        elif effect.handler == "prime":
            actions.extend(Action(actor, "prime", target=p.stack[0], card=card) for p in other.bench)
        elif effect.handler == "cipher" and board.deck:
            actions.append(Action(actor, "cipher", card=card))
        elif effect.handler == "pokepad" and board.deck:
            actions.append(Action(actor, "pokepad", card=card))
        elif effect.handler == "red_card" and len(other.prizes) <= 3 and other.hand:
            actions.append(Action(actor, "red_card", card=card))
        elif effect.handler in ("lantern", "akamatsu") and board.deck:
            actions.append(Action(actor, effect.handler, card=card))
        elif effect.handler in ("hikari", "touko") and board.deck:
            actions.append(Action(actor, effect.handler, card=card))
        elif effect.handler == "gilly" and board.deck:
            actions.append(Action(actor, "gilly", card=card))
        elif effect.handler == "wonder_patch":
            actions.extend(Action(actor, "wonder_patch", p.stack[0], card, (energy,))
                           for p in board.bench if state.definition(p.stack[-1]).pokemon_type == "psychic"
                           for energy in board.discard if _basic_energy(state, energy)
                           and state.definition(energy).energy_type == "psychic")
        elif effect.handler == "rare_candy" and state.turn > 2:
            for pokemon in _field(board):
                base = state.definition(pokemon.stack[-1])
                if base.kind != "basic" or pokemon.entered_turn >= state.turn:
                    continue
                for evolution_card in board.hand:
                    evolution = state.definition(evolution_card)
                    if evolution.kind != "evolution":
                        continue
                    middle = next((d for d in state.definitions if d.id == evolution.evolves_from), None)
                    if middle and middle.kind == "evolution" and base.id in (middle.evolves_from,)+middle.alternate_predecessors:
                        actions.append(Action(actor, "rare_candy", pokemon.stack[0], card, (evolution_card,)))
        elif effect.handler in ("karate", "korrina"):
            if effect.handler != "korrina" or len(other.prizes) < 6:
                actions.append(Action(actor, effect.handler, card=card))
        elif effect.handler == "unfair_stamp" and state.turn > 1 and board.last_knockout_turn == state.turn-1:
            actions.append(Action(actor, "unfair_stamp", card=card))
        elif effect.handler == "acerola" and len(other.prizes) <= 2:
            actions.extend(Action(actor, "acerola", target=p.stack[0], card=card) for p in _field(board))
        elif effect.kind == "tool":
            actions.extend(Action(actor, "attach_tool", target=p.stack[0], card=card) for p in _field(board) if p.tool is None)
        elif effect.handler in ("gypso", "mei"):
            if effect.handler == "mei" and len(board.prizes) <= len(other.prizes):
                continue
            if not any(_basic_energy(state, c) and (effect.handler != "gypso" or state.definition(c).energy_type == "steel") for c in board.discard):
                continue
            for p in _field(board):
                d = state.definition(p.stack[-1])
                stage2 = d.kind == "evolution" and (d.direct_entry_only or d.copy_only or any(parent.id == d.evolves_from and parent.kind == "evolution" for parent in state.definitions))
                if (effect.handler == "gypso" and d.pokemon_type == "steel") or (effect.handler == "mei" and stage2):
                    actions.append(Action(actor, effect.handler, p.stack[0], card))
        elif effect.handler == "hammer":
            if any(p.attached for p in _field(other)):
                actions.append(Action(actor, "hammer", card=card))
        elif effect.handler == "stretcher":
            actions.extend(Action(actor, "stretcher", target, card) for target in board.discard
                           if _pokemon(state, target) or _basic_energy(state, target))
        elif effect.handler == "ultra_ball":
            if board.deck:
                actions.extend(Action(actor, "ultra_ball", card=card, payment=cost)
                               for cost in combinations(_remove(board.hand, card), 2))
        elif effect.handler == "judge":
            if board.deck or len(board.hand) > 1 or other.deck or other.hand:
                actions.append(Action(actor, "judge", card=card))
        elif effect.handler == "lillie":
            if board.deck or len(board.hand) > 1:
                actions.append(Action(actor, "lillie", card=card))
        elif effect.handler == "cyan" and board.deck:
            actions.append(Action(actor, "cyan", card=card))
        elif effect.handler == "poffin" and board.deck and len(board.bench) < 5:
            actions.append(Action(actor, "poffin", card=card))
        elif effect.handler == "energy_switch":
            actions.extend(Action(actor, "energy_switch", target.stack[0], card, (source.stack[0], energy))
                           for source in _field(board) for energy in source.attached if _basic_energy(state, energy)
                           for target in _field(board) if source != target)
        elif effect.handler in ("academy", "surfing_beach", "jamming_tower", "gravity_mountain", "dangerous_ruins"):
            if not board.stadium_played and (state.stadium is None or
                     BY_ID[state.definition(state.stadium).id].name != effect.name):
                actions.append(Action(actor, "stadium_play", card=card))
        elif effect.handler == "lava_cave" and definition.id == "official:50411-left":
            if not board.stadium_played and (state.stadium is None or BY_ID[state.definition(state.stadium).id].handler != "lava_cave"):
                actions.extend(Action(actor, "stadium_play", card=card, payment=(right,)) for right in board.hand
                               if state.definition(right).id == "official:50411-right")
    if state.stadium and not board.stadium_used:
        stadium = BY_ID[state.definition(state.stadium).id].handler
        if stadium == "academy":
            actions.extend(Action(actor, "academy", card=card) for card in board.hand)
        elif stadium == "surfing_beach" and board.active and state.definition(board.active.stack[-1]).pokemon_type == "water":
            actions.extend(Action(actor, "surfing_beach", target=p.stack[0]) for p in board.bench
                           if state.definition(p.stack[-1]).pokemon_type == "water")
    return tuple(actions)


def _swap(board, target):
    selected = next(p for p in board.bench if p.stack[0] == target)
    return replace(board, active=selected, bench=tuple(p for p in board.bench if p != selected)
                   + (replace(board.active, conditions=(), attack_lock_turn=0, retreat_lock_turn=0, paralysis_until=0, protected_from_ex_turn=0),))


def _discard_play(board, card, supporter=False):
    return replace(board, hand=_remove(board.hand, card), discard=board.discard+(card,),
                   supporter_used=board.supporter_used or supporter)


def resolve_effect(state, action, events):
    actor, kind = action.actor, action.kind
    board = state.players[actor]
    if kind == "switch":
        return state.board(actor, _swap(_discard_play(board, action.card), action.target))
    if kind == "boss":
        state = state.board(actor, _discard_play(board, action.card, True))
        return state.board(1-actor, _swap(state.players[1-actor], action.target))
    if kind == "prime":
        state = state.board(actor, _discard_play(board, action.card))
        state = state.board(1-actor, _swap(state.players[1-actor], action.target))
        return replace(state, phase="prime_switch" if board.bench else "main")
    if kind == "prime_switch":
        return replace(state.board(actor, _swap(board, action.target)), phase="main")
    if kind == "cipher":
        return replace(state.board(actor, _discard_play(board, action.card, True)),
                       phase="cipher_search")
    if kind in ("lantern", "akamatsu"):
        return replace(state.board(actor, _discard_play(board, action.card, kind == "akamatsu")), phase=kind+"_search")
    if kind in ("hikari", "touko"):
        return replace(state.board(actor, _discard_play(board, action.card, True)), phase=kind+"_search")
    if kind == "gilly":
        return replace(state.board(actor, _discard_play(board, action.card, True)),
                       phase="gilly_search", search_selection=())
    if kind == "gilly_search":
        selection = state.search_selection + ((action.card,) if action.card else ())
        if action.card and len(selection) < 3:
            return replace(state, search_selection=selection)
        deck = [c for c in board.deck if c not in selection]
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        events.append(Event("reveal", actor, selection))
        events.append(Event("shuffle", actor))
        return replace(state.board(actor, replace(board, deck=tuple(deck), hand=board.hand+selection)),
                       phase="main", search_selection=(), rng=rng.getstate())
    if kind in ("hikari_search", "touko_search"):
        selection = state.search_selection + ((action.card,) if action.card else ())
        limit = 3 if kind == "hikari_search" else 2
        if action.card and len(selection) < limit:
            return replace(state, search_selection=selection)
        deck = [c for c in board.deck if c not in selection]
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        events.append(Event("reveal", actor, selection))
        events.append(Event("shuffle", actor))
        return replace(state.board(actor, replace(board, deck=tuple(deck), hand=board.hand+selection)),
                       phase="main", search_selection=(), rng=rng.getstate())
    if kind == "wonder_patch":
        from poketcgsim.rules.engine import update_pokemon
        energy = action.payment[0]
        target = next(p for p in board.bench if p.stack[0] == action.target)
        board = update_pokemon(board, replace(target, attached=target.attached+(energy,)))
        board = replace(board, discard=_remove(board.discard, energy))
        return state.board(actor, _discard_play(board, action.card))
    if kind == "rare_candy":
        from poketcgsim.rules.engine import update_pokemon
        pokemon = next(p for p in _field(board) if p.stack[0] == action.target)
        evolution = action.payment[0]
        board = update_pokemon(board, replace(pokemon, stack=pokemon.stack+(evolution,), evolved_turn=state.turn,
                                                conditions=(), attack_lock_turn=0, retreat_lock_turn=0, paralysis_until=0))
        board = replace(board, hand=_remove(board.hand, evolution))
        return state.board(actor, _discard_play(board, action.card))
    if kind in ("lantern_search", "akamatsu_search"):
        selection = state.search_selection + ((action.card,) if action.card else ())
        if action.card and len(selection) < 2:
            return replace(state, search_selection=selection)
        if kind == "akamatsu_search" and len(selection) == 2:
            return replace(state, phase="akamatsu_attach", search_selection=selection)
        deck = [c for c in board.deck if c not in selection]
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        events.append(Event("reveal", actor, selection))
        events.append(Event("shuffle", actor))
        return replace(state.board(actor, replace(board, deck=tuple(deck), hand=board.hand+selection)),
                       phase="main", search_selection=(), rng=rng.getstate())
    if kind == "akamatsu_attach":
        from poketcgsim.rules.engine import update_pokemon
        selection = state.search_selection
        pokemon = next(p for p in _field(board) if p.stack[0] == action.target)
        board = update_pokemon(board, replace(pokemon, attached=pokemon.attached+(action.card,)))
        deck = [c for c in board.deck if c not in selection]
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        events.append(Event("reveal", actor, selection))
        events.append(Event("shuffle", actor))
        return replace(state.board(actor, replace(board, deck=tuple(deck), hand=board.hand+tuple(c for c in selection if c != action.card))),
                       phase="main", search_selection=(), rng=rng.getstate())
    if kind == "cipher_search":
        selection = state.search_selection + (action.card,)
        if len(selection) < min(2, len(board.deck)):
            return replace(state, search_selection=selection)
        deck = [c for c in board.deck if c not in selection]
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        events.append(Event("shuffle", actor))
        return replace(state.board(actor, replace(board, deck=selection+tuple(deck))),
                       phase="main", search_selection=(), rng=rng.getstate())
    if kind == "hammer":
        rng = Random()
        rng.setstate(state.rng)
        heads = rng.randrange(2)
        events.append(Event("coin", actor, value=heads))
        return replace(state.board(actor, _discard_play(board, action.card)), rng=rng.getstate(),
                       phase="hammer_target" if heads else "main")
    if kind == "hammer_target":
        from poketcgsim.rules.engine import update_pokemon
        opponent = state.players[1-actor]
        pokemon = next(p for p in _field(opponent) if p.stack[0] == action.target)
        pokemon = replace(pokemon, attached=_remove(pokemon.attached, action.card))
        state = state.board(1-actor, replace(update_pokemon(opponent, pokemon),
                                           discard=opponent.discard+(action.card,)))
        return replace(state, phase="main")
    if kind == "stretcher":
        board = _discard_play(board, action.card)
        events.append(Event("reveal", actor, (action.target,)))
        return state.board(actor, replace(board, discard=_remove(board.discard, action.target),
                                          hand=board.hand+(action.target,)))
    if kind == "ultra_ball":
        board = _discard_play(board, action.card)
        board = replace(board, hand=tuple(c for c in board.hand if c not in action.payment),
                        discard=board.discard+action.payment)
        events.append(Event("cost", actor, action.payment))
        return replace(state.board(actor, board), phase="ultra_search")
    if kind == "pokepad":
        return replace(state.board(actor, _discard_play(board, action.card)), phase="pokepad_search")
    if kind == "red_card":
        state = state.board(actor, _discard_play(board, action.card))
        other = state.players[1-actor]
        rng = Random()
        rng.setstate(state.rng)
        hand = list(other.hand)
        rng.shuffle(hand)
        deck = other.deck+tuple(hand)
        events.append(Event("draw", 1-actor, deck[:3]))
        return replace(state.board(1-actor, replace(other, hand=deck[:3], deck=deck[3:])), rng=rng.getstate())
    if kind in ("ultra_search", "pokepad_search"):
        deck = list(_remove(board.deck, action.card))
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        hand = board.hand
        if action.card:
            hand += (action.card,)
            events.append(Event("reveal", actor, (action.card,)))
        events.append(Event("shuffle", actor))
        return replace(state.board(actor, replace(board, deck=tuple(deck), hand=hand)),
                       phase="main", rng=rng.getstate())
    if kind in ("judge", "lillie", "unfair_stamp"):
        state = state.board(actor, _discard_play(board, action.card, kind != "unfair_stamp"))
        rng = Random()
        rng.setstate(state.rng)
        for owner in ((actor, 1-actor) if kind in ("judge", "unfair_stamp") else (actor,)):
            player = state.players[owner]
            deck = list(player.deck+player.hand)
            rng.shuffle(deck)
            count = 4 if kind == "judge" else ((5 if owner == actor else 2) if kind == "unfair_stamp" else (8 if len(player.prizes) == 6 else 6))
            state = state.board(owner, replace(player, deck=tuple(deck[count:]), hand=tuple(deck[:count])))
            events.append(Event("shuffle", owner))
            events.append(Event("draw", owner, tuple(deck[:count])))
        return replace(state, rng=rng.getstate())
    if kind in ("karate", "korrina"):
        return state.board(actor, replace(_discard_play(board, action.card, True), damage_bonus=kind))
    if kind == "acerola":
        from poketcgsim.rules.engine import update_pokemon
        target = next(p for p in _field(board) if p.stack[0] == action.target)
        return state.board(actor, update_pokemon(_discard_play(board, action.card, True),
                                                replace(target, protected_from_ex_turn=state.turn+1)))
    if kind == "attach_tool":
        from poketcgsim.rules.engine import update_pokemon
        target = next(p for p in _field(board) if p.stack[0] == action.target)
        return state.board(actor, update_pokemon(replace(board, hand=_remove(board.hand, action.card)),
                                                replace(target, tool=action.card)))
    if kind in ("gypso", "mei"):
        return replace(state.board(actor, _discard_play(board, action.card, True)),
                       phase=kind+"_energy", pending=(2,), ability_source=action.target)
    if kind in ("gypso_energy", "mei_energy"):
        from poketcgsim.rules.engine import update_pokemon
        remaining = state.pending[0]
        if action.card:
            p = next(p for p in _field(board) if p.stack[0] == state.ability_source)
            board = update_pokemon(board, replace(p, attached=p.attached+(action.card,)))
            board = replace(board, discard=_remove(board.discard, action.card))
            remaining -= 1
        state = state.board(actor, board)
        if remaining and action.card:
            return replace(state, pending=(remaining,))
        return replace(state, phase="main", pending=(), ability_source=None)
    if kind in ("poffin", "cyan"):
        count = min(2, 5-len(board.bench)) if kind == "poffin" else 3
        return replace(state.board(actor, _discard_play(board, action.card, kind == "cyan")),
                       phase=kind+"_search", pending=(count,))
    if kind in ("poffin_search", "cyan_search"):
        remaining = state.pending[0]
        if action.card:
            board = replace(board, deck=_remove(board.deck, action.card))
            if kind == "poffin_search":
                board = replace(board, bench=board.bench+(Pokemon((action.card,), entered_turn=state.turn),))
            else:
                board = replace(board, hand=board.hand+(action.card,))
            events.append(Event("reveal", actor, (action.card,)))
            remaining -= 1
            if remaining:
                return replace(state.board(actor, board), pending=(remaining,))
        deck = list(board.deck)
        rng = Random()
        rng.setstate(state.rng)
        rng.shuffle(deck)
        events.append(Event("shuffle", actor))
        return replace(state.board(actor, replace(board, deck=tuple(deck))), phase="main", pending=(), rng=rng.getstate())
    if kind == "energy_switch":
        from poketcgsim.rules.engine import update_pokemon
        source_id, energy = action.payment
        source = next(p for p in _field(board) if p.stack[0] == source_id)
        target = next(p for p in _field(board) if p.stack[0] == action.target)
        board = update_pokemon(board, replace(source, attached=_remove(source.attached, energy)))
        board = update_pokemon(board, replace(target, attached=target.attached+(energy,)))
        events.append(Event("move_energy", actor, (energy, source_id, action.target)))
        return state.board(actor, _discard_play(board, action.card))
    if kind == "stadium_play":
        if state.stadium:
            owner = next(i.owner for i in state.instances if i.id == state.stadium)
            old = state.players[owner]
            old_cards = (state.stadium,) + ((state.stadium_partner,) if state.stadium_partner else ())
            state = state.board(owner, replace(old, discard=old.discard+old_cards))
        board = state.players[actor]
        cards = (action.card,)+action.payment
        return replace(state.board(actor, replace(board, hand=tuple(c for c in board.hand if c not in cards),
                                                  stadium_played=True)), stadium=action.card,
                       stadium_partner=action.payment[0] if action.payment else None)
    if kind == "academy":
        return state.board(actor, replace(board, hand=_remove(board.hand, action.card),
                                         deck=(action.card,)+board.deck, stadium_used=True))
    if kind == "surfing_beach":
        return state.board(actor, replace(_swap(board, action.target), stadium_used=True))
    raise ValueError("unsupported effect")

"""S2 deterministic basic rules for explicit test definitions."""
from dataclasses import replace
from itertools import combinations
from random import Random

from poketcgsim.domain.game import Action, Board, Definition, Event, GameState, Instance, Pokemon
from poketcgsim.effects.catalog import BY_ID, trainer_definitions
from poketcgsim.effects.trainers import legal_effects, resolve_effect
from poketcgsim.effects.bomb import legal_bomb, resolve_bomb, resolve_all_knockouts
from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS, can_pay, attack_damage
from poketcgsim.effects.abilities import legal_abilities, resolve_ability, ability_enabled
from poketcgsim.effects.continuous import field_cards, maximum_hp, tool_enabled, protects_from_ex, tool_attack_damage

RULESET = "s2-basic-test-v1"
REVISION = "5"
BENCH_LIMIT = 5


def validate_definitions(definitions):
    ids = {d.id for d in definitions}
    if len(ids) != len(definitions):
        raise ValueError("duplicate definition")
    for d in definitions:
        if d.id in BY_ID and d not in trainer_definitions():
            raise ValueError("official trainer definition mismatch")
        if d.id in OFFICIAL_DEFINITIONS and d != OFFICIAL_DEFINITIONS[d.id]:
            raise ValueError("official Pokemon or energy definition mismatch")
        if d.kind in ("goods", "supporter", "stadium", "tool"):
            if d not in trainer_definitions():
                raise ValueError("unsupported trainer definition")
            continue
        if d.kind not in ("basic", "evolution", "energy"):
            raise ValueError("unsupported definition")
        if d.kind == "energy":
            if d.attack or d.evolves_from or d.hp or d.retreat:
                raise ValueError("unsupported energy")
        elif (type(d.hp) is not int or d.hp <= 0 or d.hp % 10 or
              type(d.retreat) is not int or not 0 <= d.retreat <= 4 or d.prizes not in (1, 2, 3)):
            raise ValueError("invalid Pokemon")
        if d.kind == "evolution" and not (d.direct_entry_only or d.copy_only) and not ({d.evolves_from, *d.alternate_predecessors} & ids):
            raise ValueError("unknown evolution predecessor")
        if d.kind != "evolution" and d.evolves_from is not None:
            raise ValueError("invalid predecessor")
        for attack in ((d.attack,) if d.attack else ()) + d.extra_attacks:
            if type(attack.cost) is not int or attack.cost < 0 or type(attack.damage) is not int or attack.damage < 0 or attack.damage % 10:
                raise ValueError("invalid attack")
            if attack.typed_cost and sum(c != "void" for c in attack.typed_cost) != attack.cost:
                raise ValueError("invalid typed energy cost")


def start_game(decks, definitions, seed, first=0):
    """Only the explicit synthetic ruleset is executable. Shared cards are unverified."""
    definitions = tuple(definitions)
    validate_definitions(definitions)
    lookup = {d.id: d for d in definitions}
    if any(not card_id.startswith("test-") and card_id not in BY_ID and card_id not in OFFICIAL_DEFINITIONS for card_id in lookup):
        raise ValueError("unsupported card definition")
    if first not in (0, 1) or len(decks) != 2 or type(seed) is not int:
        raise ValueError("invalid setup")
    rng = Random(seed)
    instances, boards, counts = [], [], []
    for owner, deck in enumerate(decks):
        deck = tuple(deck)
        if len(deck) != 60 or any(d not in lookup for d in deck):
            raise ValueError("60 supported cards required")
        if not any(lookup[d].kind == "basic" for d in deck):
            raise ValueError("basic Pokemon required")
        cards = [Instance(f"{owner}:{i}", d, owner) for i, d in enumerate(deck)]
        instances.extend(cards)
        order = list(cards)
        mulligans = 0
        while True:
            rng.shuffle(order)
            if any(lookup[i.definition_id].kind == "basic" for i in order[:7]):
                break
            mulligans += 1
        ids = tuple(i.id for i in order)
        boards.append(Board(ids[7:], ids[:7]))
        counts.append(mulligans)
    return GameState(RULESET, REVISION, tuple(instances), definitions, tuple(boards),
                     first, first, 0, "setup_active", rng.getstate(), seed,
                     mulligans=tuple(counts))


def field(board):
    return ((board.active,) if board.active else ()) + board.bench


def find_pokemon(board, target):
    return next(p for p in field(board) if p.stack[0] == target)


def update_pokemon(board, pokemon):
    if board.active and board.active.stack[0] == pokemon.stack[0]:
        return replace(board, active=pokemon)
    return replace(board, bench=tuple(pokemon if p.stack[0] == pokemon.stack[0] else p for p in board.bench))


def without(items, card):
    return tuple(i for i in items if i != card)


def retreat_cost(state, owner, pokemon):
    definition = state.definition(pokemon.stack[-1])
    cost = definition.retreat
    if definition.pokemon_type == "steel" and any(state.definition(c).id == "official:50167" for c in pokemon.attached):
        cost = 0
    if pokemon.tool and tool_enabled(state) and state.definition(pokemon.tool).id == "official:50848":
        cost = max(0, cost-2)
    if definition.kind == "basic" and any(state.definition(p.stack[-1]).ability == "skyline" and ability_enabled(state, p) for p in field(state.players[owner])):
        cost = 0
    return cost


def legal_actions(state):
    if state.phase == "finished":
        return ()
    actor = state.current
    board = state.players[actor]
    actions = []
    if state.phase == "setup_active":
        return tuple(Action(actor, "setup_active", card=c) for c in board.hand
                     if state.definition(c).kind == "basic")
    if state.phase in ("setup_bench", "main"):
        if len(board.bench) < BENCH_LIMIT:
            actions.extend(Action(actor, "bench", card=c) for c in board.hand
                           if state.definition(c).kind == "basic")
    if state.phase == "setup_bench":
        return tuple(actions + [Action(actor, "setup_done")])
    if state.phase == "bonus":
        return tuple(Action(actor, "bonus", target=str(n)) for n in range(min(state.pending[0], len(board.deck))+1))
    if state.phase == "prize":
        return tuple(Action(actor, "prize", target=str(i)) for i in range(len(board.prizes)))
    if state.phase == "promote":
        return tuple(Action(actor, "promote", target=p.stack[0]) for p in board.bench)
    if state.phase in ("hammer_target", "ultra_search", "poffin_search", "cyan_search", "cipher_search", "prime_switch", "pokepad_search", "lantern_search", "akamatsu_search", "akamatsu_attach", "hikari_search", "touko_search", "gilly_search", "gypso_energy", "mei_energy"):
        return legal_effects(state)
    if state.phase in ("bomb_prize", "bomb_promote"):
        return legal_bomb(state)
    if state.phase in ("scouting_choice", "hadou_choice", "roar_offer", "roar_choice", "mighty_offer", "mighty_choice", "runaway_promote", "meowth_offer", "meowth_choice"):
        return legal_abilities(state)
    if state.phase == "attack_search":
        return tuple(Action(actor, "attack_search", card=c) for c in sorted(board.deck)
                     if state.definition(c).kind in ("basic", "evolution")) + (Action(actor, "attack_search"),)
    if state.phase == "attack_recover":
        return tuple(Action(actor, "attack_recover", card=c) for c in board.discard
                     if state.definition(c).kind in ("basic", "evolution"))
    if state.phase == "attack_switch":
        return tuple(Action(actor, "attack_switch", target=p.stack[0]) for p in board.bench)
    if state.phase == "optional_attack_switch":
        return tuple(Action(actor, "optional_attack_switch", target=p.stack[0]) for p in board.bench) + (Action(actor, "optional_attack_switch"),)
    if state.phase == "return_self_promote":
        return tuple(Action(actor, "return_self_promote", target=p.stack[0]) for p in board.bench)
    if state.phase in ("phantom_counters", "jet_bench"):
        return tuple(Action(actor, state.phase, target=p.stack[0]) for p in state.players[1-actor].bench)
    if state.phase == "cruel_target":
        return tuple(Action(actor, "cruel_target", target=p.stack[0]) for p in field(state.players[1-actor]))
    if state.phase == "volt_move":
        return tuple(Action(actor, "volt_move", target=p.stack[0], card=c) for p in board.bench for c in board.active.attached)
    if state.phase == "talon_search":
        return tuple(Action(actor, "talon_search", card=c) for c in sorted(board.deck) if c not in state.search_selection) + (Action(actor, "talon_search"),)
    if state.phase == "inspiration_choice":
        source = state.definition(state.ability_source)
        return tuple(Action(actor, "copy_attack", target=str(i))
                     for i, a in enumerate((source.attack,)+source.extra_attacks) if a is not None)
    if state.phase in ("voltage_choice", "metallic_choice"):
        return (Action(actor, state.phase, target="yes"), Action(actor, state.phase, target="no"))
    if state.phase == "opponent_switch":
        return tuple(Action(actor, "opponent_switch", target=p.stack[0]) for p in board.bench)
    if state.phase == "trifrost_targets":
        return tuple(Action(actor, "trifrost_targets", target=p.stack[0]) for p in field(state.players[1-actor]) if p.stack[0] not in state.search_selection)
    if state.phase == "telepath_search":
        return tuple(Action(actor, "telepath_search", card=c) for c in sorted(board.deck)
                     if state.definition(c).kind == "basic" and state.definition(c).pokemon_type == "psychic") + (Action(actor, "telepath_search"),)
    if state.phase == "revive_duskull":
        return tuple(Action(actor, "revive_duskull", card=c) for c in board.discard
                     if state.definition(c).id == "official:45893" and len(board.bench) < BENCH_LIMIT) + (Action(actor, "revive_duskull"),)
    if state.phase != "main":
        return ()
    for p in field(board):
        target = p.stack[0]
        if not board.attached_energy:
            actions.extend(Action(actor, "attach", target, c) for c in board.hand
                           if state.definition(c).kind == "energy")
        if state.turn > 2 and p.entered_turn < state.turn and p.evolved_turn < state.turn:
            actions.extend(Action(actor, "evolve", target, c) for c in board.hand
                           if state.definition(c).kind == "evolution"
                           and state.definition(c).ability != "mighty_soul"
                           and state.definition(p.stack[-1]).id in (state.definition(c).evolves_from,)+state.definition(c).alternate_predecessors)
    active = board.active
    if active and not set(active.conditions) & {"sleep", "paralyzed"} and active.paralysis_until != state.turn:
        definition = state.definition(active.stack[-1])
        cost = retreat_cost(state, actor, active)
        if not board.retreated and active.retreat_lock_turn != state.turn and len(active.attached) >= cost:
            for p in board.bench:
                for payment in combinations(active.attached, cost):
                    actions.append(Action(actor, "retreat", p.stack[0], payment=payment))
        if state.turn != 1 and active.attack_lock_turn != state.turn:
            attacks = ((definition.attack,) if definition.attack else ()) + definition.extra_attacks
            for index, attack in enumerate(attacks):
                if can_pay(state, active, attack):
                    actions.append(Action(actor, "attack", target=str(index) if index else None))
            if definition.ability == "spiral_memory" and ability_enabled(state, active):
                for pokemon in board.bench:
                    source = state.definition(pokemon.stack[-1])
                    for index, attack in enumerate(((source.attack,) if source.attack else ()) + source.extra_attacks):
                        if can_pay(state, active, attack):
                            actions.append(Action(actor, "attack", target=str(index), payment=(pokemon.stack[0],)))
    return tuple(actions + [Action(actor, "end_turn")]) + legal_effects(state) + legal_bomb(state) + legal_abilities(state)


def finish(state, winner, reason):
    return replace(state, phase="finished", winner=winner, reason=reason, pending=(), resume_player=None)


def begin_turn(state, actor, events):
    board = state.players[actor]
    state = replace(state, current=actor, turn=state.turn+1, phase="main",
                    pending=(), resume_player=None, end_after_knockouts=False)
    if not board.deck:
        return finish(state, 1-actor, "deck_out")
    card = board.deck[0]
    events.append(Event("draw", actor, (card,)))
    return state.board(actor, replace(board, deck=board.deck[1:], hand=board.hand+(card,),
                                      attached_energy=False, retreated=False,
                                      supporter_used=False, stadium_played=False, stadium_used=False, damage_bonus=None, meowth_used=False, fez_used=False, kangaskhan_used=False))


def setup_bonus(state, events):
    difference = state.mulligans[1-state.first] - state.mulligans[state.first]
    if difference:
        actor = state.first if difference > 0 else 1-state.first
        return replace(state, current=actor, phase="bonus", pending=(abs(difference),))
    return begin_turn(state, state.first, events)


def resolve_knockout(state, actor, events):
    opponent = 1-actor
    board = state.players[opponent]
    active = board.active
    definition = state.definition(active.stack[-1])
    if active.damage < maximum_hp(state, active):
        return begin_turn(state, opponent, events)
    cards = field_cards(active)
    events.append(Event("knockout", opponent, cards))
    state = state.board(opponent, replace(board, active=None, discard=board.discard+cards, last_knockout_turn=state.turn))
    count = min(definition.prizes, len(state.players[actor].prizes))
    return replace(state, phase="prize", pending=(count,), resume_player=opponent)


def apply_action(state, action):
    """Return a new state and immutable events. Invalid actions never mutate state."""
    if action not in legal_actions(state):
        raise ValueError("illegal or unsupported action")
    actor = action.actor
    board = state.players[actor]
    previous_active = board.active
    previous_field = {p.stack[0] for p in field(board)}
    events = [Event(action.kind, actor, tuple(c for c in (action.card, action.target) if c is not None))]
    kind = action.kind
    if kind in ("setup_active", "bench"):
        pokemon = Pokemon((action.card,), entered_turn=state.turn)
        board = replace(board, hand=without(board.hand, action.card))
        if kind == "setup_active":
            state = replace(state.board(actor, replace(board, active=pokemon)), phase="setup_bench")
        else:
            state = state.board(actor, replace(board, bench=board.bench+(pokemon,)))
            if state.phase == "main" and state.definition(action.card).ability == "sovereign_roar" and board.deck and ability_enabled(state, pokemon):
                state = replace(state, phase="roar_offer", ability_source=pokemon.stack[0])
            if state.phase == "main" and state.definition(action.card).ability == "last_resort_catch" and board.deck and not board.meowth_used and ability_enabled(state, pokemon):
                state = replace(state, phase="meowth_offer", ability_source=pokemon.stack[0])
    elif kind == "setup_done":
        state = state.board(actor, replace(board, prizes=board.deck[:6], deck=board.deck[6:]))
        if actor == state.first:
            state = replace(state, current=1-actor, phase="setup_active")
        else:
            state = setup_bonus(state, events)
    elif kind == "bonus":
        count = int(action.target)
        state = state.board(actor, replace(board, hand=board.hand+board.deck[:count], deck=board.deck[count:]))
        state = begin_turn(state, state.first, events)
    elif kind in ("attach", "evolve"):
        p = find_pokemon(board, action.target)
        if kind == "attach":
            p = replace(p, attached=p.attached+(action.card,))
            if state.definition(action.card).id == "official:50547" and state.definition(p.stack[-1]).pokemon_type == "water":
                p = replace(p, conditions=(), paralysis_until=0)
            board = replace(board, attached_energy=True)
        else:
            p = replace(p, stack=p.stack+(action.card,), evolved_turn=state.turn, conditions=(),
                        attack_lock_turn=0, retreat_lock_turn=0, paralysis_until=0)
        state = state.board(actor, update_pokemon(replace(board, hand=without(board.hand, action.card)), p))
        if kind == "attach" and state.definition(action.card).id == "official:49712" and state.definition(p.stack[-1]).pokemon_type == "psychic" and len(board.bench) < BENCH_LIMIT and board.deck:
            state = replace(state, phase="telepath_search", pending=(min(2, BENCH_LIMIT-len(board.bench)),))
    elif kind == "retreat":
        active = replace(board.active, attached=tuple(c for c in board.active.attached if c not in action.payment),
                         conditions=(), attack_lock_turn=0, retreat_lock_turn=0, paralysis_until=0, protected_from_ex_turn=0)
        target = find_pokemon(board, action.target)
        state = state.board(actor, replace(board, active=target,
                            bench=tuple(p for p in board.bench if p != target)+(active,),
                            discard=board.discard+action.payment, retreated=True))
    elif kind in ("attack", "copy_attack"):
        definition = state.definition(board.active.stack[-1])
        source = state.definition(state.ability_source) if kind == "copy_attack" else (state.definition(find_pokemon(board, action.payment[0]).stack[-1]) if action.payment else definition)
        attacks = (source.attack,) + source.extra_attacks
        attack = attacks[int(action.target or 0)]
        if kind == "copy_attack":
            state = replace(state, phase="main", ability_source=None)
        if kind == "attack" and "confused" in board.active.conditions:
            rng = Random()
            rng.setstate(state.rng)
            heads = rng.randrange(2)
            state = replace(state, rng=rng.getstate())
            events.append(Event("coin", actor, value=heads))
            if not heads:
                state = state.board(actor, replace(board, active=replace(board.active, damage=board.active.damage+30)))
                state = resolve_all_knockouts(state, actor, events)
                return replace(state, step=state.step+1), tuple(events)
        damage = attack.damage
        if attack.coin:
            rng = Random()
            rng.setstate(state.rng)
            heads = rng.randrange(2)
            state = replace(state, rng=rng.getstate())
            events.append(Event("coin", actor, value=heads))
            damage *= heads
        opponent = state.players[1-actor]
        if attack.effect == "extra_vs_ex" and state.definition(opponent.active.stack[-1]).is_ex:
            damage += 120
        if attack.effect == "moltres_ex_bonus" and state.definition(opponent.active.stack[-1]).is_ex:
            damage += 90
        if attack.effect == "storm_emerald":
            damage = 50*sum(state.definition(c).energy_type in ("fire", "electric") for p in field(board) for c in p.attached)
        if attack.effect == "coin_combo":
            rng = Random()
            rng.setstate(state.rng)
            while True:
                heads = rng.randrange(2)
                events.append(Event("coin", actor, value=heads))
                if not heads:
                    break
                damage += 50
            state = replace(state, rng=rng.getstate())
        if damage and board.damage_bonus == "karate" and state.definition(opponent.active.stack[-1]).is_ex:
            damage += 40
        if damage and board.damage_bonus == "korrina" and definition.is_ex and definition.prizes == 3:
            damage += 20*(6-len(opponent.prizes))
        damage = tool_attack_damage(state, actor, opponent.active, damage)
        if attack.effect != "ignore_defender":
            damage = attack_damage(definition, state.definition(opponent.active.stack[-1]), damage)
        protected = protects_from_ex(state, opponent.active, definition) and attack.effect != "ignore_defender"
        if protected:
            damage = 0
        target = replace(opponent.active, damage=opponent.active.damage+damage)
        state = state.board(1-actor, replace(opponent, active=target))
        events.append(Event("damage", actor, (target.stack[0],), damage))
        if attack.effect == "recoil_20":
            board = state.players[actor]
            state = state.board(actor, replace(board, active=replace(board.active, damage=board.active.damage+20)))
            events.append(Event("recoil", actor, (board.active.stack[0],), 20))
            state = resolve_all_knockouts(state, actor, events)
        elif attack.effect == "self_attack_lock":
            board = state.players[actor]
            state = state.board(actor, replace(board, active=replace(board.active, attack_lock_turn=state.turn+2)))
            state = resolve_knockout(state, actor, events)
        elif attack.effect == "opponent_retreat_lock" and not protected:
            board = state.players[1-actor]
            state = state.board(1-actor, replace(board, active=replace(board.active, retreat_lock_turn=state.turn+1)))
            state = resolve_knockout(state, actor, events)
        elif attack.effect == "revive_duskull":
            state = replace(state, phase="revive_duskull", pending=(3,))
        elif attack.effect == "heal_30":
            own = state.players[actor]
            state = state.board(actor, replace(own, active=replace(own.active, damage=max(0, own.active.damage-30), conditions=())))
            state = begin_turn(state, 1-actor, events)
        elif attack.effect == "attack_search" and board.deck:
            state = replace(state, phase="attack_search")
        elif attack.effect == "attack_recover" and any(state.definition(c).kind in ("basic", "evolution") for c in board.discard):
            state = replace(state, phase="attack_recover")
        elif attack.effect == "attack_switch" and board.bench:
            state = replace(state, phase="attack_switch")
        elif attack.effect == "optional_attack_switch" and board.bench:
            state = replace(state, phase="optional_attack_switch")
        elif attack.effect == "phantom_dive" and opponent.bench:
            state = replace(state, phase="phantom_counters", pending=(6,))
        elif attack.effect == "jet_blow" and opponent.bench:
            state = replace(state, phase="jet_bench")
        elif attack.effect == "return_self":
            own = state.players[actor]
            state = state.board(actor, replace(own, active=None, hand=own.hand+field_cards(own.active)))
            if not own.bench:
                state = resolve_all_knockouts(state, actor, events)
            else:
                state = replace(state, phase="return_self_promote")
        elif attack.effect == "goods_lock" and not protected:
            opposing = state.players[1-actor]
            state = state.board(1-actor, replace(opposing, goods_lock_turn=state.turn+1))
            state = resolve_knockout(state, actor, events)
        elif attack.effect == "confuse" and not protected:
            opposing = state.players[1-actor]
            target = opposing.active
            bubble = state.definition(target.stack[-1]).pokemon_type == "water" and any(state.definition(c).id == "official:50547" for c in target.attached)
            if not bubble:
                state = state.board(1-actor, replace(opposing, active=replace(target, conditions=("confused",))))
            state = resolve_knockout(state, actor, events)
        elif attack.effect == "cruel_arrow":
            state = replace(state, phase="cruel_target")
        elif attack.effect == "heal_field_50":
            own = state.players[actor]
            for pokemon in field(own):
                own = update_pokemon(own, replace(pokemon, damage=max(0, pokemon.damage-50)))
            state = resolve_knockout(state.board(actor, own), actor, events)
        elif attack.effect == "volt_move" and board.bench and board.active.attached:
            state = replace(state, phase="volt_move")
        elif attack.effect == "talon_search" and board.deck:
            state = replace(state, phase="talon_search", search_selection=())
        elif attack.effect == "inspiration" and board.deck:
            card = board.deck[0]
            source = state.definition(card)
            state = state.board(actor, replace(board, deck=board.deck[1:], discard=board.discard+(card,)))
            events.append(Event("discard", actor, (card,)))
            if source.kind in ("basic", "evolution") and not source.has_rule and not source.is_ex and source.attack:
                state = replace(state, phase="inspiration_choice", ability_source=card)
            else:
                state = begin_turn(state, 1-actor, events)
        elif attack.effect == "mutual_ko":
            own = state.players[actor]
            other = state.players[1-actor]
            state = state.board(actor, replace(own, active=replace(own.active, damage=maximum_hp(state, own.active))))
            if not protected:
                state = state.board(1-actor, replace(other, active=replace(other.active, damage=maximum_hp(state, other.active))))
            state = resolve_all_knockouts(state, actor, events)
        elif attack.effect == "self_confuse":
            own = state.players[actor]
            state = state.board(actor, replace(own, active=replace(own.active, conditions=("confused",))))
            state = resolve_all_knockouts(state, actor, events)
        elif attack.effect == "voltage_fist":
            state = replace(state, phase="voltage_choice")
        elif attack.effect == "metallic_hammer":
            state = replace(state, phase="metallic_choice")
        elif attack.effect == "opponent_switch" and not protected and target.damage < maximum_hp(state, target) and opponent.bench:
            state = replace(state, current=1-actor, phase="opponent_switch", resume_player=actor)
        elif attack.effect == "trifrost":
            own = state.players[actor]
            attached = own.active.attached
            returned = tuple(c for c in attached if state.definition(c).id == "official:49454")
            state = state.board(actor, replace(own, active=replace(own.active, attached=returned), discard=own.discard+tuple(c for c in attached if c not in returned)))
            state = replace(state, phase="trifrost_targets", search_selection=(), pending=(min(3, len(field(opponent))),))
        else:
            state = resolve_knockout(state, actor, events)
    elif kind == "telepath_search":
        count = state.pending[0]
        if action.card:
            damage = 20 if state.stadium and state.definition(state.stadium).id == "official:47796" else 0
            board = replace(board, deck=without(board.deck, action.card), bench=board.bench+(Pokemon((action.card,), entered_turn=state.turn, damage=damage),))
            count -= 1
            state = state.board(actor, board)
        if action.card and count:
            state = replace(state, pending=(count,))
        else:
            rng = Random()
            rng.setstate(state.rng)
            deck = list(board.deck)
            rng.shuffle(deck)
            state = replace(state.board(actor, replace(board, deck=tuple(deck))), phase="main", pending=(), rng=rng.getstate())
    elif kind == "voltage_choice":
        if action.target == "yes":
            board = replace(board, active=replace(board.active, damage=board.active.damage+60))
            state = state.board(actor, board)
            other = state.players[1-actor]
            target = other.active
            bubble = state.definition(target.stack[-1]).pokemon_type == "water" and any(state.definition(c).id == "official:50547" for c in target.attached)
            if not bubble and not protects_from_ex(state, target, state.definition(board.active.stack[-1])):
                state = state.board(1-actor, replace(other, active=replace(target, paralysis_until=state.turn+1)))
        state = resolve_all_knockouts(state, actor, events)
    elif kind == "metallic_choice":
        if action.target == "yes":
            payment = tuple(c for c in board.active.attached if state.definition(c).energy_type == "steel")[:3]
            state = state.board(actor, replace(board, active=replace(board.active, attached=tuple(c for c in board.active.attached if c not in payment)), discard=board.discard+payment))
            other = state.players[1-actor]
            attacker = state.definition(board.active.stack[-1])
            if not protects_from_ex(state, other.active, attacker):
                bonus = 300 if attacker.pokemon_type == state.definition(other.active.stack[-1]).weakness else 150
                state = state.board(1-actor, replace(other, active=replace(other.active, damage=other.active.damage+bonus)))
        state = resolve_all_knockouts(state, actor, events)
    elif kind == "opponent_switch":
        target = find_pokemon(board, action.target)
        old = replace(board.active, conditions=(), attack_lock_turn=0, retreat_lock_turn=0, protected_from_ex_turn=0, paralysis_until=0)
        state = begin_turn(state.board(actor, replace(board, active=target, bench=tuple(p for p in board.bench if p != target)+(old,))), actor, events)
    elif kind == "trifrost_targets":
        other = state.players[1-actor]
        target = find_pokemon(other, action.target)
        attacker = state.definition(board.active.stack[-1])
        amount = attack_damage(attacker, state.definition(target.stack[-1]), tool_attack_damage(state, actor, target, 110)) if target == other.active else 110
        if protects_from_ex(state, target, attacker) or (target != other.active and state.definition(target.stack[-1]).ability == "tera_bench_guard"):
            amount = 0
        state = state.board(1-actor, update_pokemon(other, replace(target, damage=target.damage+amount)))
        remaining = state.pending[0]-1
        if remaining:
            state = replace(state, pending=(remaining,), search_selection=state.search_selection+(action.target,))
        else:
            state = resolve_all_knockouts(replace(state, search_selection=()), actor, events)
    elif kind == "attack_search":
        rng = Random()
        rng.setstate(state.rng)
        deck = list(without(board.deck, action.card))
        rng.shuffle(deck)
        hand = board.hand+((action.card,) if action.card else ())
        if action.card:
            events.append(Event("reveal", actor, (action.card,)))
        events.append(Event("shuffle", actor))
        state = begin_turn(replace(state.board(actor, replace(board, deck=tuple(deck), hand=hand)), rng=rng.getstate()), 1-actor, events)
    elif kind == "attack_recover":
        events.append(Event("reveal", actor, (action.card,)))
        state = begin_turn(state.board(actor, replace(board, discard=without(board.discard, action.card), hand=board.hand+(action.card,))), 1-actor, events)
    elif kind == "attack_switch":
        target = find_pokemon(board, action.target)
        old = replace(board.active, conditions=(), attack_lock_turn=0, retreat_lock_turn=0)
        state = begin_turn(state.board(actor, replace(board, active=target, bench=tuple(p for p in board.bench if p != target)+(old,))), 1-actor, events)
    elif kind == "optional_attack_switch":
        if action.target:
            target = find_pokemon(board, action.target)
            old = replace(board.active, conditions=(), attack_lock_turn=0, retreat_lock_turn=0, protected_from_ex_turn=0, paralysis_until=0)
            state = state.board(actor, replace(board, active=target, bench=tuple(p for p in board.bench if p != target)+(old,)))
        state = resolve_all_knockouts(state, actor, events)
    elif kind == "return_self_promote":
        target = find_pokemon(board, action.target)
        state = resolve_all_knockouts(state.board(actor, replace(board, active=target, bench=tuple(p for p in board.bench if p != target))), actor, events)
    elif kind in ("phantom_counters", "jet_bench"):
        opponent = state.players[1-actor]
        target = find_pokemon(opponent, action.target)
        damage = 10 if kind == "phantom_counters" else 50
        if protects_from_ex(state, target, state.definition(board.active.stack[-1])):
            damage = 0
        if kind == "jet_bench" and state.definition(target.stack[-1]).ability == "tera_bench_guard":
            damage = 0
        state = state.board(1-actor, update_pokemon(opponent, replace(target, damage=target.damage+damage)))
        events.append(Event("damage_counters" if kind == "phantom_counters" else "damage", actor,
                            (target.stack[0],), damage//10 if kind == "phantom_counters" else damage))
        if kind == "phantom_counters" and state.pending[0] > 1:
            state = replace(state, pending=(state.pending[0]-1,))
        else:
            state = resolve_all_knockouts(state, actor, events)
    elif kind == "cruel_target":
        opponent = state.players[1-actor]
        target = find_pokemon(opponent, action.target)
        attacker = state.definition(board.active.stack[-1])
        damage = attack_damage(attacker, state.definition(target.stack[-1]), tool_attack_damage(state, actor, target, 100)) if target == opponent.active else 100
        if protects_from_ex(state, target, attacker) or (target != opponent.active and state.definition(target.stack[-1]).ability == "tera_bench_guard"):
            damage = 0
        state = state.board(1-actor, update_pokemon(opponent, replace(target, damage=target.damage+damage)))
        events.append(Event("damage", actor, (target.stack[0],), damage))
        state = resolve_all_knockouts(state, actor, events)
    elif kind == "volt_move":
        target = find_pokemon(board, action.target)
        board = update_pokemon(board, replace(target, attached=target.attached+(action.card,)))
        board = replace(board, active=replace(board.active, attached=without(board.active.attached, action.card)))
        state = resolve_all_knockouts(state.board(actor, board), actor, events)
    elif kind == "talon_search":
        selection = state.search_selection+((action.card,) if action.card else ())
        if action.card and len(selection) < 2:
            state = replace(state, search_selection=selection)
        else:
            rng = Random()
            rng.setstate(state.rng)
            deck = [c for c in board.deck if c not in selection]
            rng.shuffle(deck)
            state = replace(state.board(actor, replace(board, deck=tuple(deck), hand=board.hand+selection)), search_selection=(), rng=rng.getstate())
            state = resolve_all_knockouts(state, actor, events)
    elif kind == "revive_duskull":
        remaining = state.pending[0]
        if action.card:
            damage = 20 if state.stadium and state.definition(state.stadium).id == "official:47796" else 0
            board = replace(board, discard=without(board.discard, action.card),
                            bench=board.bench+(Pokemon((action.card,), entered_turn=state.turn, damage=damage),))
            state = state.board(actor, board)
            remaining -= 1
        if remaining and action.card and len(board.bench) < BENCH_LIMIT:
            state = replace(state, pending=(remaining,))
        else:
            state = begin_turn(state, 1-actor, events)
    elif kind == "prize":
        index = int(action.target)
        card = board.prizes[index]
        board = replace(board, prizes=board.prizes[:index]+board.prizes[index+1:], hand=board.hand+(card,))
        state = state.board(actor, board)
        remaining = state.pending[0]-1
        if remaining:
            state = replace(state, pending=(remaining,))
        elif not board.prizes:
            state = finish(state, actor, "prizes")
        elif not state.players[1-actor].bench:
            state = finish(state, actor, "no_pokemon")
        else:
            state = replace(state, current=1-actor, phase="promote", pending=())
    elif kind == "promote":
        target = find_pokemon(board, action.target)
        state = state.board(actor, replace(board, active=target, bench=tuple(p for p in board.bench if p != target)))
        state = begin_turn(state, actor, events)
    elif kind == "end_turn":
        state = begin_turn(state, 1-actor, events)
    elif kind in ("bomb", "bomb_prize", "bomb_promote"):
        state = resolve_bomb(state, action, events)
    elif kind in ("scouting_orders", "scouting_choice", "hadou_seeker", "hadou_choice", "roar_accept", "roar_decline", "roar_choice", "mighty_accept", "mighty_decline", "mighty_choice", "runaway_draw", "runaway_promote", "meowth_accept", "meowth_decline", "meowth_choice", "fez_draw", "adrena_brain", "errand_dash", "excite_dive", "golden_flame"):
        state = resolve_ability(state, action, events)
    else:
        state = resolve_effect(state, action, events)
    if kind == "stadium_play" and any(p.damage >= maximum_hp(state, p) for b in state.players for p in field(b)):
        state = resolve_all_knockouts(state, actor, events, end_turn=False)
    if kind in ("bench", "poffin_search") and state.stadium and state.definition(state.stadium).id == "official:47796" and state.current == actor and state.turn > 0:
        actor_board = state.players[actor]
        for p in actor_board.bench:
            if p.stack[0] not in previous_field and state.definition(p.stack[-1]).kind == "basic" and state.definition(p.stack[-1]).pokemon_type != "dark":
                actor_board = update_pokemon(actor_board, replace(p, damage=p.damage+20))
                events.append(Event("damage_counters", actor, (p.stack[0],), 2))
        state = state.board(actor, actor_board)
    if kind in ("retreat", "switch", "prime_switch", "surfing_beach") and previous_active and state.phase == "main":
        moved = next((p for p in state.players[actor].bench if p.stack[0] == previous_active.stack[0]), None)
        if moved and state.definition(moved.stack[-1]).ability == "mighty_change" and state.players[actor].deck and ability_enabled(state, moved):
            state = replace(state, phase="mighty_offer", ability_source=moved.stack[0])
    state = replace(state, step=state.step+1)
    if state.phase == "finished":
        events.append(Event("game_over", state.winner if state.winner is not None else actor))
    return state, tuple(events)


def observe(state, player):
    """Only public zones, own hand, counts and own permitted actions."""
    if player not in (0, 1):
        raise ValueError("invalid player")
    setup = state.phase.startswith("setup")
    boards = []
    visible = set()
    if state.stadium:
        visible.add(state.stadium)
    if state.stadium_partner:
        visible.add(state.stadium_partner)
    for owner, board in enumerate(state.players):
        public_field = () if setup and owner != player else field(board)
        visible.update(board.discard + board.lost)
        if owner == player:
            visible.update(board.hand)
            if player == state.current and state.phase == "scouting_choice":
                visible.update(board.deck[:2])
            if player == state.current and state.phase == "roar_choice":
                visible.update(board.deck[:4])
            if player == state.current and state.phase in ("mighty_choice", "meowth_choice"):
                visible.update(board.deck)
            if player == state.current and state.phase == "attack_search":
                visible.update(board.deck)
            if player == state.current and state.phase == "talon_search":
                visible.update(board.deck)
            if player == state.current and state.phase in ("ultra_search", "poffin_search", "cyan_search", "cipher_search", "pokepad_search", "lantern_search", "akamatsu_search", "akamatsu_attach", "hadou_choice", "hikari_search", "touko_search", "gilly_search", "telepath_search"):
                visible.update(board.deck)
        for pokemon in public_field:
            visible.update(field_cards(pokemon))
        boards.append({"hand": board.hand if owner == player else None,
                       "hand_count": len(board.hand), "deck_count": len(board.deck),
                       "prize_count": len(board.prizes), "discard": board.discard,
                       "lost": board.lost, "active": None if setup and owner != player else board.active,
                       "bench": () if setup and owner != player else board.bench})
    return {"players": tuple(boards), "current": state.current, "turn": state.turn,
            "phase": state.phase, "winner": state.winner, "stadium": state.stadium, "stadium_partner": state.stadium_partner,
            "visible_definitions": {card: state.definition(card) for card in sorted(visible)},
            "actions": legal_actions(state) if player == state.current else ()}

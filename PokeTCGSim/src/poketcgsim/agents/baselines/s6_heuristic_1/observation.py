"""Trusted adapter: only permitted information crosses the policy boundary."""
from poketcgsim.effects.abilities import ability_enabled
from poketcgsim.effects.continuous import maximum_hp, protects_from_ex
from poketcgsim.rules.engine import observe, retreat_cost, field


def known_top(entries, player):
    """Reconstruct only cards this player explicitly placed on its deck."""
    known = ()
    pending = ()
    for entry in entries:
        action = entry.action
        if action is None:
            continue
        for event in entry.events[1:]:
            if event.actor == player:
                if event.kind == 'shuffle':
                    known = ()
                elif event.kind == 'draw':
                    known = known[len(event.cards):]
                elif event.kind == 'discard':
                    # Conservative: some effects discard from the deck.
                    known = ()
        if action.actor != player:
            continue
        if action.kind == 'cipher':
            pending = ()
        elif action.kind == 'cipher_search':
            if action.card:
                pending += (entry.state.definition(action.card).id,)
            if entry.state.phase != 'cipher_search':
                known, pending = pending, ()
        elif action.kind == 'academy':
            known = (entry.state.definition(action.card).id,)+known
        elif action.kind in ('ultra_search', 'pokepad_search', 'poffin_search', 'cyan_search', 'lantern_search',
                             'akamatsu_search', 'akamatsu_attach', 'hikari_search', 'touko_search', 'telepath_search',
                             'attack_search', 'talon_search', 'hadou_choice', 'mighty_choice', 'meowth_choice',
                             'roar_choice', 'scouting_choice'):
            known = ()
        elif action.kind == 'attack' and any(e.kind == 'discard' and e.actor == player for e in entry.events[1:]):
            known = ()
    return known


def agent_observation(state, player, entries=()):
    """No GameState, raw deck, opponent hand, prizes, RNG or future history."""
    result = observe(state, player)
    if player != state.current:
        raise ValueError('AIには現在の手番の観測だけを渡してください')
    own, other = state.players[player], state.players[1-player]
    setup = state.phase.startswith('setup')
    public_fields = [(owner, pokemon) for owner, board in enumerate(result['players'])
                     for pokemon in ((board['active'],) if board['active'] else ()) + board['bench']]
    result.update(player=player, step=state.step, known_top=known_top(entries, player),
                  max_hp={p.stack[0]: state.definition(p.stack[-1]).hp if setup else maximum_hp(state, p) for _, p in public_fields},
                  retreat_cost={} if setup else {p.stack[0]: retreat_cost(state, owner, p) for owner, p in public_fields},
                  ability_enabled={} if setup else {p.stack[0]: ability_enabled(state, p) for _, p in public_fields},
                  damage_bonus=own.damage_bonus, attached_energy=own.attached_energy,
                  supporter_used=own.supporter_used, search_selection=tuple(c for c in state.search_selection
                                                                             if c in result['visible_definitions']))
    result['ability_source'] = state.ability_source if state.ability_source in result['visible_definitions'] else None
    result['protected_targets'] = () if setup else tuple((p.stack[0], q.stack[0]) for p in field(own) for q in field(other)
                                        if p.stack[0] in result['visible_definitions'] and q.stack[0] in result['visible_definitions']
                                        and protects_from_ex(state, q, state.definition(p.stack[-1])))
    return result

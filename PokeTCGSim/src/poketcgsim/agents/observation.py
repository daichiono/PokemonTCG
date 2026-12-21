"""Trusted adapter: only permitted information crosses the policy boundary."""
from poketcgsim.effects.abilities import ability_enabled
from poketcgsim.effects.continuous import maximum_hp, protects_from_ex
from poketcgsim.rules.engine import observe, retreat_cost, field


class KnownTopTracker:
    """Same permitted history reconstruction, maintained once per boundary."""
    def __init__(self, player, initial=()):
        self.player = player
        self.known = tuple(initial)
        self.pending = ()

    def advance(self, state, action, events):
        if action is None:
            return
        for event in events[1:]:
            if event.actor == self.player:
                if event.kind in ('shuffle', 'discard'):
                    self.known = ()
                elif event.kind == 'draw':
                    self.known = self.known[len(event.cards):]
        if action.actor != self.player:
            return
        if action.kind == 'cipher':
            self.pending = ()
        elif action.kind == 'cipher_search':
            if action.card:
                self.pending += (state.definition(action.card).id,)
            if state.phase != 'cipher_search':
                self.known, self.pending = self.pending, ()
        elif action.kind == 'academy':
            self.known = (state.definition(action.card).id,)+self.known
        elif action.kind in ('ultra_search', 'pokepad_search', 'poffin_search', 'cyan_search', 'lantern_search',
                             'akamatsu_search', 'akamatsu_attach', 'hikari_search', 'touko_search', 'telepath_search',
                             'attack_search', 'talon_search', 'hadou_choice', 'mighty_choice', 'meowth_choice',
                             'roar_choice', 'scouting_choice'):
            self.known = ()
        elif action.kind == 'attack' and any(e.kind == 'discard' and e.actor == self.player for e in events[1:]):
            self.known = ()


def known_top(entries, player, initial=()):
    """Reconstruct only cards this player explicitly placed on its deck."""
    tracker = KnownTopTracker(player, initial)
    for entry in entries:
        tracker.advance(entry.state, entry.action, entry.events)
    return tracker.known


def agent_observation(state, player, entries=()):
    """No GameState, raw deck, opponent hand, prizes, RNG or future history."""
    result = observe(state, player)
    if player != state.current:
        raise ValueError('AIには現在の手番の観測だけを渡してください')
    own, other = state.players[player], state.players[1-player]
    setup = state.phase.startswith('setup')
    public_fields = [(owner, pokemon) for owner, board in enumerate(result['players'])
                     for pokemon in ((board['active'],) if board['active'] else ()) + board['bench']]
    result.update(player=player, step=state.step, first=state.first, known_top=known_top(entries, player),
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

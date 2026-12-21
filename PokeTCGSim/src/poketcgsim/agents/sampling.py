"""Information-set sampling from public recipe counts and legal observations."""
from dataclasses import replace
from random import Random

from poketcgsim.domain.game import Pokemon
from poketcgsim.effects.continuous import field_cards
from poketcgsim.replay.snapshot import validate_state


FULL_DECK_PHASES = frozenset(('mighty_choice', 'meowth_choice', 'attack_search', 'talon_search', 'ultra_search',
                              'poffin_search', 'cyan_search', 'cipher_search', 'pokepad_search', 'lantern_search',
                              'akamatsu_search', 'akamatsu_attach', 'hadou_choice', 'hikari_search', 'touko_search', 'telepath_search'))
TOP_PHASES = {'scouting_choice': 2, 'roar_choice': 4}


def supported_phase(phase):
    # Blind prize positions contain no information for a meaningful card choice.
    return phase not in ('prize', 'bomb_prize', 'finished')


def sample_own_deck(state, observation, unknown, deck_count):
    phase = observation['phase']
    visible_deck = [card for card in unknown if card in observation['visible_definitions']]
    if phase in FULL_DECK_PHASES:
        if len(visible_deck) != deck_count:
            raise ValueError('検索中の既知の山札構成が一致しません')
        pool = visible_deck
        prizes = [card for card in unknown if card not in visible_deck]
    else:
        pool = list(unknown)
        prizes = None
    top = []
    visible_top_count = min(TOP_PHASES.get(phase, 0), deck_count)
    if visible_top_count and len(visible_deck) != visible_top_count:
        raise ValueError('確認済みの山札上枚数が一致しません')
    known_top = observation.get('known_top', ())
    prefix_length = max(visible_top_count, len(known_top))
    if prefix_length > deck_count:
        raise ValueError('既知の山札上と山札枚数が一致しません')
    for i in range(prefix_length):
        eligible = [card for card in pool if not visible_top_count or (card in visible_deck) == (i < visible_top_count)]
        if i < len(known_top):
            eligible = [card for card in eligible if state.definition(card).id == known_top[i]]
        if not eligible:
            raise ValueError('既知の山札上を再構成できません')
        card = eligible[0]
        pool.remove(card)
        top.append(card)
    remaining = deck_count-len(top)
    deck = tuple(top)+tuple(pool[:remaining])
    return deck, tuple(pool[remaining:] if prizes is None else prizes)


def public_known_hand(entries, owner):
    """Track explicitly revealed cards still known to be in the opponent hand.

    A hidden hand-to-deck action conservatively invalidates the tracked set.
    Inspect only public zones and reveal events, never the actual hand.
    """
    known = set()
    for entry in entries:
        action = entry.action
        if action is None or entry.state.phase.startswith('setup'):
            continue
        if action.kind in ('judge', 'unfair_stamp') or (action.actor == owner and action.kind in ('lillie', 'academy')) or (action.actor != owner and action.kind == 'red_card'):
            known.clear()
        for event in entry.events[1:]:
            if event.kind == 'reveal' and event.actor == owner:
                known.update(event.cards)
        board = entry.state.players[owner]
        public = set(board.discard+board.lost)
        for p in ((board.active,) if board.active else ()) + board.bench:
            public.update(field_cards(p))
        public.update(c for c in (entry.state.stadium, entry.state.stadium_partner) if c)
        known.difference_update(public)
    return tuple(sorted(known))


def sample_decision_state(state, observation, seed):
    """Reconstruct unknown zones, never taking their actual membership or ordering.

    Both registered recipes are treated as public. Search choices preserve
    legitimately visible membership. Hidden setup placements are sampled as
    legal basic Pokemon from counts, without inspecting the actual field.
    The source is a trusted rules adapter;
    AI policies receive an observation of the sampled state, never this state.
    """
    if not supported_phase(state.phase) or observation['player'] != state.current or observation['phase'] != state.phase:
        raise ValueError('比較は公開盤面の合法な判断境界で実行してください')
    rng = Random(seed)
    actor = observation['player']
    setup = state.phase.startswith('setup')
    boards = []
    for owner, public in enumerate(observation['players']):
        pool = sorted(i.id for i in state.instances if i.owner == owner)
        known = set(public['discard'] + public['lost'])
        for p in ((public['active'],) if public['active'] else ()) + public['bench']:
            known.update(field_cards(p))
        known.update(c for c in (observation['stadium'], observation['stadium_partner']) if c in pool)
        hand = tuple(public['hand']) if owner == actor else tuple(observation.get('known_opponent_hand', ()))
        known.update(hand)
        unknown = [c for c in pool if c not in known]
        rng.shuffle(unknown)
        active, bench = public['active'], public['bench']
        if setup and owner != actor:
            hidden_count = len(unknown)-public['hand_count']+len(hand)-public['deck_count']-public['prize_count']
            if not 0 <= hidden_count <= 6:
                raise ValueError('初期配置枚数が観測と一致しません')
            basics = [c for c in unknown if state.definition(c).kind == 'basic']
            if len(basics) < hidden_count:
                raise ValueError('初期配置のたねポケモンが不足しています')
            placed = basics[:hidden_count]
            unknown = [c for c in unknown if c not in placed]
            if placed:
                active = Pokemon((placed[0],))
                bench = tuple(Pokemon((c,)) for c in placed[1:])
            elif not any(state.definition(c).kind == 'basic' for c in unknown[:public['hand_count']]):
                # Condition the unseen initial hand on a legal basic being
                # present. Rejection uses only the public recipe and count.
                for _ in range(1000):
                    rng.shuffle(unknown)
                    if any(state.definition(c).kind == 'basic' for c in unknown[:public['hand_count']]):
                        break
                else:
                    raise ValueError('初期手札の条件を再構成できません')
        if owner == actor:
            deck, prizes = sample_own_deck(state, observation, unknown, public['deck_count'])
        else:
            missing_hand = public['hand_count']-len(hand)
            if missing_hand < 0:
                raise ValueError('公開された手札と手札枚数が一致しません')
            shuffled_hand = list(hand)+unknown[:missing_hand]
            unknown = unknown[missing_hand:]
            rng.shuffle(shuffled_hand)
            hand = tuple(shuffled_hand)
            deck = tuple(unknown[:public['deck_count']])
            prizes = tuple(unknown[public['deck_count']:])
        if len(prizes) != public['prize_count'] or len(hand) != public['hand_count']:
            raise ValueError('観測とカード枚数が一致しません')
        # Public flags, field, discard and lost are unchanged. Hidden zones
        # and engine RNG are rebuilt from public counts and the sampling seed.
        boards.append(replace(state.players[owner], hand=hand, deck=deck, prizes=prizes, active=active, bench=bench))
    sampled = replace(state, players=tuple(boards), rng=Random(rng.getrandbits(128)).getstate())
    validate_state(sampled)
    return sampled

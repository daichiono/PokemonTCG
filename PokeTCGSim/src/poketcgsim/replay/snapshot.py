"""Versioned, local private snapshots for deterministic S2 rewind."""
from dataclasses import asdict
import hashlib
import json
from random import Random

from poketcgsim.domain.game import Attack, Board, Definition, GameState, Instance, Pokemon
from poketcgsim.rules.engine import REVISION, RULESET, validate_definitions
from poketcgsim.effects.catalog import BY_ID
from poketcgsim.effects.official_pokemon import OFFICIAL_DEFINITIONS
from poketcgsim.effects.continuous import field_cards

SCHEMA = "s3-state-11"


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def state_hash(state):
    return hashlib.sha256(_canonical(asdict(state)).encode("utf-8")).hexdigest()


def save_state(state):
    return _canonical({"schema": SCHEMA, "hash": state_hash(state), "state": asdict(state)})


def _pokemon(data):
    if data is None:
        return None
    return Pokemon(**{**data, "stack": tuple(data["stack"]), "attached": tuple(data["attached"]),
                      "conditions": tuple(data["conditions"])})


def _board(data):
    zones = {name: tuple(data[name]) for name in ("deck", "hand", "prizes", "discard", "lost")}
    return Board(**{**data, **zones, "active": _pokemon(data["active"]),
                    "bench": tuple(_pokemon(p) for p in data["bench"])})


def _tuples(value):
    return tuple(_tuples(v) for v in value) if isinstance(value, list) else value


def validate_state(state):
    if state.ruleset_id != RULESET or state.definition_revision != REVISION:
        raise ValueError("incompatible ruleset")
    validate_definitions(state.definitions)
    if any(not d.id.startswith("test-") and d.id not in BY_ID and d.id not in OFFICIAL_DEFINITIONS for d in state.definitions):
        raise ValueError("non-test definition")
    if len(state.players) != 2 or state.current not in (0, 1) or state.first not in (0, 1):
        raise ValueError("invalid players")
    definitions = {d.id for d in state.definitions}
    instances = {i.id: i for i in state.instances}
    if len(instances) != 120 or len(state.instances) != 120:
        raise ValueError("invalid instances")
    if any(i.definition_id not in definitions or i.owner not in (0, 1) for i in state.instances):
        raise ValueError("invalid instance")
    for owner, board in enumerate(state.players):
        cards = list(board.deck + board.hand + board.prizes + board.discard + board.lost)
        if state.stadium and state.stadium in instances and instances[state.stadium].owner == owner:
            cards.append(state.stadium)
        if state.stadium_partner and state.stadium_partner in instances and instances[state.stadium_partner].owner == owner:
            cards.append(state.stadium_partner)
        if len(board.bench) > 5 or len(board.prizes) > 6:
            raise ValueError("invalid zones")
        for p in ((board.active,) if board.active else ()) + board.bench:
            if not p.stack or p.damage < 0 or p.damage % 10:
                raise ValueError("invalid Pokemon")
            cards.extend(field_cards(p))
            if p.tool and (p.tool not in instances or state.definition(p.tool).kind != "tool"):
                raise ValueError("invalid tool")
            if any(c not in instances for c in p.stack + p.attached):
                raise ValueError("unknown field card")
            stack = tuple(state.definition(c) for c in p.stack)
            def valid_link(parent, child):
                if child.kind != "evolution":
                    return False
                if parent.id in (child.evolves_from,)+child.alternate_predecessors:
                    return True
                middle = next((d for d in state.definitions if d.id == child.evolves_from), None)
                return parent.kind == "basic" and middle is not None and middle.kind == "evolution" and parent.id in (middle.evolves_from,)+middle.alternate_predecessors
            if (stack[0].kind != "basic" and not stack[0].direct_entry_only) or any(not valid_link(parent, child) for parent, child in zip(stack, stack[1:])):
                raise ValueError("invalid evolution stack")
            if any(state.definition(c).kind != "energy" for c in p.attached):
                raise ValueError("invalid attachment")
        expected = {i.id for i in state.instances if i.owner == owner}
        if len(cards) != 60 or len(expected) != 60 or set(cards) != expected:
            raise ValueError("card conservation failed")
    if state.phase not in ("setup_active", "setup_bench", "bonus", "main", "prize", "promote", "finished", "hammer_target", "ultra_search", "poffin_search", "cyan_search", "bomb_prize", "bomb_promote", "cipher_search", "prime_switch", "pokepad_search", "lantern_search", "akamatsu_search", "akamatsu_attach", "scouting_choice", "revive_duskull", "hadou_choice", "roar_offer", "roar_choice", "hikari_search", "touko_search", "gilly_search", "mighty_offer", "mighty_choice", "runaway_promote", "attack_search", "attack_recover", "attack_switch", "phantom_counters", "jet_bench", "gypso_energy", "mei_energy", "meowth_offer", "meowth_choice", "return_self_promote", "optional_attack_switch", "cruel_target", "volt_move", "talon_search", "inspiration_choice", "voltage_choice", "metallic_choice", "opponent_switch", "trifrost_targets", "telepath_search"):
        raise ValueError("invalid phase")
    if state.phase == "main" and any(b.active is None for b in state.players):
        raise ValueError("active Pokemon missing")
    if state.phase == "prize" and (len(state.pending) != 1 or not 1 <= state.pending[0] <= len(state.players[state.current].prizes)):
        raise ValueError("invalid prize selection")
    if state.phase == "promote" and (state.players[state.current].active is not None or not state.players[state.current].bench):
        raise ValueError("invalid promotion")
    rng = Random()
    rng.setstate(state.rng)


def load_state(source):
    envelope = json.loads(source)
    if envelope.get("schema") != SCHEMA:
        raise ValueError("incompatible state schema")
    data = envelope["state"]
    if data.get("ruleset_id") != RULESET or data.get("definition_revision") != REVISION:
        raise ValueError("incompatible ruleset")
    def restore_attack(a):
        return Attack(**{**a, "typed_cost": tuple(a["typed_cost"])})
    definitions = tuple(Definition(**{**d, "alternate_predecessors": tuple(d["alternate_predecessors"]), "attack": restore_attack(d["attack"]) if d["attack"] else None,
                                     "extra_attacks": tuple(restore_attack(a) for a in d["extra_attacks"])})
                        for d in data["definitions"])
    state = GameState(**{**data, "definitions": definitions,
                         "instances": tuple(Instance(**i) for i in data["instances"]),
                         "players": tuple(_board(b) for b in data["players"]),
                         "rng": _tuples(data["rng"]), "mulligans": tuple(data["mulligans"]),
                         "pending": tuple(data["pending"]), "search_selection": tuple(data["search_selection"])})
    if state_hash(state) != envelope.get("hash"):
        raise ValueError("state hash mismatch")
    validate_state(state)
    return state

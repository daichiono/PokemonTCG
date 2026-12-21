"""Continuous tool and stadium effects used by the basic rule engine."""
def stadium_id(state):
    return state.definition(state.stadium).id if state.stadium else None


def tool_enabled(state):
    return stadium_id(state) != "official:45791"


def field_cards(pokemon):
    return pokemon.stack+pokemon.attached+((pokemon.tool,) if pokemon.tool else ())


def maximum_hp(state, pokemon):
    definition = state.definition(pokemon.stack[-1])
    hp = definition.hp
    if tool_enabled(state) and pokemon.tool and state.definition(pokemon.tool).id == "official:48300":
        hp += 100
    if stadium_id(state) == "official:48705":
        middle = next((d for d in state.definitions if d.id == definition.evolves_from), None)
        if definition.kind == "evolution" and (definition.direct_entry_only or definition.copy_only or (middle and middle.kind == "evolution")):
            hp -= 30
    return hp


def protects_from_ex(state, target, attacker):
    return target.protected_from_ex_turn == state.turn and attacker.is_ex

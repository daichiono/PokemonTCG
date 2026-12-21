"""Immutable S2 game state, separate from unverified recipe metadata."""
from dataclasses import dataclass, replace
from typing import Literal

Player = int

@dataclass(frozen=True)
class Attack:
    name: str
    cost: int
    damage: int
    coin: bool = False
    typed_cost: tuple[str, ...] = ()
    effect: str | None = None

@dataclass(frozen=True)
class Definition:
    id: str
    kind: Literal["basic", "evolution", "energy", "goods", "supporter", "stadium", "tool"]
    hp: int = 0
    evolves_from: str | None = None
    retreat: int = 0
    prizes: int = 1
    attack: Attack | None = None
    is_ex: bool = False
    has_rule: bool = False
    energy_type: str | None = None
    basic_energy: bool = True
    pokemon_type: str | None = None
    weakness: str | None = None
    resistance: str | None = None
    extra_attacks: tuple[Attack, ...] = ()
    ability: str | None = None
    alternate_predecessors: tuple[str, ...] = ()
    direct_entry_only: bool = False
    future: bool = False
    copy_only: bool = False

@dataclass(frozen=True)
class Instance:
    id: str
    definition_id: str
    owner: Player

@dataclass(frozen=True)
class Pokemon:
    stack: tuple[str, ...]
    attached: tuple[str, ...] = ()
    damage: int = 0
    entered_turn: int = 0
    evolved_turn: int = 0
    conditions: tuple[str, ...] = ()
    ability_used_turn: int = 0
    attack_lock_turn: int = 0
    retreat_lock_turn: int = 0
    tool: str | None = None
    protected_from_ex_turn: int = 0
    paralysis_until: int = 0

@dataclass(frozen=True)
class Board:
    deck: tuple[str, ...]
    hand: tuple[str, ...] = ()
    prizes: tuple[str, ...] = ()
    discard: tuple[str, ...] = ()
    lost: tuple[str, ...] = ()
    active: Pokemon | None = None
    bench: tuple[Pokemon, ...] = ()
    attached_energy: bool = False
    retreated: bool = False
    supporter_used: bool = False
    stadium_played: bool = False
    stadium_used: bool = False
    damage_bonus: str | None = None
    last_knockout_turn: int = 0
    meowth_used: bool = False
    fez_used: bool = False
    goods_lock_turn: int = 0
    kangaskhan_used: bool = False

@dataclass(frozen=True)
class Action:
    actor: Player
    kind: str
    target: str | None = None
    card: str | None = None
    payment: tuple[str, ...] = ()

@dataclass(frozen=True)
class Event:
    kind: str
    actor: Player
    cards: tuple[str, ...] = ()
    value: int = 0

@dataclass(frozen=True)
class GameState:
    ruleset_id: str
    definition_revision: str
    instances: tuple[Instance, ...]
    definitions: tuple[Definition, ...]
    players: tuple[Board, Board]
    first: Player
    current: Player
    turn: int
    phase: str
    rng: tuple
    seed: int
    step: int = 0
    winner: Player | None = None
    reason: str | None = None
    mulligans: tuple[int, int] = (0, 0)
    pending: tuple[int, ...] = ()
    resume_player: Player | None = None
    stadium: str | None = None
    stadium_partner: str | None = None
    search_selection: tuple[str, ...] = ()
    ability_source: str | None = None
    end_after_knockouts: bool = False

    def definition(self, instance_id: str) -> Definition:
        instance = next(i for i in self.instances if i.id == instance_id)
        return next(d for d in self.definitions if d.id == instance.definition_id)

    def board(self, player: Player, board: Board) -> "GameState":
        boards = list(self.players)
        boards[player] = board
        return replace(self, players=tuple(boards))

"""Select a reusable tactical module using the deck profile."""
from .strategies.transform import transform
from .strategies.copy import copy
from .strategies.bomb import bomb
from .strategies.energy_scale import energy_scale
from .strategies.disruption_evolution import disruption_evolution


STRATEGIES = {
    'transform': transform,
    'copy': copy,
    'bomb': bomb,
    'energy_scale': energy_scale,
    'disruption_evolution': disruption_evolution,
}


def deck_factors(e, action):
    strategy = STRATEGIES.get(e.profile.get('strategy'))
    return strategy(e, action) if strategy else []


from dataclasses import dataclass, asdict

from poketcgsim.agents.training.pipeline import TrainingConfig
from poketcgsim.agents.optimize import SeedRange
from poketcgsim.agents.search.config import SearchConfig
from poketcgsim.agents.versions import CURRENT
from poketcgsim.agents.evaluation import load_version


@dataclass(frozen=True)
class EvolutionConfig(TrainingConfig):
    mode: str = 'C'
    population_size: int = 3
    crossover_rate: int = 75
    crossover_kind: str = 'mixed'
    elites: int = 1
    diversity_threshold: int = 1  # Mean normalized L1 distance, in thousandths.
    initial_population: tuple[str, ...] = ()

    @property
    def offspring_count(self):
        return self.candidates+self.population_size-1 if self.mode == 'A' else self.candidates

    @property
    def training_slots(self):
        return self.population_size+self.candidates

    def validate(self):
        super().validate()
        if self.mode not in ('A', 'B', 'C') or self.crossover_kind not in ('uniform', 'block', 'mixed'):
            raise ValueError('進化方式または交叉方式が不正です')
        for name, low, high in (('population_size', 3, 16), ('crossover_rate', 0, 100),
                               ('elites', 1, self.population_size-2), ('diversity_threshold', 0, 1000)):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f'進化設定 {name} が範囲外です')
        if len(self.initial_population) > 64 or len(set(self.initial_population)) != len(self.initial_population):
            raise ValueError('再利用する親AIは重複なく64件以内です')
        for version in self.initial_population:
            if version != CURRENT:
                load_version(version)
        return self


def from_dict(raw):
    try:
        values = {**asdict(EvolutionConfig()), **raw}
        for key in ('decks', 'retained', 'initial_population'):
            values[key] = tuple(values[key])
        for key in ('train', 'validation', 'final'):
            values[key] = SeedRange(**values[key])
        values['search'] = SearchConfig(**values['search'])
        return EvolutionConfig(**values).validate()
    except (TypeError, KeyError) as exc:
        raise ValueError('進化学習設定の形式が不正です') from exc

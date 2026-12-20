"""Exact finite-population probabilities and reproducible Monte Carlo sampling."""
from dataclasses import dataclass
from fractions import Fraction
from math import comb, sqrt
from random import Random

DECK_SIZE = 60
HAND_SIZE = 7
PRIZE_SIZE = 6

def hypergeom(n: int, copies: int, draws: int, hits: int) -> Fraction:
    """P(hits) from sampling draws without replacement."""
    if type(n) is not int or type(copies) is not int or type(draws) is not int:
        raise ValueError("枚数は整数にしてください")
    if not 0 <= copies <= n or not 0 <= draws <= n:
        raise ValueError("母集団・対象枚数・抽選枚数が不正です")
    if not 0 <= hits <= copies or not 0 <= draws-hits <= n-copies:
        return Fraction(0)
    return Fraction(comb(copies, hits)*comb(n-copies, draws-hits), comb(n, draws))

@dataclass(frozen=True)
class Model:
    copies: int
    basic_count: int | None = None
    overlap: int = 0

    def __post_init__(self) -> None:
        if type(self.copies) is not int or not 0 <= self.copies <= DECK_SIZE:
            raise ValueError("対象枚数は0〜60の整数です")
        if self.basic_count is None:
            if self.overlap != 0:
                raise ValueError("たねポケモン指定が必要です")
        elif (type(self.basic_count) is not int or type(self.overlap) is not int or
              not 1 <= self.basic_count <= DECK_SIZE or
              not max(0,self.copies+self.basic_count-DECK_SIZE) <= self.overlap <= min(self.copies,self.basic_count)):
            raise ValueError("たねポケモン・対象の重複枚数が不正です")

    @property
    def mulligan_probability(self) -> Fraction | None:
        if self.basic_count is None:
            return None
        return hypergeom(DECK_SIZE,self.basic_count,HAND_SIZE,0)

    def hand_pmf(self, hits: int) -> Fraction:
        base=hypergeom(DECK_SIZE,self.copies,HAND_SIZE,hits)
        if self.basic_count is None:
            return base
        invalid=self.mulligan_probability
        assert invalid is not None
        # No-basic hands are sampled entirely from the non-basic population.
        # Remove these hands before normalizing; a target/basic overlap is accounted for.
        excluded=Fraction(0)
        if DECK_SIZE-self.basic_count >= HAND_SIZE:
            excluded=invalid*hypergeom(DECK_SIZE-self.basic_count,self.copies-self.overlap,HAND_SIZE,hits)
        return (base-excluded)/(1-invalid)

    def joint(self) -> dict[tuple[int,int],Fraction]:
        result={}
        for hand in range(HAND_SIZE+1):
            hand_probability=self.hand_pmf(hand)
            if not hand_probability:
                continue
            for prize in range(PRIZE_SIZE+1):
                result[hand,prize]=hand_probability*hypergeom(DECK_SIZE-HAND_SIZE,self.copies-hand,PRIZE_SIZE,prize)
        return result

@dataclass(frozen=True)
class Simulation:
    trials: int
    seed: int
    joint_counts: dict[tuple[int,int],int]
    first_mulligans: int | None
    redraws: int | None

def simulate(model: Model,trials: int,seed: int) -> Simulation:
    if type(trials) is not int or not 1 <= trials <= 1_000_000:
        raise ValueError("試行数は1〜1,000,000の整数です")
    rng=Random(seed)
    joint_counts={}
    basic_ids=set()
    if model.basic_count is not None:
        basic_ids=set(range(model.overlap)) | set(range(model.copies,model.copies+model.basic_count-model.overlap))
    first_mulligans=redraws=0
    for _ in range(trials):
        draw=rng.sample(range(DECK_SIZE),HAND_SIZE+PRIZE_SIZE)
        if model.basic_count is not None and not basic_ids.intersection(draw[:HAND_SIZE]):
            first_mulligans+=1
            while not basic_ids.intersection(draw[:HAND_SIZE]):
                redraws+=1
                draw=rng.sample(range(DECK_SIZE),HAND_SIZE+PRIZE_SIZE)
        hand=sum(card<model.copies for card in draw[:HAND_SIZE])
        prize=sum(card<model.copies for card in draw[HAND_SIZE:])
        joint_counts[hand,prize]=joint_counts.get((hand,prize),0)+1
    return Simulation(trials,seed,joint_counts,first_mulligans if model.basic_count is not None else None,redraws if model.basic_count is not None else None)

def wilson_interval(successes:int,trials:int) -> tuple[float,float]:
    if not 0 <= successes <= trials or trials<=0:
        raise ValueError("成功回数または試行数が不正です")
    p=successes/trials
    z=1.959963984540054
    denom=1+z*z/trials
    center=(p+z*z/(2*trials))/denom
    margin=z*sqrt((p*(1-p)+z*z/(4*trials))/trials)/denom
    return (0.0 if successes == 0 else max(0.0, center-margin),
            1.0 if successes == trials else min(1.0, center+margin))

def compare(model: Model,simulation: Simulation) -> dict:
    joint=model.joint()
    exact_total=sum(joint.values())
    if exact_total != 1:
        raise ArithmeticError("確率質量の合計が1ではありません")
    def estimate(name, predicate):
        exact=sum((p for (h,s),p in joint.items() if predicate(h,s)),Fraction())
        hits=sum(n for (h,s),n in simulation.joint_counts.items() if predicate(h,s))
        return metric(name,exact,hits,simulation.trials)
    results={
       "opening_at_least_one":estimate("opening_at_least_one",lambda h,s:h>=1),
       "prize_at_least_one":estimate("prize_at_least_one",lambda h,s:s>=1),
       "all_copies_prized":estimate("all_copies_prized",lambda h,s:s==model.copies) if model.copies else None,
       "opening_distribution":[estimate(f"opening_{k}",lambda h,s,k=k:h==k) for k in range(HAND_SIZE+1)],
       "prize_distribution":[estimate(f"prize_{k}",lambda h,s,k=k:s==k) for k in range(PRIZE_SIZE+1)],
       "mulligan_first_hand":metric("mulligan_first_hand",model.mulligan_probability,simulation.first_mulligans,simulation.trials) if model.basic_count is not None else None,
       "expected_redraws":float(model.mulligan_probability/(1-model.mulligan_probability)) if model.basic_count is not None else None,
       "sampled_redraws_mean":simulation.redraws/simulation.trials if simulation.redraws is not None else None,
    }
    return results

def metric(name: str,exact: Fraction,hits:int,trials:int) -> dict:
    low,high=wilson_interval(hits,trials)
    return {"event":name,"exact":float(exact),"exact_fraction":str(exact),
            "monte_carlo":hits/trials,"hits":hits,"wilson_95":[low,high],
            "absolute_difference":abs(hits/trials-float(exact))}

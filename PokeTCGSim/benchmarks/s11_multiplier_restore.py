"""Restore ignored immutable profiles from tracked numeric I2 artifacts, no games."""
from pathlib import Path
import json

from poketcgsim.agents.evaluation import register_parameters
from poketcgsim.agents.ablation.policy import settings, register


def main():
    bench=Path(__file__).resolve().parent
    plan=json.loads((bench/'s11-i2-ga-plan.json').read_text(encoding='utf-8'))
    base=plan['fixed_base']
    if register_parameters(base['base_parameters'])!=base['base_version']:
        raise ValueError('Frozen S9 base fingerprint differs; do not overwrite an old ID')
    source=bench/'S11_MULTIPLIER_GA_RESULTS.json'
    individuals=(json.loads(source.read_text(encoding='utf-8'))['individuals'] if source.exists()
                 else plan['initial_individuals'])
    count=0
    for version,individual in individuals.items():
        if register(settings(base['base_version'],0,individual['genes']))!=version:
            raise ValueError('Frozen H/I1 code or multiplier identity differs')
        count+=1
    print('RESTORED',count,'immutable research profiles; no matches or formal adoption')


if __name__=='__main__': main()

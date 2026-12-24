"""Restore saved J2 profiles without mutating prior candidates or weights."""
from s11_deck_study import BENCH,read
from poketcgsim.agents.deck_planner.config import DeckConfig,register
from poketcgsim.agents.selective.config import load as load_parent

def main():
    from s11_selective_restore import main as restore_parent
    restore_parent();plan=read(BENCH/'s11-j2-plan.json')
    if load_parent(plan['versions']['P']).mode!='strict':raise ValueError('Parent is not frozen strict D1')
    for role,raw in plan['configs'].items():
        version=register(DeckConfig(**raw))
        if version!=plan['versions'][role]:raise ValueError('J2 source/settings differ; old ID not overwritten')
        print(role,version)

if __name__=='__main__':main()

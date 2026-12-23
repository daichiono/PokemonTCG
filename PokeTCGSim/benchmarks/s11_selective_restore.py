"""Restore current saved J1B configs exactly; never overwrite an old ID."""
from s11_selective_study import BENCH,read
from poketcgsim.agents.selective.config import SelectiveConfig,register

def main():
    plan=read(BENCH/'s11-j1b-plan.json')
    from s11_multiplier_restore import main as restore_B
    restore_B()
    for role,raw in plan['configs'].items():
        version=register(SelectiveConfig(**raw))
        if version!=plan['versions'][role]:raise ValueError('Source/settings differ from frozen candidate')
        print(role,version)

if __name__=='__main__':main()

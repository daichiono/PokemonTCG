"""Restore frozen J4 profiles; no learning, matches or old-ID overwrite."""
from pathlib import Path
import json
from poketcgsim.agents.integrated.config import IntegratedConfig,register

def main():
    from s11_efficient_restore import main as restore_parent
    restore_parent()
    plan=json.loads((Path(__file__).with_name('s11-j4-plan.json')).read_text(encoding='utf-8'))
    for role,raw in plan['configs'].items():
        version=register(IntegratedConfig(**raw))
        if version!=plan['versions'][role]:raise ValueError('J4 source/settings differ; old ID not overwritten')
        print(role,version)
if __name__=='__main__':main()

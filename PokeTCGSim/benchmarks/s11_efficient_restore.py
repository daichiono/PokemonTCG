"""Restore frozen J3-C profiles; no learning, matches or old-ID overwrite."""
from pathlib import Path
import json
from poketcgsim.agents.efficient.config import EfficientConfig,register

def main():
    from s11_deck_restore import main as restore_parent
    restore_parent()
    plan=json.loads((Path(__file__).with_name('s11-j3c-plan.json')).read_text(encoding='utf-8'))
    for role,raw in plan['configs'].items():
        version=register(EfficientConfig(**raw))
        if version!=plan['versions'][role]:raise ValueError('J3-C source/settings differ; old ID not overwritten')
        print(role,version)
if __name__=='__main__':main()

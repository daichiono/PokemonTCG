"""Restore frozen J3-B profiles; no learning, matches or old-ID overwrite."""
from pathlib import Path
import json
from poketcgsim.agents.multiturn.config import MultiConfig,register

def main():
    from s11_deck_restore import main as restore_parent
    restore_parent()
    plan=json.loads((Path(__file__).with_name('s11-j3b-plan.json')).read_text(encoding='utf-8'))
    for role,raw in plan['configs'].items():
        version=register(MultiConfig(**raw))
        if version!=plan['versions'][role]:raise ValueError('J3-B source/settings differ; old ID not overwritten')
        print(role,version)
if __name__=='__main__':main()

from . import Plan,finish_possible
from poketcgsim.agents.strategies.copy import COPY_PRINTINGS,copy_value

def generate(e):
    if not any(e.definition(p.stack[-1]).id=='official:45978' for p in e.field):return []
    known=tuple(x for x in e.o.get('known_top',())[:1] if x in COPY_PRINTINGS)
    hand=tuple(c for c in e.hand if e.definition(c).id in COPY_PRINTINGS)
    academy=any(a.kind=='academy' and a.card in hand for a in e.o['actions'])
    return [Plan('SLOWKING_COPY','ヤドキング：既知トップ・コピー攻撃',tuple(p.stack[0] for p in e.field if e.definition(p.stack[-1]).id=='official:45978'),
        {'known_top':known,'known_copy_hand':hand,'academy_legal':academy,
         'copy_revealed':e.o['phase']=='inspiration_choice','finish_possible':finish_possible(e)},not known and e.o['phase']!='inspiration_choice' and not academy)]

def relevance(e,a):
    if a.kind=='academy' and a.card and e.definition(a.card).id in COPY_PRINTINGS:return 8+copy_value(e,e.definition(a.card))/100
    if a.kind=='copy_attack':return 8
    if a.kind=='attack' and e.o.get('known_top'):return 7
    if a.kind in ('attach','switch','retreat'):
        target=e.pokemon(a.target,e.field)
        if target and e.definition(target.stack[-1]).id=='official:45978':return 5
    return 0

def progress(e):return (int(e.o['phase'] in ('inspiration_choice','trifrost_targets','steel_choice','cruel_target')),int(bool(e.o.get('known_top') and e.o['known_top'][0] in COPY_PRINTINGS)),int(bool(e.active and e.best_damage(e.active)>0)))

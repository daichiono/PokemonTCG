from . import Plan,finish_possible
from poketcgsim.agents.planner.goals import inverse

def generate(e):
    line=[p for p in e.field if e.definition(p.stack[-1]).id in ('official:46705','official:46706','official:48932','official:49654')]
    if not line:return []
    return [Plan('WATER_CHANGE','イルカマン：チェンジ・再配置・攻撃',tuple(p.stack[0] for p in line),
        {'targets':{p.stack[0]:inverse(e,p) for p in line},'own_choice_visible':e.o['phase']=='mighty_choice',
         'legal_moves':sorted({a.kind for a in e.o['actions'] if a.kind in ('switch','retreat','surfing_beach')}),
         'finish_possible':finish_possible(e)},e.o['phase']!='mighty_choice' and any(e.definition(p.stack[-1]).id=='official:46706' for p in line))]

def relevance(e,a):
    if a.kind=='mighty_choice':return 8 if a.card else 0
    if a.kind=='mighty_accept':return 7
    target=e.pokemon(a.target,e.field)
    if a.kind in ('attack','copy_attack'):return 6
    if a.kind in ('switch','retreat','surfing_beach') and target:return 5 if e.definition(target.stack[-1]).id=='official:48932' else 1
    if a.kind in ('attach','evolve','attach_tool') and target:return 4 if target.stack[0] in {p.stack[0] for p in e.field if e.definition(p.stack[-1]).id in ('official:46705','official:46706','official:48932')} else 0
    return 0

def progress(e):return (sum(e.definition(p.stack[-1]).id=='official:48932' for p in e.field),int(bool(e.active and e.definition(e.active.stack[-1]).id=='official:48932')),int(bool(e.active and e.best_damage(e.active)>0)))

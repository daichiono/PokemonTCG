from . import Plan,finish_possible
from poketcgsim.agents.planner.goals import inverse
from poketcgsim.agents.common_strategy import missing_energy

def generate(e):
    main=[p for p in e.field if e.definition(p.stack[-1]).id=='official:50396']
    if not main:return []
    return [Plan('RAYQUAZA_ENERGY','レックウザ：色条件・加速・移動',tuple(p.stack[0] for p in main),
        {'attackers':{p.stack[0]:inverse(e,p) for p in main},'known_fire':sum(e.definition(c).energy_type=='fire' for c in e.hand),
         'public_accelerators':tuple(p.stack[0] for p in e.field if e.definition(p.stack[-1]).ability=='golden_flame'),
         'finish_possible':finish_possible(e)})]

def relevance(e,a):
    if a.kind=='attack':return 8
    if a.kind=='golden_flame':return 7+len(a.payment)/10
    p=e.pokemon(a.target,e.field)
    if a.kind in ('attach','energy_switch') and p and e.definition(p.stack[-1]).id=='official:50396':return 7
    if a.kind in ('switch','retreat','surfing_beach') and p and e.definition(p.stack[-1]).id=='official:50396':return 5
    return 0

def progress(e):
    main=[p for p in e.field if e.definition(p.stack[-1]).id=='official:50396']
    return (int(bool(e.active in main and e.best_damage(e.active)>0)),-min((missing_energy(e.desired_attack(p),e.types(p)) for p in main),default=99),sum(t in ('fire','electric') for p in e.field for t in e.types(p)))

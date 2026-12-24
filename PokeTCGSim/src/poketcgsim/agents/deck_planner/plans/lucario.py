from . import Plan,finish_possible
from poketcgsim.agents.planner.goals import inverse
from poketcgsim.effects.bomb import BOMB

def generate(e):
    attackers=[p for p in e.field if e.definition(p.stack[-1]).id in ('official:43761','official:50912')]
    if not attackers:return []
    bombs=[p for p in e.field if e.definition(p.stack[-1]).id in BOMB and e.o['ability_enabled'].get(p.stack[0])]
    return [Plan('LUCARIO_BOMB_ATTACK','ルカリオ：進化・ボム後の攻撃',tuple(p.stack[0] for p in attackers),
        {'attackers':{p.stack[0]:inverse(e,p) for p in attackers},'bomb_sources':tuple(p.stack[0] for p in bombs),
         'opponent_prizes':e.other['prize_count'],'finish_possible':finish_possible(e)})]

def relevance(e,a):
    if a.kind=='bomb':
        p=e.pokemon(a.target,e.opposing);source=e.pokemon(a.card,e.field)
        if p and source:return 8+int(BOMB[e.definition(source.stack[-1]).id]>=e.remaining_hp(p))
    if a.kind in ('attack','phantom_counters'):return 7
    target=e.pokemon(a.target,e.field)
    if a.kind in ('evolve','rare_candy','attach') and target and e.definition(target.stack[-1]).id in ('official:43761','official:50912'):return 6
    if a.kind in ('switch','retreat') and target and e.definition(target.stack[-1]).id=='official:50912':return 5
    return 0

def progress(e):return (int(bool(e.active and e.definition(e.active.stack[-1]).id=='official:50912' and e.best_damage(e.active)>0)),sum(e.definition(p.stack[-1]).id=='official:50912' for p in e.field))

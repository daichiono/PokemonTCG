from poketcgsim.agents.selective.trigger import triggers as parent_triggers
from poketcgsim.agents.policy import Heuristic
from poketcgsim.effects.bomb import BOMB
from .plans import generate

TACTICAL_CHOICES=frozenset(('mighty_choice','inspiration_choice','phantom_counters','trifrost_targets','steel_choice','cruel_target'))

def triggers(obs,deck,baseline,mode):
    reasons,skip=parent_triggers(obs,deck,baseline,mode)
    if mode=='disabled' or skip in ('baseline_immediate_win','first_turn') or len(obs['actions'])<=1:return reasons,skip
    if obs['phase']!='main' and obs['phase'] not in TACTICAL_CHOICES:return reasons,skip
    plans=generate(obs,deck);e=Heuristic(obs,deck,'deck');kinds={a.kind for a in obs['actions']}
    ready_combo=len(kinds & {'attach','evolve','rare_candy','golden_flame','energy_switch','switch','retreat','academy','bomb','adrena_brain','attack'})>=2
    upper=0
    damage=max((e.best_damage(p) for p in e.field),default=0)
    bomb=max((BOMB.get(e.definition(p.stack[-1]).id,0) for p in e.field if obs['ability_enabled'].get(p.stack[0])),default=0)
    for p in e.opposing:
        if e.remaining_hp(p)<=max(damage,bomb):upper+=e.definition(p.stack[-1]).prizes
    extra=[]
    for plan in plans:
        known=not plan.conditional
        possible=plan.prerequisites.get('finish_possible') or e.own['prize_count']<=upper
        if known and possible and (ready_combo or obs['phase'] in TACTICAL_CHOICES):extra.append('J2_'+plan.kind)
    all_reasons=tuple(dict.fromkeys((*reasons,*extra)))
    return all_reasons,'triggered' if all_reasons else skip

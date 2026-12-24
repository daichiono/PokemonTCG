"""Cheap root-only tests. No live GameState or sampled future is consulted."""
from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.planner.goals import inverse
from poketcgsim.agents.tactical.projection import active_route,project,ENERGY_ACTIONS,MOVES
from poketcgsim.agents.tactical.features import public_danger

def triggers(obs,deck,base,mode):
    if mode=='disabled':return (), 'disabled'
    if obs['phase']!='main' or len(obs['actions'])<=1:return (), 'forced_or_setup'
    if any(f.code=='win' and f.value>=500 for f in base.selected.factors):return (), 'baseline_immediate_win'
    if obs['turn']==1:return (), 'first_turn'
    e=Heuristic(obs,deck,'deck');kinds={a.kind for a in obs['actions']};reasons=[]
    tactical=kinds & {'bomb','golden_flame','energy_switch','evolve','rare_candy','boss','prime','switch','retreat'}
    public_finish=(e.own['prize_count']<=3 or len(e.opposing)==1)
    near_attack=any(e.best_damage(p)>0 for p in e.field)
    preparation_combo=len(kinds & {'attach','evolve','rare_candy','golden_flame','energy_switch','boss','switch','retreat'})>=2
    if tactical and public_finish and ('bomb' in kinds or near_attack or preparation_combo):
        reasons.append('T1_possible_win')
    if mode.removeprefix('shadow_')=='tactical':
        if len(kinds & {'attach','evolve','rare_candy','golden_flame','energy_switch','switch','retreat'})>=2:
            for p in e.field:
                pre=inverse(e,p)
                if pre['missing_energy'] is not None and pre['missing_energy']<=2 and (not pre['evolution_required'] or pre['known_evolution_cards']):
                    if not any(a.kind in ('attack','copy_attack') for a in obs['actions']) and (pre['legal_acceleration'] or (pre['known_energy_cards'] and pre['evolution_timing_legal'])):
                        reasons.append('T2_known_attack_route');break
        if 'bomb' in kinds and any(a.kind in ('attack','copy_attack') for a in obs['actions']):reasons.append('T3_extra_prizes')
        if base.selected.action.kind in ENERGY_ACTIONS|MOVES and active_route(e) and not active_route(project(e,base.selected.action)):
            reasons.append('T4_preparation_loss')
    if any(f.code=='risk' and f.value<=-500 for f in base.selected.factors):reasons.append('T5_immediate_loss')
    if base.selected.action.kind in MOVES and e.active:
        after=project(e,base.selected.action)
        if after.active and public_danger(after,after.active)>=after.remaining_hp(after.active) and public_danger(e,e.active)<e.remaining_hp(e.active):
            reasons.append('T5_public_lethal_position')
    return tuple(dict.fromkeys(reasons)), 'triggered' if reasons else 'ordinary_baseline_decision'

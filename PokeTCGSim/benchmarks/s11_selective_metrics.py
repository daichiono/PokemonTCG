"""Actual override episodes and separate forced/nonforced timing distributions."""
from collections import Counter
from s11_multiplier_metrics import CauseMeter

class SelectiveMeter(CauseMeter):
    def __init__(self,*args):
        super().__init__(*args);self.s=Counter();self.reasons=Counter();self.triggers=Counter();self.times=[];self.selective_examples=[];self.episode=None
    def inspect(self,before,decision,obs,after,events):
        if obs['player']==self.side:
            r=getattr(decision,'selective',None)
            if r:
                self.s['decisions']+=1;self.s['triggered']+=r['triggered'];self.s['nodes']+=r['nodes']
                self.s['max_nodes']=max(self.s['max_nodes'],r['nodes']);self.s['alternative_found']+=r['alternative_found']
                self.s['approved']+=r['approved'];self.s['overridden']+=r['overridden'];self.s['returned_to_B']+=r['returned_to_B']
                self.s['previous_plan_invalidated']+=r['previous_plan_invalidated'];self.s['uncertain_routes']+=r['uncertain_routes']
                self.s['incomparable']+=r['reason'] in ('baseline_incomparable','no_comparable_alternative')
                self.s['uncertainty_rejected']+=r['reason']=='baseline_incomparable' and r.get('baseline_stop')=='unknown_information'
                self.s['opponent_choice_rejected']+=r['reason']=='baseline_incomparable' and r.get('baseline_stop')=='opponent_choice'
                self.s['budget_stops']+=r['reason'] in ('time_safety','node_budget_incomplete') or 'stop' in r
                self.reasons[r['reason']]+=1;self.triggers.update(r['triggers'])
                self.times.append({'ms':obs.get('_headless_decision_ms',r['seconds']*1000),'triggered':r['triggered'],'forced':r['forced']})
                if r['approved'] and len(self.selective_examples)<2:
                    self.selective_examples.append({'seed':self.ai_seed-1000003,'step':before.step,'turn':before.turn,'deck':self.deck,
                        'mode':r['mode'],'baseline_action':r['baseline_action'],'final_action':r['final_action'],
                        'baseline_route':r['baseline_route'],'alternative_route':r['alternative_route'],
                        'reason':r['reason'],'overridden':r['overridden'],'shadow_only':r['mode'].startswith('shadow_')})
                if r['overridden']:
                    if self.episode:self.s['episode_replanned']+=1
                    self.episode={'turn':before.turn,'reason':r['reason'],'prizes':len(before.players[self.side].prizes),'B_assisted':False}
                elif self.episode:self.episode['B_assisted']=True
        if self.episode:
            e=self.episode;reason=e['reason'];a=decision.selected.action
            success=(after.phase=='finished' and after.winner==self.side) if reason=='WIN_NOW' else (
                len(after.players[self.side].prizes)<e['prizes'] if reason=='TAKE_PRIZES' else
                a.actor==self.side and a.kind in ('attack','copy_attack') and any(x.kind in ('damage','damage_counters') and x.value>0 for x in events))
            if success:
                self.s['actual_goal_achieved']+=1;self.s['actual_goal_B_assisted']+=e['B_assisted'];self.episode=None
            elif after.phase=='finished' or after.turn!=e['turn']:
                self.s['episode_expired']+=1;self.episode=None
        super().inspect(before,decision,obs,after,events)
    def result(self,report):
        result=super().result(report);result['selective']={'counts':dict(self.s),'reasons':dict(self.reasons),'triggers':dict(self.triggers),
            'times':self.times,'examples':self.selective_examples,'unresolved_episode':self.episode is not None,
            'scope':'observed goal predicates; B assistance separate; WIN in shadow is prediction only'}
        return result

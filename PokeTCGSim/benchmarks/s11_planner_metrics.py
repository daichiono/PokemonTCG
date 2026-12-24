"""Executed-goal episodes; model predictions never count as actual success."""
from collections import Counter
from dataclasses import fields, replace

from s11_multiplier_metrics import CauseMeter
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.planner.goals import Goal, achieved
from s11_ablation_metrics import MAIN
from poketcgsim.agents.planner.adapter import public_flags


class PlannerMeter(CauseMeter):
    def __init__(self,*args):
        super().__init__(*args)
        self.planning=Counter(); self.selected_goals=Counter(); self.started_goals=Counter()
        self.success=Counter(); self.assisted=Counter(); self.failures=Counter()
        self.action_counts=[]; self.timings=[]; self.active_goal=None
        self.main_attack=False

    def inspect(self,before,decision,obs,after,events):
        actor=obs['player']; action=decision.selected.action
        if actor==self.side:
            p=before.players[actor].active
            if p and before.definition(p.stack[-1]).id in MAIN[self.deck] and action.kind in ('attack','copy_attack') and any(e.kind in ('damage','damage_counters') and e.actor==actor for e in events):
                self.main_attack=True
            report=getattr(decision,'planner',None)
            if report is not None:
                self.planning['decisions']+=1; self.timings.append(1000*report['seconds'])
                self.planning['nodes']+=report['nodes']
                self.planning['max_nodes']=max(self.planning['max_nodes'],report['nodes'])
                self.planning['fallback_decisions']+=report['fallback']
                self.planning['goal_changes']+=report['goal_changed']
                self.planning['plan_changes']+=report['plan_changed']
                self.planning['conditional_decisions']+=report['conditional']
                forced=report['failure']=='forced_or_setup_or_blind_prize'
                self.planning['search_attempts']+=not forced
                self.planning['generated_plans']+=not report['fallback']
                if report['fallback']: self.failures[report['failure']]+=1
                goal=report.get('goal')
                if goal:
                    self.selected_goals[goal['kind']]+=1
                    if not self.active_goal or self.active_goal['key']!=goal['key'] or self.active_goal['root']['turn']!=obs['turn']:
                        if self.active_goal: self.planning['abandoned_episodes']+=1
                        specification=Goal(**{f.name:goal[f.name] for f in fields(Goal)})
                        self.active_goal={'key':goal['key'],'goal':specification,
                            'root':{k:v for k,v in obs.items() if not k.startswith('_')},
                            'events':[],'actions':[],'own_actions':0,'fallback':False,'attacker':None}
                        self.started_goals[goal['kind']]+=1
                if self.active_goal:
                    self.active_goal['fallback']|=report['fallback']
                    self.active_goal['own_actions']+=1
            elif self.active_goal:
                self.active_goal['fallback']=True
                self.active_goal['own_actions']+=1
        if self.active_goal:
            episode=self.active_goal; episode['events'].extend(events); episode['actions'].append(action)
            if actor==self.side and action.kind in ('attack','copy_attack') and before.players[actor].active:
                episode['attacker']=before.players[actor].active.stack[0]
            leaf=agent_observation(replace(after,current=self.side),self.side)
            leaf['public_locks']=public_flags(after)
            leaf.update(_winner=after.winner if after.phase=='finished' else None,
                _turn_ended=after.phase=='finished' or after.turn!=episode['root']['turn'],
                _path_attacker=episode['attacker'])
            if achieved(episode['goal'],episode['root'],leaf,self.deck,tuple(episode['events']),tuple(episode['actions'])):
                category=episode['goal'].kind
                (self.assisted if episode['fallback'] else self.success)[category]+=1
                self.action_counts.append(episode['own_actions']); self.active_goal=None
            elif after.phase=='finished' or after.turn!=episode['root']['turn']:
                self.planning['expired_episodes']+=1; self.active_goal=None
        super().inspect(before,decision,obs,after,events)

    def result(self,report):
        result=super().result(report)
        result['planner']={'counts':dict(self.planning),'selected_goals':dict(self.selected_goals),
            'started_episodes':dict(self.started_goals),'planner_only_success':dict(self.success),
            'fallback_assisted_success':dict(self.assisted),'fallback_reasons':dict(self.failures),
            'successful_action_counts':self.action_counts,'decision_ms':self.timings,
            'unresolved_episode':self.active_goal is not None,'main_attack_established':self.main_attack,
            'achievement_scope':'executed observation predicates; no model-only achievements; public-threat/next-turn estimates remain hypotheses'}
        return result

"""Bounded two-attack prize scenarios. No hidden state or sampled future enters."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from math import ceil
from functools import lru_cache
from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.common_strategy import attacks,missing_energy,apparent_threat
from poketcgsim.storage.snapshot import content_hash

HORIZON=2
LIMIT=12

@lru_cache(maxsize=1)
def fingerprint():
    package=Path(__file__).resolve().parent
    return content_hash({'schema':1,'horizon':HORIZON,'limit':LIMIT,
        'sources':{p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(package.glob('*.py'))},
        'estimator':{name:sha256((package.parents[1]/name).read_bytes()).hexdigest() for name in (
            'agents/policy.py','agents/common_strategy.py','agents/observation.py','agents/profiles.py','agents/deck_profiles.json',
            'effects/official_pokemon.py','effects/continuous.py')}})

def _public(e):
    return {'turn':e.o['turn'],'own_prizes':e.own['prize_count'],'opponent_prizes':e.other['prize_count'],
        'own':{p.stack[0]:{'printing':e.definition(p.stack[-1]).id,'energy':list(p.attached),'hp':e.remaining_hp(p)} for p in e.field},
        'opponent':{p.stack[0]:{'printing':e.definition(p.stack[-1]).id,'hp':e.remaining_hp(p)} for p in e.opposing}}

def _leg(e,attacker,target,attack,opportunity,damage,hits=1):
    missing=missing_energy(attack,e.types(attacker))
    conditions=['opponent response unmodelled','target remains available','attacker survives or is replaced with a newly observed route']
    if attacker!=e.active:conditions.append('attacker must reach active legally')
    if target!=e.enemy or opportunity>1 or hits>1:conditions.append('target must reach opponent active; opponent promotion is not controlled')
    if missing:conditions.append('energy requirements must be met from subsequently observed legal actions')
    if attack.coin or attacker.conditions:conditions.append('coin/status outcome uncertain')
    if attacker.attack_lock_turn>=e.o['turn']:conditions.append('attack restriction must be rechecked')
    if attack.effect:conditions.append('attack effect and post-attack resource/lock changes require engine revalidation')
    if opportunity>1 or hits>1:conditions.append('future draw is excluded; board and resources may change')
    return {'opportunity':opportunity,'attack_name':attack.name,'attacker':attacker.stack[0],'target':target.stack[0],
        'attacker_printing':e.definition(attacker.stack[-1]).id,'target_printing':e.definition(target.stack[-1]).id,
        'estimated_damage_per_attack':damage,'attacks':hits,'missing_energy_now':missing,
        'prizes_if_knocked_out':e.definition(target.stack[-1]).prizes,'conditions':conditions}

def replan(previous,current,selected):
    if not previous or not previous.get('selected'):return {'status':'new','observed_prize_progress':0}
    old=previous['selected'];origin=previous['observed'];now=current
    progress=origin['own_prizes']-now['own_prizes']
    common={'observed_prize_progress':max(0,progress),'previous_key':old['key'],
        'causality':'observed prize count change, not attributed to this plan'}
    if now['turn']<origin['turn']:return {**common,'status':'invalidated_rewind'}
    if now['turn']>previous.get('episode_start_turn',origin['turn'])+3:return {**common,'status':'expired_horizon'}
    targets={leg['target'] for leg in old['legs']};sources={leg['attacker'] for leg in old['legs']}
    if sources-set(now['own']):return {**common,'status':'invalidated_attacker'}
    if targets-set(now['opponent']):
        return {**common,'status':'observed_progress_replan' if progress>0 else 'invalidated_target_without_prize_evidence'}
    if any(now['own'][key]!=origin['own'].get(key) for key in sources) or any(now['opponent'][key]!=origin['opponent'].get(key) for key in targets):
        return {**common,'status':'replanned_board_or_resources'}
    if now['opponent_prizes']!=origin['opponent_prizes'] or progress:return {**common,'status':'replanned_prize_race'}
    return {**common,'status':'continued' if selected and selected['key']==old['key'] else 'replaced'}

def analyze(observation,deck,previous=None):
    """Return estimates only. Caller must never treat a plan as an action certificate."""
    e=Heuristic(observation,deck,'deck');observed=_public(e);routes=[]
    for attacker in e.field:
        for attack in attacks(e.definition(attacker.stack[-1])):
            # More than two missing energy is outside this small public model.
            if missing_energy(attack,e.types(attacker))>HORIZON:continue
            for target in e.opposing:
                damage=e.attack_estimate(attacker,attack,target)[0]
                if damage<=0 or e.remaining_hp(target)<=0:continue
                hits=ceil(e.remaining_hp(target)/damage)
                if hits>HORIZON:continue
                first=_leg(e,attacker,target,attack,1,damage,hits)
                routes.append([first])
                if hits!=1:continue
                for followup in e.field:
                    for following in attacks(e.definition(followup.stack[-1])):
                        if missing_energy(following,e.types(followup))>HORIZON:continue
                        for next_target in e.opposing:
                            if next_target==target:continue
                            next_damage=e.attack_estimate(followup,following,next_target)[0]
                            if next_damage>0 and next_damage>=e.remaining_hp(next_target):
                                routes.append([first,_leg(e,followup,next_target,following,2,next_damage)])
    plans={}
    for legs in routes:
        prizes=sum(leg['prizes_if_knocked_out'] for leg in legs)
        source=next(p for p in e.field if p.stack[0]==legs[0]['attacker'])
        response_damage=max((apparent_threat(e,source,p,extra_energy=0) for p in e.opposing),default=0)
        # This is ONE possible public response, never exhaustive or guaranteed.
        given=e.definition(source.stack[-1]).prizes
        lose_on_reply=response_damage>=e.remaining_hp(source) and given>=e.other['prize_count']
        key=content_hash({'legs':[{k:leg[k] for k in ('attacker','target','attack_name','attacker_printing','target_printing','attacks','estimated_damage_per_attack')} for leg in legs]})
        plans[key]={'key':key,'conditional':True,'certified_win':False,'legs':legs,
            'attack_opportunities':sum(leg['attacks'] for leg in legs),'prizes_if_conditions_hold':min(prizes,e.own['prize_count']),
            'finishes_if_conditions_hold':prizes>=e.own['prize_count'],
            'reply_scenario':{'kind':'public attacker knocks out first attacker','estimated_damage':response_damage,
                'knockout_possible_with_public_energy':response_damage>=e.remaining_hp(source),
                'prizes_given_if_knocked_out':given,'loses_if_knocked_out':given>=e.other['prize_count'],
                'loses_on_modelled_reply':lose_on_reply,'unmodelled':['opponent hand','draw','evolution','acceleration','gust','healing','other responses']},
            'execution':'advisory only; existing D1 action unchanged'}
    ordered=sorted(plans.values(),key=lambda p:(-int(p['finishes_if_conditions_hold']),int(p['reply_scenario']['loses_on_modelled_reply']),-p['prizes_if_conditions_hold'],p['attack_opportunities'],sum(x['missing_energy_now'] for x in p['legs']),p['key']))[:LIMIT]
    selected=ordered[0] if ordered else None
    status=replan(previous,observed,selected)
    continued=bool(previous and selected and previous.get('selected') and selected['key']==previous['selected']['key'] and status['status'] not in ('expired_horizon','invalidated_rewind','invalidated_attacker','invalidated_target_without_prize_evidence'))
    return deepcopy({'schema_version':1,'planner_version':'s11j3-shadow-'+fingerprint().split(':')[1][:16],
        'scope':'conditional two-own-attack prize scenarios; not executable multi-turn search',
        'horizon':HORIZON,'limit':LIMIT,'observed':observed,'plans':ordered,'selected':selected,
        'episode_start_turn':previous.get('episode_start_turn',observed['turn']) if continued else observed['turn'],
        'replan':status,'action_override':False,'unknown_future_used':False})

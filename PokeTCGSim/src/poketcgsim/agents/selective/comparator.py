"""Same root-to-endpoint accounting; no terminal action-score summation."""
from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.tactical.projection import active_route,actual_followups,usable
from poketcgsim.agents.tactical.features import public_danger

def outcome(root,leaf,deck,events,path,finished,winner):
    actor=root['player'];old=Heuristic(root,deck,'deck');new=Heuristic(leaf,deck,'deck')
    def board(e):return {p.stack[0]:{'card':e.definition(p.stack[-1]).id,'evolution':len(p.stack),
        'energy':list(p.attached),'damage':p.damage,'active':p==e.active} for p in e.field}
    old_field=board(old);new_field=board(new)
    energy=lambda e:sum(len(p.attached) for p in e.field)
    main=lambda e:sum(bool(usable(e,p,next_turn=True)) for p in e.field if e.profile['priority'].get(e.definition(p.stack[-1]).id.removeprefix('official:'),0)>=60)
    known_loss=set(root['players'][actor]['hand']) & (set(leaf['players'][actor]['discard'])-set(root['players'][actor]['discard']))
    known_spent=set(leaf['players'][actor]['discard'])-set(root['players'][actor]['discard'])
    energy_spent=sum(c in root['visible_definitions'] and root['visible_definitions'][c].kind=='energy' for c in known_spent)
    damage=sum(e.value*(10 if e.kind=='damage_counters' else 1) for e in events if e.kind in ('damage','damage_counters') and e.actor==actor)
    risk=public_danger(new,new.active)>=new.remaining_hp(new.active) if new.active else True
    return {'terminal':finished,'win':finished and winner==actor,'loss':finished and winner==1-actor,
        'prizes_taken':root['players'][actor]['prize_count']-leaf['players'][actor]['prize_count'],
        'prizes_given':root['players'][1-actor]['prize_count']-leaf['players'][1-actor]['prize_count'],
        'attacked':any(a.actor==actor and a.kind in ('attack','copy_attack') for a in path) and damage>0,
        'damage':damage,'energy_delta':energy(new)-energy(old),'energy_spent':energy_spent,'hand_attachment_used':any(a.actor==actor and a.kind=='attach' for a in path),
        'supporter_used':bool(leaf['supporter_used'] and not root['supporter_used']),
        'retreat_used':any(a.actor==actor and a.kind=='retreat' for a in path),
        'main_ready':main(new),'followup_ready':actual_followups(new),'active_route':active_route(new),
        'own_field':new_field,'lost_field':sorted(set(old_field)-set(new_field)),
        'lost_main':[c for c in old_field if c not in new_field and old.profile['priority'].get(old_field[c]['card'].removeprefix('official:'),0)>=60],
        'known_hand_value_spent':sum(max(0,old.card_value(c)) for c in known_loss),
        'hand_delta':new.own['hand_count']-old.own['hand_count'],
        'deck_delta':new.own['deck_count']-old.own['deck_count'],
        'discard_delta':len(new.own['discard'])-len(old.own['discard']),
        'public_lethal_risk':risk,'action_count':len(path)}

def rank(result):
    return (int(result['win']),-int(result['loss']),result['prizes_taken']-result['prizes_given'],
        int(result['attacked']),result['damage'],-len(result['lost_field']),result['main_ready'],
        result['followup_ready'],result['energy_delta'],-result['known_hand_value_spent'],-result['action_count'])

def gate(baseline,alternative,mode):
    if baseline['win']:return False,'baseline_certified_win'
    if alternative['win'] and not baseline['win']:return True,'WIN_NOW'
    if baseline['loss'] and not alternative['loss']:return True,'AVOID_CRITICAL_LOSS'
    if mode.removeprefix('shadow_')=='strict':return False,'strict_scope'
    if alternative['loss']:return False,'critical_loss'
    if alternative['prizes_given']>baseline['prizes_given']:return False,'worse_prizes_given'
    if len(alternative['lost_field'])>len(baseline['lost_field']):return False,'lost_pokemon'
    if not set(alternative['lost_main'])<=set(baseline['lost_main']):return False,'lost_main'
    if alternative['main_ready']<baseline['main_ready'] or alternative['followup_ready']<baseline['followup_ready']:return False,'readiness_loss'
    if alternative['energy_delta']<baseline['energy_delta']-1 or alternative['energy_spent']>baseline['energy_spent']+1 or alternative['known_hand_value_spent']>baseline['known_hand_value_spent']+80:return False,'excess_resource_cost'
    if alternative['public_lethal_risk'] and not baseline['public_lethal_risk']:return False,'public_lethal_risk'
    if alternative['prizes_taken']>baseline['prizes_taken']:return True,'TAKE_PRIZES'
    if alternative['prizes_taken']<baseline['prizes_taken']:return False,'worse_prizes_taken'
    if alternative['attacked'] and not baseline['attacked']:return True,'ATTACK_NOW'
    if alternative['active_route'] and not baseline['active_route'] and alternative['main_ready']>baseline['main_ready']:return True,'PRESERVE_ATTACK_ROUTE'
    return False,'no_clear_benefit'

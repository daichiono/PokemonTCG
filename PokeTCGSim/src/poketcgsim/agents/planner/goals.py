"""Goal generation, inverse preconditions and observed achievement predicates."""
from dataclasses import dataclass, asdict
from collections import Counter

from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.common_strategy import missing_energy, apparent_threat, attacks
from poketcgsim.agents.tactical.projection import usable, actual_followups
from poketcgsim.domain.game import Pokemon

NAMES={'WIN_NOW':'この番に勝利','TAKE_PRIZES':'きぜつ・サイド取得','ATTACK_NOW':'有効な攻撃を成立',
    'DEVELOP_ATTACKER':'主力を育成','PREPARE_NEXT_ATTACK':'次番の攻撃準備','DEVELOP_FOLLOWUP':'後続を育成',
    'PROTECT_ATTACKER':'主力を保護','IMPROVE_HAND':'必要リソースを確保','DISRUPT_OPPONENT':'相手を妨害',
    'END_TURN_SAFELY':'安全に番を終了'}


@dataclass(frozen=True)
class Goal:
    kind: str
    target: str | None
    condition: str
    prerequisites: dict
    feasibility: str
    value: float
    resources: tuple
    expected_actions: int
    risks: tuple
    alternative: str

    @property
    def key(self): return self.kind+':'+str(self.target)

    def document(self): return asdict(self)


def inverse(e,p):
    current=e.definition(p.stack[-1]); desired=e.desired_attack(p)
    future=e.profile['future'].get(current.id.removeprefix('official:'))
    types=list(e.types(p)); colors=Counter()
    if desired:
        for color in desired.typed_cost:
            if color in ('none','void'): continue
            if color in types: types.remove(color)
            else: colors[color]+=1
    known_evolutions=[c for c,d in e.defs.items() if d.kind=='evolution' and
        (d.evolves_from in {e.definition(x).id for x in p.stack} or current.id in d.alternate_predecessors)]
    legal=e.o['actions']
    return {'evolution_required':bool(future),'desired_definition':'official:'+future if future else current.id,
        'entered_turn':p.entered_turn,'evolved_turn':p.evolved_turn,'current_turn':e.o['turn'],
        'evolution_timing_legal':any(a.kind in ('evolve','rare_candy') and a.target==p.stack[0] for a in legal),
        'known_evolution_cards':known_evolutions,'missing_colors':dict(colors),
        'missing_energy':missing_energy(desired,e.types(p)) if desired else None,
        'attachment_used':e.o['attached_energy'],'active':p==e.active,
        'goods_locked':e.o.get('public_locks',({},{}))[e.player].get('goods_lock_turn')==e.o['turn'],
        'retreat_cost':e.o['retreat_cost'].get(e.active.stack[0]) if e.active else None,
        'needs_benching':p.stack[0] in e.hand,
        'attack_lock':p.attack_lock_turn==e.o['turn'],'conditions':list(p.conditions),
        'ability_enabled':e.o['ability_enabled'].get(p.stack[0],False),
        'known_acquisition':sorted({a.kind for a in legal if any(x in a.kind for x in ('search','draw','patch','flame'))}),
        'known_energy_cards':[c for c in e.hand if e.definition(c).kind=='energy'],
        'known_card_locations':{c:('own_hand' if c in e.hand else 'own_discard' if c in e.own['discard'] else
            'legally_visible_search' if any(a.card==c and 'search' in a.kind for a in legal) else 'public_not_known_obtainable') for c in known_evolutions},
        'legal_acceleration':sorted({a.kind for a in legal if a.kind in ('golden_flame','wonder_patch','akamatsu','energy_switch')})}


def readiness(e,p):
    attack=e.desired_attack(p)
    future=e.profile['future'].get(e.definition(p.stack[-1]).id.removeprefix('official:'))
    needed=missing_energy(attack,e.types(p)) if attack else 4
    return 4*int(not future)+max(0,4-needed)+2*int(p==e.active)+int(bool(usable(e,p)))


def generate(obs,deck):
    e=Heuristic(obs,deck,'deck'); goals=[]; prerequisites={}
    def add(kind,p,value,condition,alternative):
        if p and p.stack[0] not in prerequisites: prerequisites[p.stack[0]]=inverse(e,p)
        pre=prerequisites[p.stack[0]] if p else {}
        danger=apparent_threat(e,p) if p in e.field else 0
        risks=('公開打点で次番きぜつの可能性',) if p in e.field and danger>=e.remaining_hp(p) else ()
        resources=tuple(pre.get('known_energy_cards',()))
        goals.append(Goal(kind,p.stack[0] if p else None,condition,pre,
            'known-legal route to be verified' if kind!='PREPARE_NEXT_ATTACK' else 'next-turn estimate only',
            value,resources,1+int(bool(pre.get('evolution_required')))+(pre.get('missing_energy') or 0)+int(p is not None and p!=e.active),risks,alternative))
    add('WIN_NOW',None,10000,'shared engine finishes with own victory','TAKE_PRIZES')
    add('TAKE_PRIZES',None,110+20*(6-e.own['prize_count']),'public KO or own prize count falls','ATTACK_NOW')
    targets=sorted(e.field,key=lambda p:e.profile['priority'].get(e.definition(p.stack[-1]).id.removeprefix('official:'),0),reverse=True)[:3]
    hand_basics=sorted((c for c in e.hand if e.definition(c).kind=='basic' and
        e.profile['priority'].get(e.definition(c).id.removeprefix('official:'),0)>=40),
        key=lambda c:-e.profile['priority'][e.definition(c).id.removeprefix('official:')])[:2]
    targets+= [Pokemon((c,),entered_turn=obs['turn']) for c in hand_basics]
    for p in targets:
        value=e.profile['priority'].get(e.definition(p.stack[-1]).id.removeprefix('official:'),30)
        add('ATTACK_NOW',p,70+value,'target performs an effective attack this turn','PREPARE_NEXT_ATTACK')
        add('DEVELOP_ATTACKER',p,35+value,'target printed evolution or energy readiness improves','IMPROVE_HAND')
        add('PREPARE_NEXT_ATTACK',p,30+value,'target becomes energy/evolution ready; future legality not guaranteed','DEVELOP_FOLLOWUP')
        if p!=e.active: add('DEVELOP_FOLLOWUP',p,40+value,'ready benched attacker count increases','IMPROVE_HAND')
        if p in e.field and apparent_threat(e,p)>=e.remaining_hp(p): add('PROTECT_ATTACKER',p,100+value,'public lethal threat to target reduced without own KO','DEVELOP_FOLLOWUP')
    add('IMPROVE_HAND',None,45,'frozen auxiliary estimated value of own known hand increases','DEVELOP_ATTACKER')
    add('DISRUPT_OPPONENT',None,75,'public goods lock, damage or opponent field restriction increases','DEVELOP_ATTACKER')
    add('END_TURN_SAFELY',None,1,'end current turn without losing','IMPROVE_HAND')
    return goals


def achieved(goal,root,leaf,deck,events,path):
    actor=root['player']; kind=goal.kind
    if kind=='WIN_NOW': return leaf.get('_winner')==actor
    if kind=='TAKE_PRIZES':
        return leaf['players'][actor]['prize_count']<root['players'][actor]['prize_count']
    if kind=='ATTACK_NOW':
        meaningful=any(e.kind in ('damage','damage_counters') and e.actor==actor and e.value>0 for e in events)
        meaningful|=leaf.get('public_locks',({},{}))[1-actor].get('goods_lock_turn',0)>root.get('public_locks',({},{}))[1-actor].get('goods_lock_turn',0)
        return any(a.kind in ('attack','copy_attack') and a.actor==actor for a in path) and meaningful and leaf.get('_path_attacker')==goal.target
    if kind=='END_TURN_SAFELY': return leaf.get('_turn_ended',False) and leaf.get('_winner')!=1-actor
    if leaf['player']!=actor or leaf.get('_turn_ended'): return False
    before=Heuristic(root,deck,'deck'); after=Heuristic(leaf,deck,'deck')
    old=next((p for p in before.field if p.stack[0]==goal.target),None)
    new=next((p for p in after.field if p.stack[0]==goal.target),None)
    if kind=='IMPROVE_HAND':
        return bool(set(after.hand)-set(before.hand)) and sum(max(0,after.card_value(c)) for c in after.hand)>sum(max(0,before.card_value(c)) for c in before.hand)
    if kind=='DISRUPT_OPPONENT':
        before_lock=root.get('public_locks',({},{}))[1-actor].get('goods_lock_turn',0)
        after_lock=leaf.get('public_locks',({},{}))[1-actor].get('goods_lock_turn',0)
        reduced_hand=leaf['players'][1-actor]['hand_count']<root['players'][1-actor]['hand_count']
        old_active=root['players'][1-actor]['active']; new_active=leaf['players'][1-actor]['active']
        switched=old_active and new_active and old_active.stack[0]!=new_active.stack[0]
        return after_lock>before_lock or (reduced_hand and any(a.kind in ('judge','unfair_stamp','red_card') for a in path)) or (switched and any(a.kind in ('boss','prime') for a in path))
    if not new: return False
    if not old:
        known=goal.target in before.hand and before.definition(goal.target).kind=='basic'
        if kind=='DEVELOP_ATTACKER': return known
        if kind in ('PREPARE_NEXT_ATTACK','DEVELOP_FOLLOWUP'):
            return known and new!=after.active and bool(usable(after,new,next_turn=True)) and not after.profile['future'].get(after.definition(new.stack[-1]).id.removeprefix('official:'))
        return False
    improved=(len(new.stack)>len(old.stack) or
        (after.desired_attack(new) and before.desired_attack(old) and missing_energy(after.desired_attack(new),after.types(new))<missing_energy(before.desired_attack(old),before.types(old))))
    if kind=='DEVELOP_ATTACKER': return bool(improved)
    if kind=='PREPARE_NEXT_ATTACK': return bool(usable(after,new,next_turn=True)) and not before.profile['future'].get(before.definition(new.stack[-1]).id.removeprefix('official:')) and not bool(usable(before,old,next_turn=True))
    if kind=='DEVELOP_FOLLOWUP': return old!=before.active and new!=after.active and bool(improved) and actual_followups(after)>actual_followups(before)
    if kind=='PROTECT_ATTACKER':
        return (old==before.active and new!=after.active and after.active is not None and
            apparent_threat(after,after.active)<after.remaining_hp(after.active)) or (new.damage<old.damage and apparent_threat(after,new)<after.remaining_hp(new))
    return False


def progress(goal,root,leaf,deck):
    if leaf['player']!=root['player'] or leaf.get('_turn_ended'): return 0
    e=Heuristic(leaf,deck,'deck'); old=Heuristic(root,deck,'deck')
    p=next((p for p in e.field if p.stack[0]==goal.target),None)
    q=next((p for p in old.field if p.stack[0]==goal.target),None)
    if p and not q and goal.target in old.hand: return max(0,readiness(e,p)-4)
    return readiness(e,p)-readiness(old,q) if p and q else 0

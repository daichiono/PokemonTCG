"""Each continuation is executable in a sampled world, never an omniscient policy."""
from dataclasses import asdict,replace
from random import Random
from poketcgsim.agents.search.core import Entry,observe,initial_knowledge,tracked_top
from poketcgsim.agents.ablation.policy import choose as choose_B,load
from poketcgsim.agents.policy import choose as choose_A,Heuristic
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.tactical.projection import actual_followups,usable
from poketcgsim.rules.engine import legal_actions
from poketcgsim.replay.snapshot import state_hash

RESPONSES=('s6-heuristic-2','fixed-I2-parent')

def endpoint(root,state,entries,actor,deck,initial,complete):
    obs=agent_observation(replace(state,current=actor),actor,entries)
    obs['known_top']=tracked_top(entries,actor,actor,initial)
    e=Heuristic(obs,deck,'deck')
    return {'complete':complete,'terminal':state.phase=='finished','win':state.phase=='finished' and state.winner==actor,
        'loss':state.phase=='finished' and state.winner is not None and state.winner!=actor,
        'prizes_taken':root['players'][actor]['prize_count']-obs['players'][actor]['prize_count'],
        'prizes_given':root['players'][1-actor]['prize_count']-obs['players'][1-actor]['prize_count'],
        'ready':sum(bool(usable(e,p,next_turn=True)) for p in e.field),'followup_ready':actual_followups(e),
        'field_count':len(e.field),'energy':sum(len(p.attached) for p in e.field)}

def rollout(root,state,first,deck,seed,response,config,budget):
    actor=root['player'];initial=initial_knowledge(root);entries=();path=[];own_turns=set();opponent_actions=0
    aux=load(config.evaluator);start_turn=root['turn']
    for _ in range(config.rollout):
        if state.phase=='finished' or state.turn>start_turn+2:break
        budget.check();obs=observe(state,entries,actor,initial)
        if not path:action=first
        elif state.current==actor:
            action=choose_B(obs,deck,'deck',seed,aux).selected.action
        elif response=='s6-heuristic-2':action=choose_A(obs,'','deck',seed).selected.action
        else:action=choose_B(obs,'','deck',seed,aux).selected.action
        if action not in legal_actions(state):raise ValueError('Multi-turn continuation not legal')
        before=state;state,events=budget.apply(state,action);entries+=(Entry(state,action,events),)
        if action.actor==actor:own_turns.add(before.turn)
        else:opponent_actions+=1
        path.append({'action':asdict(action),'turn':before.turn,'perspective':action.actor,
            'before':state_hash(before),'after':state_hash(state)})
    complete=state.phase=='finished' or state.turn>start_turn+2
    return {'path':path,'result':endpoint(root,state,entries,actor,deck,initial,complete),
        'own_turns':sorted(own_turns),'opponent_actions':opponent_actions,
        'stop':'terminal' if state.phase=='finished' else 'two_own_turns' if complete else 'action_limit',
        'conditional':True,'guaranteed_win':False}

def compare(root,deck,seed,config,budget,actions,report):
    rng=Random(f'j3b:{seed}:{root["player"]}:{root["step"]}')
    samples=[root['_search_sample'](rng.getrandbits(64)) for _ in range(config.samples)]
    results=[[] for _ in actions];report['comparisons']=results
    # Alternate both candidates within each condition. Same starting sample/RNG.
    for i,sample in enumerate(samples):
        for response in RESPONSES:
            pair=[]
            for action in actions:
                line=rollout(root,sample,action,deck,seed,response,config,budget)
                line.update(sample=i,response=response);pair.append(line)
            for target,line in zip(results,pair):target.append(line)
            report['paired_conditions']+=1
    return results

def gate(baseline,alternative,required):
    if len(baseline)!=required or len(alternative)!=required:return False,'incomplete_pairs'
    for b,a in zip(baseline,alternative):
        if (b['sample'],b['response'])!=(a['sample'],a['response']):return False,'unpaired_conditions'
        b,a=b['result'],a['result']
        if not b['complete'] or not a['complete']:return False,'incomplete_horizon'
        if b['win'] and not a['win']:return False,'baseline_sampled_win_protected'
        if a['loss']:return False,'sampled_loss'
        if a['prizes_taken']<b['prizes_taken'] or a['prizes_given']>b['prizes_given']:return False,'worse_prize_exchange'
        if not a['win'] and any(a[k]<b[k] for k in ('ready','followup_ready','field_count','energy')):return False,'readiness_or_resource_loss'
        improved=(a['win'] and not b['win']) or (b['loss'] and not a['loss']) or a['prizes_taken']>b['prizes_taken']
        if not improved:return False,'not_better_in_every_modelled_condition'
    return True,'paired_model_improvement_not_certificate'

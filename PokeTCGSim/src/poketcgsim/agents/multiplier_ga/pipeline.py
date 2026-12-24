"""Checkpointed nine-gene evolution; evaluation and resource supervision injected."""
from pathlib import Path
from copy import deepcopy

from poketcgsim.agents.optimize import write_json, OptimizationPaused
from poketcgsim.agents.training.pipeline import accepted
from poketcgsim.storage.snapshot import content_hash
from .operators import child, select, diversity


def run(plan,directory,evaluate,records,stop=lambda:False,pilot=False,generation_limit=None):
    import json
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    path=directory/'ga-state.json'
    identity=content_hash(plan)
    if path.exists():
        state=json.loads(path.read_text(encoding='utf-8'))
        if state['identity']!=identity: raise ValueError('I2 plan/source/recipe mismatch')
    else:
        initial=plan['initial_population']
        state={'schema':'s11-i2-multiplier-ga-1','identity':identity,'status':'ready',
            'parent':plan['start'],'population':list(initial),'initial_population':list(initial),
            'individuals':deepcopy(plan['initial_individuals']),'generations':[], 'evaluations':{},'cache':{},'formal_adoption':False}
    def save(): write_json(path,state)
    def execute(phase,label,version):
        key=phase+'/'+label
        if stop(): raise OptimizationPaused()
        if key not in state['evaluations']:
            cache=phase+'/'+version
            if cache in state['cache']:
                canonical=state['cache'][cache]
                value=state['evaluations'][canonical]
                state['evaluations'][key]={'version':version,'summary':value['summary'],'alias_of':canonical}
            else:
                value=evaluate(phase,label,version)
                state['evaluations'][key]={'version':version,'summary':value,'source':key}
                state['cache'][cache]=key
            save()
        return key
    def data(key):
        v=state['evaluations'][key]
        return {'records':records(v.get('alias_of',key))}
    try:
        if state['status']=='finished': return state
        state['status']='running'; save()
        if pilot:
            execute('g0-train','parent-0',plan['start'])
            state['status']='pilot_complete'; save(); return state
        completed_before=sum('decision' in g for g in state['generations'])
        for generation in range(plan['generations']):
            if generation<len(state['generations']) and 'decision' in state['generations'][generation]: continue
            if stop() or (generation_limit is not None and generation-completed_before>=generation_limit):
                raise OptimizationPaused()
            if generation==len(state['generations']):
                state['generations'].append({'index':generation,'parent':state['parent'],
                    'population_before':list(state['population']),'children':[],'training':{}})
                save()
            g=state['generations'][generation]
            train=f'g{generation}-train'; validation=f'g{generation}-validation'
            def fitness(v):
                s=state['evaluations'][g['training'][v]]['summary']
                return (-s['incomplete'],s['win_rate'],v)
            for index,version in enumerate(g['population_before']):
                g['training'][version]=execute(train,f'parent-{index}',version)
            ranked_parents=sorted(g['population_before'],key=fitness,reverse=True)
            for index in range(plan['offspring']):
                if index==len(g['children']):
                    individual=child(ranked_parents,generation,index,set(state['individuals']),seed=plan['optimizer_seed'])
                    state['individuals'][individual['version']]=individual
                    g['children'].append(individual['version']); save()
                version=g['children'][index]
                g['training'][version]=execute(train,f'child-{index}',version)
            if any(state['evaluations'][k]['summary']['incomplete'] for k in g['training'].values()):
                raise ValueError('Incomplete training evaluation; selection halted')
            ranked=sorted(g['population_before']+g['children'],key=fitness,reverse=True)
            if 'proposal' not in g:
                g['proposal']=ranked[0]
                g['population_selected'],g['selection']=select(ranked,g['parent'])
                g['pool_diversity']=diversity(ranked)
                save()  # Proposal/population frozen before validation.
            control=execute(validation,'control',g['parent'])
            proposal=execute(validation,'proposal',g['proposal'])
            g['validation_keys']={'control':control,'proposal':proposal}
            g['decision']=accepted(data(proposal),data(control))
            if g['decision']['accepted_for_training']: state['parent']=g['proposal']
            state['population']=list(g['population_selected'])
            g['diversity']=diversity(state['population']); save()
        if 'frozen' not in state:
            state['frozen']={'trained':state['parent'],'start':plan['start'],
                'zero':plan['controls']['zero'],'full':plan['controls']['full'],
                'selection':'validated working parent after all generations; no heldout-based reselection'}
            save()
        freeze_path=directory/'final-freeze.json'
        if freeze_path.exists() and json.loads(freeze_path.read_text(encoding='utf-8'))!=state['frozen']:
            raise ValueError('Independent confirmation freeze mismatch')
        write_json(freeze_path,state['frozen'])
        for role in ('zero','full','start','trained'):
            execute('final',role,state['frozen'][role])
        state['status']='finished'; save()
    except OptimizationPaused:
        state['status']='paused'; save()
    except Exception as exc:
        state['status']='error'; state['error']=str(exc); save(); raise
    return state

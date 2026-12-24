"""S11-E tournament/mixed-crossover/elite semantics on the nine-gene contract."""
from collections import Counter
from itertools import combinations
from math import log2
from random import Random
from statistics import mean

from poketcgsim.agents.ablation.policy import CODES, GROUPS, load, register, settings
from poketcgsim.agents.evolution.operators import publication_lock

BASE = 's9-8ba8620b63aa239f'
BOUNDS = {k: (150 if k in ('post_energy','copy_route','bomb_sequence') else 100) for k in CODES}
SEED = 913025


def genes(version):
    d = load(version)
    if d['base']['base_version'] != BASE:
        raise ValueError('I2 must retain the frozen working-parent base')
    validate(d['multipliers'])
    return d['multipliers']


def validate(weights):
    if set(weights) != set(CODES) or any(type(v) is not int or not 0 <= v <= BOUNDS[k] or v % 25 for k,v in weights.items()):
        raise ValueError('I2 gene must use its approved range and 25% grid')
    return weights


def publish(weights):
    validate(weights)
    with publication_lock():
        return register(settings(BASE,0,weights))


def distance(a,b):
    x,y=genes(a),genes(b)
    return mean(abs(x[k]-y[k])/BOUNDS[k] for k in CODES)


def diversity(versions):
    distances=[distance(a,b) for a,b in combinations(versions,2)]
    entropy=[]
    if len(versions)>1:
        for k in CODES:
            f=Counter(genes(v)[k] for v in versions)
            entropy.append(-sum((n/len(versions))*log2(n/len(versions)) for n in f.values())/log2(len(versions)))
    return {'unique_genotypes':len(set(versions)), 'minimum_distance':min(distances) if distances else 0,
            'mean_distance':mean(distances) if distances else 0,'mean_entropy':mean(entropy) if entropy else 0}


def cross(left,right,kind,token):
    rng=Random('genes:'+token)
    if kind=='uniform':
        mask={k:rng.randrange(2) for k in sorted(CODES)}
    elif kind=='block':
        mask={}
        for group in sorted(GROUPS):
            donor=rng.randrange(2)
            mask.update({k:donor for k in GROUPS[group]})
    else:
        raise ValueError('Unknown crossover')
    return {k:(left if mask[k]==0 else right)[k] for k in CODES},mask


def child(ranked,generation,index,excluded,seed=SEED,force_mutation=False):
    for attempt in range(256):
        token=f'{seed}:{generation}:{index}:{attempt}'
        rng=Random('parents:'+token)
        def tournament(options):
            return min(rng.sample(options,min(2,len(options))),key=ranked.index)
        first=tournament(ranked); second=None; mask=None
        kind=None; before=dict(genes(first))
        if not force_mutation and len(ranked)>1 and Random('cross:'+token).randrange(100)<75:
            second=tournament([v for v in ranked if v!=first])
            kind=('uniform','block')[(generation*6+index)%2]
            before,mask=cross(genes(first),genes(second),kind,token)
        weights=dict(before)
        rng=Random('mutation:'+token)
        changes=[]
        for k in rng.sample(sorted(CODES),rng.randint(1,3)):
            delta=rng.choice((-50,-25,25,50)); old=weights[k]
            weights[k]=max(0,min(BOUNDS[k],old+delta))
            changes.append({'gene':k,'before':old,'after':weights[k],'attempted_delta':delta})
        if weights==before:
            continue
        version=publish(weights)
        if version in excluded:
            continue
        return {'version':version,'parents':[first] if second is None else [first,second],
            'generation':generation,'index':index,'attempt':attempt,'seed':seed,
            'crossover_kind':kind,'mask':mask,'crossover_genes':before,
            'mutations':changes,'genes':weights}
    raise ValueError('Could not generate distinct bounded offspring')


def select(ranked,anchor,size=6,elites=2,threshold=.05):
    chosen=list(ranked[:elites])
    if anchor not in chosen: chosen.append(anchor)
    relaxed=0
    while len(chosen)<size:
        options=[v for v in ranked if v not in chosen]
        if not options: raise ValueError('Insufficient unique population')
        suitable=[v for v in options if min(distance(v,x) for x in chosen)>=threshold]
        if suitable: chosen.append(suitable[0])
        else:
            chosen.append(max(options,key=lambda v:(min(distance(v,x) for x in chosen),-ranked.index(v))))
            relaxed+=1
    return chosen,{'elites':ranked[:elites],'anchor':anchor,'threshold_relaxations':relaxed,'diversity':diversity(chosen)}

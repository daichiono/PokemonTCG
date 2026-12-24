"""Untrained independent candidate contract; no fitting, active correction or registration."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

from poketcgsim.agents.ablation.policy import load,base_decision
from poketcgsim.agents.versions import choose_version
from poketcgsim.coaching.core import CONDITIONAL_C,restore_observation
from poketcgsim.teaching.records import digest


def feature_preview(observation,deck_id):
    """Existing C factor vectors only. No outcome, label fitting or hidden state."""
    obs=restore_observation(deepcopy(observation))
    settings=load(CONDITIONAL_C)
    base=base_decision(obs,deck_id,'deck',0,settings)
    decision=choose_version(CONDITIONAL_C,obs,deck_id,'deck',0)
    wins=[i for i,c in enumerate(base.candidates) if any(f.code=='win' and f.value>=500 for f in c.factors)]
    safe=[i for i,c in enumerate(base.candidates) if not any(f.code=='risk' and f.value<=-500 for f in c.factors)]
    eligible=wins or safe or list(range(len(base.candidates)))
    vectors=[]
    for index,c in enumerate(decision.candidates):
        values={}
        for f in c.factors:values[f.code]=values.get(f.code,0)+f.value
        vectors.append({'index':index,'action_hash':digest(c.action.__dict__),'base_score':c.score,'factors':values,'safety_eligible':index in eligible})
    return {'schema':'s14c-choice-features-1','base_ai':CONDITIONAL_C,'base_selected_index':decision.selected_index,
            'legal_count':len(vectors),'vectors':vectors,'fitted':False}


def candidate_plan(audit):
    specification={'schema':'s14c-candidate-plan-1','base_ai':CONDITIONAL_C,'status':'untrained',
                   'feature_schema':'s14c-choice-features-1','parameters':None,'inference_enabled':False,
                   'registered_in_live_AI':False,'dataset_signature':audit.summary['dataset_signature'],
                   'data_gate':audit.summary['data_gate'],'partitions':audit.partitions,
                   'safety_contract':['preserve_base_legal_set','preserve_base_win_and_fatal_risk_guards',
                                      'no_hidden_or_post_choice_information','no_inference_without_trained_and_validated_artifact'],
                   'source_sha256':{p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).parent.glob('*.py'))}}
    return {'candidate_id':'s14c-untrained-'+digest(specification).split(':')[-1][:16],**specification}


def choose(*args,**kwargs):
    raise ValueError('S14-Cは未学習の独立候補基盤です。学習済みパラメーターがなく、補正推論・対戦利用はできません')

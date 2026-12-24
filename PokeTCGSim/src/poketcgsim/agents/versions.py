"""Resolve retained AI versions for live play, replay and comparisons."""
from poketcgsim.agents import observation, policy
from poketcgsim.agents.baselines.s6_heuristic_1 import observation as baseline_observation
from poketcgsim.agents.baselines.s6_heuristic_1 import policy as baseline_policy

CURRENT = policy.AI_VERSION
BASELINE = baseline_policy.AI_VERSION
VERSIONS = (CURRENT, BASELINE)


def available_versions():
    from poketcgsim.agents.evaluation import list_versions
    from poketcgsim.agents.search.config import available
    from poketcgsim.agents.tactical.policy import available as tactical_available
    from poketcgsim.agents.ablation.policy import available as ablation_available
    from poketcgsim.agents.planner.config import available as planner_available
    from poketcgsim.agents.selective.config import available as selective_available
    from poketcgsim.agents.deck_planner.config import available as deck_available
    from poketcgsim.agents.multiturn.config import available as multi_available
    from poketcgsim.agents.efficient.config import available as efficient_available
    from poketcgsim.agents.integrated.config import available as integrated_available
    return VERSIONS+list_versions()+available()+tactical_available()+ablation_available()+planner_available()+selective_available()+deck_available()+multi_available()+efficient_available()+integrated_available()


def is_supported(version):
    if isinstance(version,str) and version.startswith('s11j4-'):
        from poketcgsim.agents.integrated.config import load
        try:load(version);return True
        except ValueError:return False
    if isinstance(version,str) and version.startswith('s11jc-'):
        from poketcgsim.agents.efficient.config import load
        try:load(version);return True
        except ValueError:return False
    if isinstance(version,str) and version.startswith('s11j3-'):
        from poketcgsim.agents.multiturn.config import load
        try:load(version);return True
        except ValueError:return False
    if isinstance(version,str) and version.startswith('s11j2-'):
        from poketcgsim.agents.deck_planner.config import load
        try:load(version);return True
        except ValueError:return False
    if isinstance(version,str) and version.startswith('s11jb-'):
        from poketcgsim.agents.selective.config import load
        try:load(version);return True
        except ValueError:return False
    if version in VERSIONS:
        return True
    if isinstance(version, str) and version.startswith('s11j-'):
        from poketcgsim.agents.planner.config import load
        try:
            load(version)
            return True
        except ValueError:
            return False
    if isinstance(version, str) and version.startswith('s11i-'):
        from poketcgsim.agents.ablation.policy import load
        try:
            load(version)
            return True
        except ValueError:
            return False
    if isinstance(version, str) and version.startswith('s11h-'):
        from poketcgsim.agents.tactical.policy import load
        try:
            load(version)
            return True
        except ValueError:
            return False
    if isinstance(version, str) and version.startswith('s10-'):
        from poketcgsim.agents.search.config import load
        try:
            load(version)
            return True
        except ValueError:
            return False
    from poketcgsim.agents.evaluation import VERSION_NAME, cached_parameters
    if not isinstance(version, str) or not VERSION_NAME.fullmatch(version):
        return False
    try:
        cached_parameters(version)
        return True
    except ValueError:
        return False


def version_for_policy(strategy):
    return BASELINE if strategy == 'baseline' else strategy if strategy not in policy.POLICIES and is_supported(strategy) else CURRENT


def observe_version(version, state, actor, history):
    if isinstance(version,str) and version.startswith('s11j4-') and is_supported(version):
        from poketcgsim.agents.integrated.adapter import observe_integrated
        return observe_integrated(state,actor,history)
    if isinstance(version,str) and version.startswith('s11jc-') and is_supported(version):
        from poketcgsim.agents.efficient.adapter import observe_efficient
        return observe_efficient(state,actor,history)
    if isinstance(version,str) and version.startswith('s11j3-') and is_supported(version):
        from poketcgsim.agents.multiturn.adapter import observe_multiturn
        return observe_multiturn(state,actor,history)
    if isinstance(version,str) and version.startswith('s11j2-') and is_supported(version):
        from poketcgsim.agents.deck_planner.adapter import observe_deck_planner
        return observe_deck_planner(state,actor,history)
    if isinstance(version,str) and version.startswith('s11jb-') and is_supported(version):
        from poketcgsim.agents.selective.adapter import observe_selective
        return observe_selective(state,actor,history)
    if isinstance(version, str) and version.startswith('s11j-') and is_supported(version):
        from poketcgsim.agents.planner.adapter import observe_planner
        return observe_planner(state, actor, history)
    if isinstance(version, str) and version.startswith('s10-') and is_supported(version):
        from poketcgsim.agents.search.adapter import observe_search
        return observe_search(state, actor, history)
    if version == BASELINE:
        return baseline_observation.agent_observation(state, actor, history)
    if version == CURRENT or is_supported(version):
        return observation.agent_observation(state, actor, history)
    raise ValueError('未対応のAIバージョンです')


def choose_version(version, observation_data, deck_id, strategy, seed):
    if isinstance(version,str) and version.startswith('s11j4-'):
        from poketcgsim.agents.integrated.config import load
        from poketcgsim.agents.integrated.policy import choose
        return choose(observation_data,deck_id,seed,load(version))
    if isinstance(version,str) and version.startswith('s11jc-'):
        from poketcgsim.agents.efficient.config import load
        from poketcgsim.agents.efficient.policy import choose
        return choose(observation_data,deck_id,seed,load(version))
    if isinstance(version,str) and version.startswith('s11j3-'):
        from poketcgsim.agents.multiturn.config import load
        from poketcgsim.agents.multiturn.policy import choose
        return choose(observation_data,deck_id,seed,load(version))
    if isinstance(version,str) and version.startswith('s11j2-'):
        from poketcgsim.agents.deck_planner.config import load
        from poketcgsim.agents.deck_planner.policy import choose
        return choose(observation_data,deck_id,seed,load(version))
    if isinstance(version,str) and version.startswith('s11jb-'):
        from poketcgsim.agents.selective.config import load
        from poketcgsim.agents.selective.policy import choose
        return choose(observation_data,deck_id,seed,load(version))
    if isinstance(version, str) and version.startswith('s11j-'):
        from poketcgsim.agents.planner.config import load
        from poketcgsim.agents.planner.policy import choose
        return choose(observation_data, deck_id, seed, load(version))
    if isinstance(version, str) and version.startswith('s11i-'):
        from poketcgsim.agents.ablation.policy import choose, load
        return choose(observation_data, deck_id, strategy, seed, load(version))
    if isinstance(version, str) and version.startswith('s11h-'):
        from poketcgsim.agents.tactical.policy import choose, load
        return choose(observation_data, deck_id, strategy, seed, load(version))
    if isinstance(version, str) and version.startswith('s10-'):
        from poketcgsim.agents.search.config import load
        from poketcgsim.agents.search.policy import choose
        return choose(observation_data, deck_id, seed, load(version))
    if version == BASELINE:
        old_strategy = 'deck' if strategy == 'baseline' else strategy
        return policy.decision_from_document(baseline_policy.choose(observation_data, deck_id, old_strategy, seed).document())
    if version == CURRENT and strategy != 'baseline':
        return policy.choose(observation_data, deck_id, strategy, seed)
    if version not in VERSIONS and is_supported(version):
        from poketcgsim.agents.evaluation import cached_parameters, choose_weighted
        return choose_weighted(observation_data, deck_id, strategy, seed, cached_parameters(version))
    raise ValueError('AIバージョンと戦術が一致しません')

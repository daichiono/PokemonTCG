"""Resolve retained AI versions for live play, replay and comparisons."""
from poketcgsim.agents import observation, policy
from poketcgsim.agents.baselines.s6_heuristic_1 import observation as baseline_observation
from poketcgsim.agents.baselines.s6_heuristic_1 import policy as baseline_policy

CURRENT = policy.AI_VERSION
BASELINE = baseline_policy.AI_VERSION
VERSIONS = (CURRENT, BASELINE)


def available_versions():
    from poketcgsim.agents.evaluation import list_versions
    return VERSIONS+list_versions()


def is_supported(version):
    if version in VERSIONS:
        return True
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
    if version == BASELINE:
        return baseline_observation.agent_observation(state, actor, history)
    if version == CURRENT or is_supported(version):
        return observation.agent_observation(state, actor, history)
    raise ValueError('未対応のAIバージョンです')


def choose_version(version, observation_data, deck_id, strategy, seed):
    if version == BASELINE:
        old_strategy = 'deck' if strategy == 'baseline' else strategy
        return policy.decision_from_document(baseline_policy.choose(observation_data, deck_id, old_strategy, seed).document())
    if version == CURRENT and strategy != 'baseline':
        return policy.choose(observation_data, deck_id, strategy, seed)
    if version not in VERSIONS and is_supported(version):
        from poketcgsim.agents.evaluation import cached_parameters, choose_weighted
        return choose_weighted(observation_data, deck_id, strategy, seed, cached_parameters(version))
    raise ValueError('AIバージョンと戦術が一致しません')

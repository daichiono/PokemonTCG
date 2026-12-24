"""Trusted boundary: raw live state is used only by the S7 sampler."""
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.sampling import public_known_hand, sample_decision_state


def observe_search(state, actor, entries):
    observation = agent_observation(state, actor, entries)
    observation['known_opponent_hand'] = public_known_hand(entries, 1-actor)
    def sample(seed):
        # Read the updated observation, including incremental headless knowledge.
        return sample_decision_state(state, observation, seed)
    observation['_search_sample'] = sample
    observation['_search_report'] = {}
    return observation

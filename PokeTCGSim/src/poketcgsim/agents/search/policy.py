"""Search dispatch and legal deterministic fallback; reports stay local."""
from dataclasses import dataclass, field, replace
from random import Random
from time import perf_counter

from poketcgsim.agents.policy import Decision, Evaluation, Factor
from poketcgsim.agents.search.core import Budget, Exhausted, heuristic
from poketcgsim.agents.sampling import supported_phase


@dataclass(frozen=True)
class SearchDecision(Decision):
    search: dict = field(default_factory=dict, compare=False)

    def __post_init__(self):
        from copy import deepcopy
        object.__setattr__(self, 'search', deepcopy(self.search))

    def document(self):
        return {**super().document(), 'search': self.search}


def from_document(document):
    from poketcgsim.agents.policy import decision_from_document
    decision = decision_from_document(document)
    return SearchDecision(decision.selected_index, decision.candidates, document['search'])


def choose(root, deck, seed, config):
    config.validate()
    saved = root.get('_search_replay')
    if saved:
        transitions = saved.get('transitions')
        if type(transitions) is not int or not 0 <= transitions <= config.steps:
            raise ValueError('保存探索予算が不正です')
        config = replace(config, milliseconds=0, steps=max(1, transitions))
        if config.mode in ('ismcts', 'hybrid') and saved.get('mode') == 'ismcts':
            config = replace(config, iterations=max(1, saved.get('iterations', 0)))
    budget = Budget(config)
    fallback = heuristic(root, deck, config, seed)
    report = root.get('_search_report', {})
    report.clear()
    mode = config.mode
    if mode == 'hybrid':
        # Tactical attacks, switches and sacrifices merit opponent-response search.
        critical = any(a.kind in ('attack', 'copy_attack', 'bomb', 'boss', 'prime') for a in root['actions'])
        mode = 'ismcts' if critical else 'beam' if len(root['actions']) > 3 else 'heuristic'
    report.update(mode=mode, transitions=0, fallback=True, candidates=[])
    if saved and saved['transitions'] == 0:
        return SearchDecision(fallback.selected_index, fallback.candidates, saved)
    if not supported_phase(root['phase']) or len(root['actions']) == 1 or mode == 'heuristic':
        report.update(stop='trivial_or_unsupported', seconds=perf_counter()-budget.started)
        return SearchDecision(fallback.selected_index, fallback.candidates, report)
    from poketcgsim.agents.search import beam, ismcts
    rng = Random(f's10:{seed}:{root["player"]}:{root["step"]}')
    try:
        results = (beam if mode == 'beam' else ismcts).search(root, deck, config, seed, budget, rng, report)
    except Exhausted:
        results = {}
    selected = fallback.selected_index
    candidates = list(fallback.candidates)
    if results:
        # Unvisited actions retain heuristic ordering only as fallback. Scores
        # use the existing retained Decision schema for replay interoperability.
        best_action = max(results, key=lambda a: (results[a]['value'], results[a]['visits']))
        selected = root['actions'].index(best_action)
        candidates = [Evaluation(c.action, c.factors+(Factor('search', round(10000*results[c.action]['value'])-c.score),))
                      if c.action in results else Evaluation(c.action, c.factors+(Factor('search', -1-c.score),)) for c in candidates]
        report['fallback'] = False
        report['candidates'] = [{'index': root['actions'].index(a), **r} for a, r in results.items()]
    report.update(transitions=budget.transitions, stop=budget.stop or 'budget_complete', seconds=perf_counter()-budget.started)
    return SearchDecision(selected, tuple(candidates), report)

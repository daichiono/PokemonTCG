"""Portable local problem records containing a replay and its comparison."""
from dataclasses import asdict
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from poketcgsim.agents.analysis import inspect_decision
from poketcgsim.agents.counterfactual import summarize_pairs
from poketcgsim.replay.history import ReplayHistory
from poketcgsim.storage.snapshot import unique_pairs, DEFAULT_SCHEMAS


SCHEMA = 's7-problem-1'
DIRECTORY = DEFAULT_SCHEMAS.parents[1]/'PokeTCGSim/data/problem_scenarios'


def list_problems(directory=DIRECTORY):
    records = []
    for path in sorted(Path(directory).glob('*.ptcgscenario.json')):
        try:
            with path.open(encoding='utf-8') as file:
                doc = json.load(file, object_pairs_hook=unique_pairs)
            if doc.get('schema_version') != SCHEMA:
                raise ValueError('形式不一致')
            records.append({'path': path, 'category': doc['category'], 'reason': doc['reason'], 'step': doc['step_before'], 'seed': doc['seed'], 'ai_version': doc['ai_version']})
        except (OSError, ValueError, KeyError, TypeError):
            records.append({'path': path, 'category': 'invalid', 'reason': '読み込めない記録', 'step': None, 'seed': None, 'ai_version': None})
    return records


def save_problem(path, history, position, category, reason, comparison=None):
    context = inspect_decision(history, position)
    state = history.path[position-1].state
    if comparison and (comparison['position'] != position or comparison['source_state_hash'] != history.path[position-1].hash):
        raise ValueError('比較結果が問題局面と一致しません')
    document = {'schema_version': SCHEMA, 'private_information': True, 'category': category, 'reason': reason,
                'branch_id': history.branch_id, 'position': position, 'step_before': state.step, 'seed': state.seed,
                'ai_version': history.ai_version, 'decks': history.decks, 'state_hash': history.path[position-1].hash,
                'original_action': asdict(context['decision'].selected.action), 'comparison': comparison,
                'replay': history.document()}
    path = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            json.dump(document, file, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def load_problem(path, cancelled=None):
    with Path(path).open(encoding='utf-8') as file:
        document = json.load(file, object_pairs_hook=unique_pairs)
    if document.get('schema_version') != SCHEMA or document.get('private_information') is not True:
        raise ValueError('問題局面形式が不正です')
    history = ReplayHistory.from_document(document['replay'], cancelled)
    history.switch(document['branch_id'])
    context = inspect_decision(history, document['position'])
    before = history.path[document['position']-1]
    if (document['state_hash'] != before.hash or document['seed'] != before.state.seed or
            document['step_before'] != before.state.step or document['ai_version'] != history.ai_version or
            document['decks'] != list(history.decks) or
            document['original_action'] != json.loads(json.dumps(asdict(context['decision'].selected.action)))):
        raise ValueError('問題局面の記録がリプレイと一致しません')
    comparison = document.get('comparison')
    if comparison:
        index = comparison['alternative_index']
        decision = context['decision']
        if (comparison['position'] != document['position'] or comparison['source_state_hash'] != before.hash or
                not isinstance(index, int) or not 0 <= index < len(decision.candidates) or index == decision.selected_index or
                comparison['original_action'] != document['original_action'] or
                comparison['alternative_action'] != json.loads(json.dumps(asdict(decision.candidates[index].action))) or
                comparison['actor'] != context['actor'] or comparison['ai_version'] != history.ai_version or
                comparison['summary'] != summarize_pairs(comparison['pairs'], context['actor'])):
            raise ValueError('問題局面の比較結果が一致しません')
    history.seek(document['position'])
    return document, history

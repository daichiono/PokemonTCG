"""Local decision-boundary history. Branches share immutable prefix snapshots."""
from dataclasses import dataclass, asdict, replace
import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from poketcgsim.domain.game import Action, Event, GameState
from poketcgsim.replay.snapshot import save_state, load_state, state_hash
from poketcgsim.rules.engine import apply_action, RULESET, REVISION
from poketcgsim.simulation.official_match import available_definitions
from poketcgsim.storage.snapshot import content_hash, unique_pairs
from poketcgsim.agents.policy import POLICIES, Decision, decision_from_document
from poketcgsim.agents.versions import BASELINE, is_supported, version_for_policy, observe_version, choose_version

SCHEMA_VERSION = 's7-replay-1'
ENGINE_VERSION = '0.1.0-s7'
COMPATIBLE_VERSIONS = ((SCHEMA_VERSION, ENGINE_VERSION), ('s6-replay-1', '0.1.0-s6'), ('s5-replay-1', '0.1.0-s5'))
PRIVATE_WARNING = 'このリプレイには両者の山札順・手札・サイドなどの非公開情報が含まれます。個人利用のローカル保存用です。'
PUBLIC_EVENTS = frozenset(('damage', 'recoil', 'damage_counters', 'coin', 'knockout', 'draw', 'shuffle', 'reveal',
                           'attach', 'move_energy', 'move_damage_counters', 'discard', 'cost', 'transform', 'game_over'))


def effect_revision():
    package = Path(__file__).resolve().parents[1]
    paths = sorted((package / 'effects').glob('*.py')) + [package / 'rules/engine.py', package / 'domain/game.py']
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode('utf-8'))
        digest.update(path.read_bytes())
    return digest.hexdigest()


CARD_EFFECT_REVISION = effect_revision()


@dataclass(frozen=True)
class Entry:
    snapshot_id: str
    state: GameState
    hash: str
    action: Action | None = None
    events: tuple[Event, ...] = ()
    operator: str = 'human'
    decision: Decision | None = None
    intervention: bool = False


@dataclass(frozen=True)
class Branch:
    branch_id: str
    label: str
    parent_branch_id: str | None
    fork_step: int
    snapshots: tuple[str, ...]


class ReplayCompatibilityError(ValueError):
    def __init__(self, document):
        super().__init__('リプレイの形式・エンジン・効果版が現在の版と一致しません。再実行はできません。')
        self.public_lines = archive_public_lines(document)


class ReplayCancelled(ValueError):
    pass


def check_cancel(cancelled):
    if cancelled and cancelled():
        raise ReplayCancelled('リプレイ処理をキャンセルしました')


def archive_public_lines(document):
    """Best-effort version-independent log, never display card identifiers."""
    snapshots = document.get('snapshots', {})
    if not isinstance(snapshots, dict):
        return ()
    result = []
    branches = document.get('branches', [])
    if not isinstance(branches, list):
        return ()
    for index, branch in enumerate(branches, 1):
        if not isinstance(branch, dict) or not isinstance(branch.get('snapshots'), list):
            continue
        result.append(f'分岐 {index}')
        for position, identifier in enumerate(branch['snapshots']):
            if not isinstance(identifier, str):
                continue
            node = snapshots.get(identifier)
            if not isinstance(node, dict):
                continue
            action = node.get('action')
            if isinstance(action, dict) and action.get('actor') in (0, 1):
                # Action kinds are normally public. In an incompatible file only
                # allow simple identifiers, never arbitrary strings/card IDs.
                kind = action.get('kind')
                if isinstance(kind, str) and kind.isascii() and kind.replace('_', '').isalpha():
                    result.append(f'{position:03} P{action["actor"]+1} {kind}')
            events = node.get('events', [])
            if isinstance(events, list):
                for event in events[1:]:
                    if isinstance(event, dict) and isinstance(event.get('kind'), str) and event['kind'] in PUBLIC_EVENTS:
                        result.append(f'    {event["kind"]} {event.get("value", 0) if type(event.get("value")) is int else ""}')
    return tuple(result)


def printing_hash(state, owner):
    return content_hash([i.definition_id for i in state.instances if i.owner == owner])


class ReplayHistory:
    def __init__(self, initial, decks, ai_config=None, ai_version=None):
        self.decks = tuple(dict(deck) for deck in decks)
        self.ai_config = ai_config
        self.ai_version = (ai_version or version_for_policy(ai_config['policy'])) if ai_config else None
        self.full_info_seen = False
        self.nodes = {'initial': Entry('initial', initial, state_hash(initial))}
        self.branches = {'main': Branch('main', '本線', None, initial.step, ('initial',))}
        self.branch_id = 'main'
        self.position = 0

    @property
    def branch(self):
        return self.branches[self.branch_id]

    @property
    def path(self):
        return tuple(self.nodes[key] for key in self.branch.snapshots)

    @property
    def current(self):
        return self.nodes[self.branch.snapshots[self.position]]

    def seek(self, position):
        if type(position) is not int or not 0 <= position < len(self.branch.snapshots):
            raise ValueError('指定されたステップが見つかりません')
        self.position = position
        return self.current.state

    def switch(self, branch_id):
        if branch_id not in self.branches:
            raise ValueError('指定された分岐が見つかりません')
        self.branch_id = branch_id
        self.position = min(self.position, len(self.branch.snapshots)-1)
        return self.current.state

    def fork(self):
        parent = self.branch
        identifier = uuid4().hex
        number = max((int(b.label.split()[-1]) for b in self.branches.values() if b.parent_branch_id), default=0)+1
        self.branches[identifier] = Branch(identifier, f'分岐 {number}', parent.branch_id,
                                           self.current.state.step, parent.snapshots[:self.position+1])
        self.branch_id = identifier
        return identifier

    def delete(self, branch_id):
        branch = self.branches.get(branch_id)
        if not branch or branch.parent_branch_id is None:
            raise ValueError('本線は削除できません')
        if any(b.parent_branch_id == branch_id for b in self.branches.values()):
            raise ValueError('子分岐を先に削除してください')
        if self.branch_id == branch_id:
            self.branch_id = branch.parent_branch_id
            self.position = next(i for i, entry in enumerate(self.path) if entry.state.step == branch.fork_step)
        del self.branches[branch_id]
        remaining = {key for b in self.branches.values() for key in b.snapshots}
        self.nodes = {key: entry for key, entry in self.nodes.items() if key in remaining}
        return self.current.state

    def record(self, before, completed, decision=None, intervention=False):
        if before != self.current.state:
            raise ValueError('リプレイの現在位置と対戦状態が一致しません')
        if not completed:
            return
        if decision is not None and (len(completed) != 1 or decision.selected.action != completed[0][1]):
            raise ValueError('AIの採用手と行動が一致しません')
        operator = 'ai' if decision is not None else 'human'
        if intervention and (decision is not None or not self.ai_config or self.ai_config['controllers'] != ('ai', 'ai') or self.branch_id == 'main'):
            raise ValueError('介入はAI観戦の子分岐で実行してください')
        following = self.path[self.position+1:self.position+1+len(completed)]
        if len(following) == len(completed) and all((entry.state, entry.action, entry.events) == recorded
                                                   and entry.operator == operator and entry.decision == decision and entry.intervention == intervention
                                                   for entry, recorded in zip(following, completed)):
            self.position += len(completed)
            return
        # Check every boundary before modifying the tree.
        previous = before
        entries = []
        for state, action, events in completed:
            if state.step != previous.step+1 or action.actor != previous.current:
                raise ValueError('対戦履歴のステップが連続していません')
            identifier = uuid4().hex
            entries.append(Entry(identifier, state, state_hash(state), action, tuple(events), operator, decision, intervention))
            previous = state
        if self.position < len(self.branch.snapshots)-1:
            self.fork()
        for entry in entries:
            self.nodes[entry.snapshot_id] = entry
        self.branches[self.branch_id] = replace(self.branch, snapshots=self.branch.snapshots+tuple(e.snapshot_id for e in entries))
        self.position += len(entries)

    def document(self, cancelled=None):
        initial = self.nodes['initial'].state
        snapshots = {}
        for identifier, entry in self.nodes.items():
            check_cancel(cancelled)
            snapshots[identifier] = {'snapshot_id': identifier, 'state': json.loads(save_state(entry.state)),
                                     'action': {**asdict(entry.action), 'action_id': identifier, 'operator': entry.operator, 'intervention': entry.intervention} if entry.action else None,
                                     'decision': entry.decision.document() if entry.decision else None,
                                     'events': [{**asdict(event), 'event_id': f'{identifier}:{seq}', 'action_id': identifier,
                                                 'sequence': seq, 'visibility': 'public_summary' if event.kind in PUBLIC_EVENTS else 'private'}
                                                for seq, event in enumerate(entry.events)]}
        branches = []
        for branch in self.branches.values():
            endpoint = self.nodes[branch.snapshots[-1]].state
            branches.append({**asdict(branch), 'result': {'finished': endpoint.phase == 'finished', 'winner': endpoint.winner, 'reason': endpoint.reason}})
        return {'schema_version': SCHEMA_VERSION, 'engine_version': ENGINE_VERSION, 'ruleset_id': RULESET,
                'ruleset_revision': REVISION, 'card_effect_revision': CARD_EFFECT_REVISION, 'decks': self.decks,
                'ai_version': self.ai_version, 'ai_config': self.ai_config, 'seed': initial.seed, 'initial_snapshot_id': 'initial',
                'full_info_seen': self.full_info_seen,
                'private_information': True, 'snapshots': snapshots, 'branches': branches,
                'current_branch_id': self.branch_id, 'position': self.position}

    def save(self, path, cancelled=None):
        path = Path(path)
        temporary = None
        try:
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, suffix='.tmp', delete=False) as file:
                temporary = Path(file.name)
                json.dump(self.document(cancelled), file, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
                file.flush()
                os.fsync(file.fileno())
            check_cancel(cancelled)
            os.replace(temporary, path)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()

    @classmethod
    def load(cls, path, cancelled=None):
        check_cancel(cancelled)
        with Path(path).open(encoding='utf-8') as file:
            document = json.load(file, object_pairs_hook=unique_pairs)
        return cls.from_document(document, cancelled)

    @classmethod
    def from_document(cls, document, cancelled=None):
        check_cancel(cancelled)
        if not isinstance(document, dict):
            raise ValueError('リプレイのJSON形式が不正です')
        version = (document.get('schema_version'), document.get('engine_version'))
        actual = tuple(document.get(k) for k in ('ruleset_id', 'ruleset_revision', 'card_effect_revision'))
        if version not in COMPATIBLE_VERSIONS or actual != (RULESET, REVISION, CARD_EFFECT_REVISION) or (document.get('ai_version') is not None and not is_supported(document.get('ai_version'))):
            raise ReplayCompatibilityError(document)
        try:
            return cls._restore(document, cancelled)
        except (KeyError, TypeError, AttributeError, IndexError, StopIteration) as exc:
            raise ValueError('リプレイの記録形式が不正です') from exc

    @classmethod
    def _restore(cls, document, cancelled=None):
        nodes = {}
        for identifier, record in document['snapshots'].items():
            check_cancel(cancelled)
            state = load_state(json.dumps(record['state'], ensure_ascii=False))
            if record['snapshot_id'] != identifier:
                raise ValueError('スナップショット参照が一致しません')
            raw = record['action']
            action = Action(raw['actor'], raw['kind'], raw['target'], raw['card'], tuple(raw['payment'])) if raw else None
            operator = raw['operator'] if raw else 'human'
            intervention = raw.get('intervention', False) if raw else False
            if type(intervention) is not bool or (intervention and document['schema_version'] != SCHEMA_VERSION):
                raise ValueError('介入フラグが不正です')
            parser = decision_from_document
            if (document.get('ai_version') or '').startswith(('s11h-', 's11i-')):
                from poketcgsim.agents.tactical.policy import from_document as parser
            if (document.get('ai_version') or '').startswith('s11j4-'):
                from poketcgsim.agents.integrated.policy import from_document as parser
            elif (document.get('ai_version') or '').startswith('s11jc-'):
                from poketcgsim.agents.efficient.policy import from_document as parser
            elif (document.get('ai_version') or '').startswith('s11j3-'):
                from poketcgsim.agents.multiturn.policy import from_document as parser
            elif (document.get('ai_version') or '').startswith('s11j2-'):
                from poketcgsim.agents.deck_planner.policy import from_document as parser
            elif (document.get('ai_version') or '').startswith('s11jb-'):
                from poketcgsim.agents.selective.policy import from_document as parser
            elif (document.get('ai_version') or '').startswith('s11j-'):
                from poketcgsim.agents.planner.policy import from_document as parser
            decision = parser(record['decision']) if record.get('decision') is not None else None
            if record.get('decision') and 'search' in record['decision']:
                from poketcgsim.agents.search.policy import from_document
                decision = from_document(record['decision'])
            if raw and (raw['action_id'] != identifier or operator not in ('human', 'ai')):
                raise ValueError('行動参照が一致しません')
            if (operator == 'ai') != (decision is not None) or (decision and decision.selected.action != action):
                raise ValueError('AI判断と行動参照が一致しません')
            events = []
            for seq, event in enumerate(record['events']):
                expected_visibility = 'public_summary' if event['kind'] in PUBLIC_EVENTS else 'private'
                if (event['sequence'] != seq or event['action_id'] != identifier or event['event_id'] != f'{identifier}:{seq}'
                        or event['visibility'] != expected_visibility):
                    raise ValueError('イベント順序が一致しません')
                events.append(Event(event['kind'], event['actor'], tuple(event['cards']), event['value']))
            nodes[identifier] = Entry(identifier, state, record['state']['hash'], action, tuple(events), operator, decision, intervention)
        initial = nodes['initial']
        if document['initial_snapshot_id'] != 'initial' or initial.action or initial.events or initial.state.seed != document['seed']:
            raise ValueError('初期状態が一致しません')
        definitions = available_definitions()
        if any(definitions.get(d.id) != d for d in initial.state.definitions):
            raise ValueError('初期カード定義が現行エンジンと一致しません')
        decks = document['decks']
        deck_keys = ('deck_id', 'name', 'version_id', 'version', 'recipe_hash', 'printing_hash')
        if len(decks) != 2 or any(any(not isinstance(deck.get(key), str) for key in deck_keys)
                                  or deck['printing_hash'] != printing_hash(initial.state, owner) for owner, deck in enumerate(decks)):
            raise ValueError('デッキのハッシュが一致しません')
        config = document.get('ai_config')
        if config is not None:
            if document['schema_version'] not in (SCHEMA_VERSION, 's6-replay-1'):
                raise ValueError('旧版リプレイにAI操作主体を指定できません')
            controllers = tuple(config['controllers'])
            if len(controllers) != 2 or any(c not in ('human', 'ai') for c in controllers) or 'ai' not in controllers or config['policy'] not in POLICIES or type(config['seed']) is not int or not is_supported(document.get('ai_version')) or (config['policy'] == 'baseline' and document.get('ai_version') != BASELINE):
                raise ValueError('AI設定が不正です')
            config = {'controllers': controllers, 'policy': config['policy'], 'seed': config['seed']}
        elif document.get('ai_version') is not None:
            raise ValueError('AI設定が不正です')
        controllers = config['controllers'] if config else ('human', 'human')
        if document.get('private_information') is not True or type(document.get('full_info_seen', False)) is not bool:
            raise ValueError('リプレイの操作主体・情報区分が不正です')
        history = cls(initial.state, decks, config, document.get('ai_version'))
        history.full_info_seen = document.get('full_info_seen', False)
        branches = {}
        for record in document['branches']:
            check_cancel(cancelled)
            branch = Branch(record['branch_id'], record['label'], record['parent_branch_id'], record['fork_step'], tuple(record['snapshots']))
            if branch.branch_id in branches or not branch.snapshots or branch.snapshots[0] != 'initial' or len(set(branch.snapshots)) != len(branch.snapshots):
                raise ValueError('分岐の構造が不正です')
            if ((branch.branch_id == 'main' and branch.label != '本線')
                    or (branch.branch_id != 'main' and not re.fullmatch(r'分岐 [1-9][0-9]*', branch.label))):
                raise ValueError('分岐名が不正です')
            if any(b.label == branch.label for b in branches.values()):
                raise ValueError('分岐名が重複しています')
            endpoint = nodes[branch.snapshots[-1]].state
            if record['result'] != {'finished': endpoint.phase == 'finished', 'winner': endpoint.winner, 'reason': endpoint.reason}:
                raise ValueError('分岐の結果が一致しません')
            branches[branch.branch_id] = branch
        root = branches['main']
        if root.parent_branch_id is not None or root.fork_step != initial.state.step:
            raise ValueError('本線が不正です')
        edges = {}
        for branch in branches.values():
            check_cancel(cancelled)
            if branch.branch_id != 'main':
                parent = branches[branch.parent_branch_id]
                offset = branch.fork_step-initial.state.step
                if not 0 <= offset < len(parent.snapshots) or branch.snapshots[:offset+1] != parent.snapshots[:offset+1]:
                    raise ValueError('分岐元の状態が一致しません')
                ancestors = {branch.branch_id}
                while parent.parent_branch_id is not None:
                    if parent.branch_id in ancestors:
                        raise ValueError('分岐元が循環しています')
                    ancestors.add(parent.branch_id)
                    parent = branches[parent.parent_branch_id]
                if parent.branch_id != 'main':
                    raise ValueError('分岐元が不正です')
            for position, (left, right) in enumerate(zip(branch.snapshots, branch.snapshots[1:])):
                check_cancel(cancelled)
                if right in edges and edges[right] != left:
                    raise ValueError('スナップショットの親が一致しません')
                if right not in edges:
                    entry = nodes[right]
                    if entry.action is None:
                        raise ValueError('行動記録がありません')
                    if entry.intervention:
                        if controllers != ('ai', 'ai') or entry.operator != 'human' or branch.branch_id == 'main' or not document.get('full_info_seen'):
                            raise ValueError('介入記録が不正です')
                    elif entry.operator != controllers[entry.action.actor]:
                        raise ValueError('操作主体がAI設定と一致しません')
                    if entry.decision:
                        prefix = tuple(nodes[key] for key in branch.snapshots[:position+1])
                        observation = observe_version(history.ai_version, nodes[left].state, entry.action.actor, prefix)
                        if hasattr(entry.decision,'selective'):
                            observation['_selective_replay']=entry.decision.selective
                        if hasattr(entry.decision,'multiturn'):
                            observation['_multiturn_replay']=entry.decision.multiturn
                        if hasattr(entry.decision,'integration'):
                            observation['_integration_replay']=entry.decision.integration
                        if hasattr(entry.decision, 'planner'):
                            observation['_planner_replay'] = entry.decision.planner
                        if hasattr(entry.decision, 'search'):
                            from poketcgsim.agents.search.config import load as load_search
                            search_config = load_search(history.ai_version)
                            if search_config.milliseconds:
                                report = entry.decision.search
                                iterations = report.get('iterations', 0)
                                if type(iterations) is not int or not 0 <= iterations <= search_config.iterations:
                                    raise ValueError('保存探索回数が不正です')
                                trace = dict(report)
                                if report.get('transitions', 0) and 'iterations' in report:
                                    # Include a possibly interrupted next trial;
                                    # the recorded transition cap will stop it.
                                    trace['iterations'] = min(search_config.iterations, iterations+1)
                                observation['_search_replay'] = trace
                        expected = choose_version(history.ai_version, observation, decks[entry.action.actor]['deck_id'], config['policy'], config['seed'])
                        if expected != entry.decision:
                            raise ValueError('AIの再評価結果が保存判断と一致しません')
                        if hasattr(entry.decision,'selective'):
                            keys=(set(expected.selective)|set(entry.decision.selective))-{'seconds','stop'}
                            if any(expected.selective.get(k)!=entry.decision.selective.get(k) for k in keys):
                                raise ValueError('選択的探索の再検証結果が保存記録と一致しません')
                        if hasattr(entry.decision,'deckplan') and expected.deckplan!=entry.decision.deckplan:
                            raise ValueError('デッキ固有計画の再検証結果が保存記録と一致しません')
                        if hasattr(entry.decision,'multiturn'):
                            keys=(set(expected.multiturn)|set(entry.decision.multiturn))-{'seconds'}
                            if any(expected.multiturn.get(k)!=entry.decision.multiturn.get(k) for k in keys):
                                raise ValueError('複数ターン計画の再検証結果が保存記録と一致しません')
                        if hasattr(entry.decision,'efficiency'):
                            keys=(set(expected.efficiency)|set(entry.decision.efficiency))-{'baseline_seconds'}
                            if any(expected.efficiency.get(k)!=entry.decision.efficiency.get(k) for k in keys):
                                raise ValueError('探索効率診断の再検証結果が保存記録と一致しません')
                        if hasattr(entry.decision,'integration'):
                            keys=(set(expected.integration)|set(entry.decision.integration))-{'seconds'}
                            if any(expected.integration.get(k)!=entry.decision.integration.get(k) for k in keys):
                                raise ValueError('探索統合の再検証結果が保存記録と一致しません')
                        if hasattr(entry.decision, 'planner'):
                            planned = expected.planner
                            if entry.decision.planner.get('failure') == 'time_safety':
                                # A node-capped replay can finish a partial best
                                # path before reaching the saved clock stop.
                                # Canonicalize only replay metadata, never AI
                                # execution or the frozen candidate profile.
                                from poketcgsim.agents.planner.execution import reconsider
                                from poketcgsim.agents.planner.goals import generate
                                planned = dict(planned)
                                for key in ('route_value', 'auxiliary_action_score', 'conditional_from_action',
                                            'model_action_count', 'selected_action', 'missing', 'progress'):
                                    planned.pop(key, None)
                                planned.update(goal_changed=False, plan_changed=False, goal_achieved_in_model=False,
                                               change_reason=reconsider(observation, generate(observation, decks[entry.action.actor]['deck_id']))[1])
                            keys = (set(planned) | set(entry.decision.planner)) - {'seconds', 'stop'}
                            if any(planned.get(k) != entry.decision.planner.get(k) for k in keys):
                                raise ValueError('戦術計画の再検証結果が保存記録と一致しません')
                        if hasattr(entry.decision, 'search'):
                            keys = ('mode', 'transitions', 'fallback', 'candidates', 'iterations')
                            if any(expected.search.get(key) != entry.decision.search.get(key) for key in keys):
                                raise ValueError('探索の再評価結果が保存記録と一致しません')
                    state, events = apply_action(nodes[left].state, entry.action)
                    if state != entry.state or events != entry.events or state_hash(state) != entry.hash:
                        raise ValueError('再実行結果が保存状態・イベントと一致しません')
                    edges[right] = left
        if set(nodes) != {'initial'} | set(edges):
            raise ValueError('スナップショットが分岐から参照されていません')
        history.nodes = nodes
        history.branches = branches
        history.branch_id = document['current_branch_id']
        history.seek(document['position'])
        return history

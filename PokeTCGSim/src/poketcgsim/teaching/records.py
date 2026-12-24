"""S14-A local private archive and explicit observation-only exports."""
from dataclasses import asdict, is_dataclass
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
from time import monotonic
from uuid import uuid4
from types import SimpleNamespace

from poketcgsim.agents.observation import agent_observation, KnownTopTracker
from poketcgsim.domain.game import Action
from poketcgsim.replay.history import CARD_EFFECT_REVISION, ENGINE_VERSION
from poketcgsim.replay.snapshot import save_state, load_state, state_hash
from poketcgsim.rules.engine import RULESET, REVISION, apply_action
from poketcgsim.storage.snapshot import unique_pairs

SCHEMA = 's14a-human-1'
WARNING = '本人手札・許可検索を含むローカル専用記録です。人間の選択は正解を意味しません。自動送信・学習は行いません。'
LABELS = ('observed_human_choice', 'self_review', 'third_party_review', 'corrected', 'exclude')
REASONS = ('unreviewed', 'uncertain', 'misclick', 'alternative_preferred', 'confirmed_choice', 'missing_context')
PHYSICAL_ACTIONS = ('attack','attach','evolve','rare_candy','retreat','bench','end_turn','other')


def plain(value):
    if is_dataclass(value):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(v) for v in value]
    return value


def encoded(value):
    return json.dumps(plain(value), ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return sha256(encoded(value).encode('utf-8')).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def fingerprint():
    package=Path(__file__).resolve().parents[1]
    files=sorted((package/'agents').rglob('*.py'))
    ai_hash=digest([(f.relative_to(package).as_posix(),sha256(f.read_bytes()).hexdigest()) for f in files])
    return {'engine': ENGINE_VERSION, 'ruleset': RULESET, 'rules_revision': REVISION, 'effects': CARD_EFFECT_REVISION,
            'ai_sources':ai_hash,'collector_source':sha256(Path(__file__).read_bytes()).hexdigest()}


def known_top_trace(prefix):
    """Private prefix proof; no future entries, no deck ordering, no full state copies."""
    return [{'action': plain(e.action), 'phase': e.state.phase, 'definition': e.state.definition(e.action.card).id if e.action and e.action.card else None,
             'events': [plain(v) for v in e.events[1:] if v.kind in ('draw','shuffle','discard')]}
            for e in prefix if e.action]


def traced_top(trace, actor):
    tracker=KnownTopTracker(actor)
    for item in trace:
        raw=item['action']
        action=Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']))
        state=SimpleNamespace(phase=item['phase'], definition=lambda card:SimpleNamespace(id=item['definition']))
        events=(None,)+tuple(SimpleNamespace(**e) for e in item['events'])
        tracker.advance(state,action,events)
    return list(tracker.known)


class TeachingStore:
    """Separate SQLite file. All operations are transactions; no existing DB writes."""
    def __init__(self, path):
        self.path = Path(path)
        if not self.path.is_file():
            raise ValueError('教師記録ファイルが見つかりません')
        with self.connect() as db:
            if db.execute('PRAGMA user_version').fetchone()[0] != 1:
                raise ValueError('教師記録の形式版が一致しません')
            row = db.execute('SELECT schema FROM collection').fetchone()
            if row != (SCHEMA,):
                raise ValueError('教師記録の形式版が一致しません')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path.resolve().as_uri()+'?mode=rw', timeout=2, uri=True)
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    @classmethod
    def create(cls, path, metadata):
        path = Path(path)
        if not path.name.endswith('.ptcgteach.sqlite3'):
            raise ValueError('専用拡張子 .ptcgteach.sqlite3 を指定してください')
        # Never replace another DB (including existing teacher collections).
        with path.open('xb'):
            pass
        try:
            with closing(sqlite3.connect(path)) as db:
                with db:
                    db.executescript('''
                    PRAGMA user_version=1;
                    CREATE TABLE collection(schema TEXT NOT NULL, metadata TEXT NOT NULL, consent INTEGER NOT NULL CHECK(consent IN(0,1)));
                    CREATE TABLE decisions(id TEXT PRIMARY KEY, payload TEXT NOT NULL, hash TEXT NOT NULL);
                    CREATE TABLE reviews(seq INTEGER PRIMARY KEY, decision_id TEXT NOT NULL REFERENCES decisions(id), payload TEXT NOT NULL);
                ''')
                    db.execute('INSERT INTO collection VALUES(?,?,1)', (SCHEMA, encoded(metadata)))
            return cls(path)
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def metadata(self):
        with self.connect() as db:
            raw, consent = db.execute('SELECT metadata,consent FROM collection').fetchone()
        return json.loads(raw), bool(consent)

    def summary(self):
        metadata,consent=self.metadata()
        with self.connect() as db:
            count=db.execute('SELECT COUNT(*) FROM decisions').fetchone()[0]
        return {'session_id':metadata['session_id'],'source':metadata['source'],'decisions':count,'consent':consent}

    def append(self, rows):
        with self.connect() as db:
            if not db.execute('SELECT consent FROM collection').fetchone()[0]:
                raise ValueError('収集同意は撤回されています')
            for row in rows:
                db.execute('INSERT INTO decisions VALUES(?,?,?)', (row['decision_id'], encoded(row), digest(row)))

    def rows(self):
        with self.connect() as db:
            result = []
            for identifier, raw, expected in db.execute('SELECT id,payload,hash FROM decisions ORDER BY rowid'):
                row = json.loads(raw, object_pairs_hook=unique_pairs)
                if digest(row) != expected or row['decision_id'] != identifier:
                    raise ValueError('教師記録hashが一致しません')
                result.append(row)
        return result

    def review(self, identifier, label, reason, confidence=None, alternative=None):
        if label not in LABELS or reason not in REASONS or confidence not in (None, 'low', 'medium', 'high'):
            raise ValueError('レビュー区分が不正です')
        row = next((r for r in self.rows() if r['decision_id'] == identifier), None)
        if row is None:
            raise ValueError('判断IDが見つかりません')
        if alternative is not None and (type(alternative) is not int or not 0 <= alternative < len(row['legal_actions'])):
            raise ValueError('代替手は記録時の合法候補番号を指定してください')
        entry = {'label': label, 'reason': reason, 'confidence': confidence, 'alternative_index': alternative, 'at': now()}
        with self.connect() as db:
            db.execute('INSERT INTO reviews(decision_id,payload) VALUES(?,?)', (identifier, encoded(entry)))

    def reviews(self):
        with self.connect() as db:
            return [{'seq': seq, 'decision_id': identifier, **json.loads(raw)}
                    for seq, identifier, raw in db.execute('SELECT seq,decision_id,payload FROM reviews ORDER BY seq')]

    def revoke(self):
        with self.connect() as db:
            db.execute('UPDATE collection SET consent=0')

    def delete(self):
        # Caller must explicitly select this collection. Never touch exports or source replays.
        self.path.unlink()

    def verify(self):
        metadata, consent = self.metadata()
        with self.connect() as db:
            if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)] or db.execute('PRAGMA foreign_key_check').fetchall():
                raise ValueError('教師記録DBの整合性エラー')
        rows = self.rows()
        current_fingerprint=fingerprint()
        verified = quarantined = 0
        for row in rows:
            if row['source'] == 'physical_manual':
                if row['status'] != 'quarantined_missing_context' or row['observation'] is not None or row['legal_actions']:
                    raise ValueError('実カード欠測区分が不正です')
                quarantined += 1
                continue
            if metadata['fingerprint'] != current_fingerprint:
                raise ValueError('エンジン/ルール/効果版が異なるため再実行できません（原本は保持）')
            before = load_state(row['before_private'])
            after = load_state(row['after_private'])
            raw = row['selected_action']
            action = Action(raw['actor'], raw['kind'], raw['target'], raw['card'], tuple(raw['payment']))
            # Known-top derives solely from the prefix at this decision, never future nodes.
            observation = plain(agent_observation(before, action.actor))
            observation['known_top'] = traced_top(row['known_top_trace_private'],action.actor)
            if observation != row['observation'] or observation['actions'] != row['legal_actions'] or plain(action) not in row['legal_actions']:
                raise ValueError('記録時の許可観測/合法候補が一致しません')
            replayed, _ = apply_action(before, action)
            if state_hash(replayed) != state_hash(after) or row['result_hash'] != state_hash(after):
                raise ValueError('選択行動の再実行結果が一致しません')
            if row['application_result'] != {'phase':after.phase,'finished':after.phase=='finished','winner':after.winner,'reason':after.reason}:
                raise ValueError('行動適用結果の区分が一致しません')
            verified += 1
            quarantined += row['status'] != 'observed'
        return {'schema': SCHEMA, 'session_id': metadata['session_id'], 'decisions': len(rows),
                'replayed': verified, 'quarantined': quarantined, 'consent': consent,
                'source': metadata['source'], 'split_group': metadata['split_group'], 'reviews': len(self.reviews())}

    def export(self, output, *, teacher=False, permitted=False):
        metadata, consent = self.metadata()
        if teacher and (not consent or not permitted):
            raise ValueError('本人許可観測版の出力には有効な同意と明示許可が必要です')
        # Public summaries remain readable for incompatible versions, private export requires replay verification.
        if teacher:
            self.verify()
        reviews = self.reviews()
        decisions = []
        for row in self.rows():
            item = {k: row[k] for k in ('decision_id', 'source', 'status', 'actor', 'turn', 'step', 'branch_id', 'snapshot_id', 'parent_snapshot_id', 'branch_parent_id', 'fork_step')}
            item['label'] = 'observed_human_choice'
            item['reviews'] = [r for r in reviews if r['decision_id'] == row['decision_id']]
            item['eligible_for_future_training'] = consent and row['status'] == 'observed' and not any(r['label'] == 'exclude' for r in item['reviews'])
            if teacher:
                item.update({k: row[k] for k in ('observation', 'legal_actions', 'selected_action', 'selected_at', 'thinking_ms', 'timing_scope', 'missing', 'first', 'decks', 'result_hash', 'input_method', 'application_result')})
            else:
                # No card IDs, action arguments, legal candidate counts, private hashes or deck recipes.
                item['action_kind'] = row['selected_action']['kind'] if row['selected_action'] else None
                item['reviews'] = [{k:v for k,v in r.items() if k != 'alternative_index'} for r in item['reviews']]
            decisions.append(item)
        document = {'schema': SCHEMA, 'kind': 'permitted-observation' if teacher else 'public-summary',
                    'session_id': metadata['session_id'], 'match_id': metadata['split_group'], 'split_group': metadata['split_group'],
                    'source': metadata['source'], 'fingerprint': metadata['fingerprint'],
                    'ai_version': metadata['ai_version'],
                    'consent': consent, 'warning': WARNING, 'decisions': decisions}
        atomic_export(output, document, self.path)
        return {'decisions': len(decisions), 'kind': document['kind']}


def atomic_export(path, document, source):
    path = Path(path)
    if path.resolve() == Path(source).resolve() or not path.name.endswith('.ptcgteach.json'):
        raise ValueError('別ファイルの専用拡張子 .ptcgteach.json を指定してください')
    temporary = None
    try:
        with NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(encoded(document)+'\n');stream.flush();os.fsync(stream.fileno())
        # Explicit exports must not silently overwrite previous artifacts.
        if os.name == 'nt':
            os.rename(temporary, path)  # Windows rename is atomic and refuses an existing target.
        else:
            os.link(temporary, path)  # POSIX rename would overwrite an existing target.
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


class HumanRecorder:
    def __init__(self, store, actors):
        self.store, self.actors = store, tuple(actors)
        self.boundary = None
        self.started = None

    @classmethod
    def start(cls, path, history, actors, *, consent=False):
        if consent is not True or not actors or any(type(a) is not int or a not in (0, 1) for a in actors) or len(set(actors)) != len(actors):
            raise ValueError('収集対象本人の明示同意が必要です')
        controllers = history.ai_config['controllers'] if history.ai_config else ('human', 'human')
        if any(controllers[a] != 'human' for a in actors) or history.full_info_seen:
            raise ValueError('全情報閲覧履歴やAI操作側は人間教師収集を開始できません')
        initial = history.nodes['initial'].state
        metadata = {'session_id': uuid4().hex, 'source': 'simulator_human', 'created_at': now(),
                    'actors': list(actors), 'fingerprint': fingerprint(), 'ai_version': history.ai_version,
                    'split_group': digest({'initial': state_hash(initial), 'decks': history.decks}),
                    'decks': plain(history.decks), 'consent_scope': 'local_capture_and_explicit_observation_export'}
        return cls(TeachingStore.create(path, metadata), actors)

    def shown(self, state, *, enabled):
        key = state_hash(state)
        if not enabled:
            self.boundary = self.started = None
        elif key != self.boundary:
            self.boundary, self.started = key, monotonic()

    def submitted(self, state):
        elapsed=int((monotonic()-self.started)*1000) if self.boundary==state_hash(state) and self.started is not None else None
        return now(), elapsed

    @classmethod
    def resume(cls, path, history, *, consent=False):
        store=TeachingStore(path)
        metadata, active=store.metadata()
        controllers=history.ai_config['controllers'] if history.ai_config else ('human','human')
        group=digest({'initial':state_hash(history.nodes['initial'].state),'decks':history.decks})
        if consent is not True or not active or metadata['source']!='simulator_human' or metadata['fingerprint']!=fingerprint() or metadata['split_group']!=group or metadata['ai_version']!=history.ai_version or history.full_info_seen or any(controllers[a]!='human' for a in metadata['actors']):
            raise ValueError('同意・元対戦・操作主体・実行版が一致する記録だけ再開できます')
        store.verify()
        return cls(store,metadata['actors'])

    def record(self, history, before, completed, start_position, *, human, tainted, timing):
        if not human:
            return
        selected_at, elapsed = timing
        rows = []
        prefix = history.path[:start_position+1]
        prior = before
        for offset, (state, action, events) in enumerate(completed):
            entry = history.path[start_position+offset+1]
            if action.actor in self.actors:
                observation = plain(agent_observation(prior, action.actor, prefix))
                row = {'decision_id': uuid4().hex, 'source': 'simulator_human', 'snapshot_id': entry.snapshot_id,
                       'branch_id': history.branch_id, 'parent_snapshot_id': prefix[-1].snapshot_id,
                       'branch_parent_id': history.branch.parent_branch_id, 'fork_step': history.branch.fork_step,
                       'actor': action.actor, 'turn': prior.turn, 'step': prior.step, 'first': prior.first, 'input_method':'live_simulator',
                       'decks': plain(history.decks), 'observation': observation, 'legal_actions': observation['actions'],
                       'selected_action': plain(action), 'selected_at': selected_at,
                       'thinking_ms': elapsed if offset == 0 else None,
                       'timing_scope': 'display_to_submit_including_idle' if offset == 0 and elapsed is not None else 'unmeasured_batch_boundary',
                       'status': 'quarantined_full_information' if tainted else 'observed',
                       'missing': ['individual_thinking_time'] if offset or elapsed is None else [],
                       'known_top_trace_private': known_top_trace(prefix),
                       'application_result': {'phase': state.phase, 'finished': state.phase=='finished', 'winner': state.winner, 'reason': state.reason},
                       'before_private': save_state(prior), 'after_private': save_state(state), 'result_hash': state_hash(state)}
                rows.append(row)
            prefix = prefix+(entry,)
            prior = state
        self.store.append(rows)
        self.boundary = self.started = None


def create_physical_missing(path, *, consent=False, actor=0, turn=None, first=None, action_kind=None):
    """Minimal manual physical log. Never fabricate candidates or reconstruct hidden cards."""
    if consent is not True or type(actor) is not int or actor not in (0, 1) or (turn is not None and (type(turn) is not int or turn < 0)) or first not in (None, 0, 1) or action_kind not in (None,)+PHYSICAL_ACTIONS:
        raise ValueError('明示同意と手番/先後の正しい指定が必要です')
    session = uuid4().hex
    metadata = {'session_id': session, 'source': 'physical_manual', 'created_at': now(), 'actors': [actor],
                'fingerprint': fingerprint(), 'ai_version': None, 'split_group': session,
                'decks': [None, None], 'consent_scope': 'local_missing_context_only'}
    store = TeachingStore.create(path, metadata)
    store.append([{'decision_id': uuid4().hex, 'source': 'physical_manual', 'status': 'quarantined_missing_context',
                   'actor': actor, 'turn': turn, 'step': None, 'first': first, 'branch_id': None,
                   'snapshot_id': None, 'parent_snapshot_id': None, 'branch_parent_id': None, 'fork_step': None,
                   'decks': [None, None], 'observation': None, 'legal_actions': [], 'selected_action': {'actor':actor,'kind':action_kind} if action_kind else None,
                   'input_method':'retrospective_structured_manual',
                   'selected_at': None, 'thinking_ms': None, 'timing_scope': 'retrospective_unmeasured',
                   'missing': ['observation', 'legal_actions', 'selected_action_detail', 'recipe_versions', 'reconstruction'],
                   'application_result': None, 'result_hash': None}])
    return store

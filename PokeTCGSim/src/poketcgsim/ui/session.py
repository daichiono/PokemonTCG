"""Hot-seat game controller. The UI receives only the active player's observation."""
from dataclasses import replace
from functools import lru_cache
import json
import sqlite3
from poketcgsim.rules.engine import observe, apply_action, retreat_cost, legal_actions
from poketcgsim.simulation.official_match import start_official_match
from poketcgsim.effects.continuous import maximum_hp, field_cards
from poketcgsim.replay.history import ReplayHistory, printing_hash
from poketcgsim.agents.policy import POLICIES, AI_STEP_LIMIT
from poketcgsim.agents.versions import BASELINE, VERSIONS, is_supported, version_for_policy, observe_version, choose_version
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS


@lru_cache(maxsize=1)
def _card_names():
    data = json.loads((DEFAULT_SCHEMAS.parent / 'rules/official-card-metadata.json').read_text(encoding='utf-8'))
    return {f'official:{c["official_id"]}': c['name'] for c in data['cards']}


def public_card_name(state, card):
    printing = state.definition(card).id
    return _card_names().get(printing, printing)


def public_pokemon_name(state, target):
    for owner, board in enumerate(state.players):
        for location, pokemon in [('バトル場', board.active), *((f'ベンチ{n}', p) for n, p in enumerate(board.bench, 1))]:
            if pokemon and target in pokemon.stack:
                return f'P{owner+1} {location} {public_card_name(state, pokemon.stack[-1])}'
    return ''

ACTION_NAMES = {
    "setup_active": "最初のバトルポケモンを出す", "bench": "ベンチに出す",
    "setup_done": "準備完了", "end_turn": "番を終わる", "attach": "エネルギー手貼り",
    "evolve": "進化", "retreat": "にげる", "attack": "ワザ", "prize": "サイドを取る",
    "promote": "バトル場へ出す", "bonus": "追加ドロー枚数", "switch": "ポケモンいれかえ",
    "boss": "ボスの指令", "hammer": "クラッシュハンマー", "hammer_target": "エネルギーを選択",
    "stretcher": "夜のタンカ", "ultra_ball": "ハイパーボール", "ultra_search": "ポケモン検索",
    "poke_pad": "ポケパッド", "pokepad": "ポケパッド", "pokepad_search": "ポケモン検索",
    "poffin": "なかよしポフィン", "poffin_search": "ベンチに出すカード選択", "cyan": "シアノ",
    "cyan_search": "ポケモンex検索", "judge": "ジャッジマン", "lillie": "リーリエの決心",
    "stadium_play": "スタジアムを出す", "academy": "夜のアカデミー", "surfing_beach": "なみのりビーチ",
    "energy_switch": "エネルギーつけかえ", "rare_candy": "ふしぎなアメ", "prime": "プライムキャッチャー",
    "prime_switch": "自分のバトル場を入れ替える", "cipher": "暗号マニアの解読", "cipher_search": "山札上に置くカード",
    "lantern": "ぼうけんのランタン", "lantern_search": "基本エネルギー検索", "akamatsu": "アカマツ",
    "akamatsu_search": "基本エネルギー検索", "akamatsu_attach": "エネルギーをつける",
    "gilly": "ギリー", "gilly_search": "サポート/スタジアム検索", "hikari": "ヒカリ", "hikari_search": "進化段階別検索", "touko": "トウコ", "touko_search": "進化/エネルギー検索",
    "wonder_patch": "ワンダーパッチ", "red_card": "スペシャルレッドカード",
    "attach_tool": "ポケモンのどうぐをつける", "acerola": "アセロラのいたずら", "karate": "からておうの稽古",
    "korrina": "コルニの本気", "gypso": "ジプソ", "mei": "メイのはげまし", "unfair_stamp": "アンフェアスタンプ",
    "gypso_energy": "トラッシュからエネルギー選択", "mei_energy": "トラッシュからエネルギー選択",
    "scouting_orders": "ていさつしれい", "scouting_choice": "山札上から選択", "hadou_seeker": "ハドウシーカー",
    "hadou_choice": "サポート検索", "roar_accept": "はしゃのほうこうを使う", "roar_decline": "使わない",
    "roar_choice": "基本エネルギーを選択", "mighty_accept": "マイティチェンジを使う", "mighty_decline": "使わない",
    "mighty_choice": "イルカマンexを選択", "runaway_draw": "にげあしドロー", "runaway_promote": "バトル場へ出す",
    "meowth_accept": "おくのてキャッチを使う", "meowth_decline": "使わない", "meowth_choice": "サポート検索",
    "fez_draw": "さかてにとる", "adrena_brain": "アドレナブレイン", "errand_dash": "おつかいダッシュ",
    "excite_dive": "エキサイトダイブ", "golden_flame": "こんじきのほのお",
    "bomb": "カースドボム", "bomb_prize": "サイドを取る", "bomb_promote": "バトル場へ出す",
    "phantom_counters": "ダメカンを1個のせる", "jet_bench": "ベンチ対象を選択",
    "cruel_target": "クルーエルアロー対象", "copy_attack": "コピーするワザ", "inspiration_choice": "コピーするワザ",
    "attack_search": "ポケモンを検索", "attack_recover": "トラッシュから選択",
    "attack_switch": "入れ替え対象", "optional_attack_switch": "入れ替え対象", "return_self_promote": "バトル場へ出す",
    "revive_duskull": "ヨマワルを選択", "volt_move": "エネルギーをつけ替える", "talon_search": "カード検索",
    "voltage_choice": "追加効果", "metallic_choice": "追加効果", "opponent_switch": "バトル場へ出す",
    "trifrost_targets": "ダメージ対象", "telepath_search": "超たねポケモンを選択",
}
PHASE_NAMES = {"setup_active": "初期配置", "setup_bench": "初期ベンチ配置", "bonus": "マリガン追加ドロー",
               "main": "行動選択", "prize": "サイド選択", "promote": "バトル場補充", "finished": "対戦終了"}

BATCH_PHASES = frozenset(("poffin_search", "cyan_search", "cipher_search", "lantern_search", "akamatsu_search",
                         "hikari_search", "touko_search", "gilly_search", "telepath_search", "talon_search", "revive_duskull",
                         "gypso_energy", "mei_energy", "trifrost_targets", "phantom_counters"))


def is_payment_batch(action):
    return action.kind in ('golden_flame', 'ultra_ball') or (action.kind == 'retreat' and len(action.payment) > 1)


class ManualMatch:
    def __init__(self, snapshot, decks, seed, first=0, controllers=('human', 'human'), policy='deck', ai_seed=None):
        if len(controllers) != 2 or any(c not in ('human', 'ai') for c in controllers) or (policy not in POLICIES and not is_supported(policy)):
            raise ValueError('対戦モードまたはAI戦術が不正です')
        self._state = start_official_match(snapshot, *decks, seed=seed, first=first)
        self.deck_names = tuple(snapshot.deck(d).short_name for d in decks)
        self.deck_records = tuple({'deck_id': deck.deck_id, 'name': deck.short_name, 'version_id': deck.version_id,
                                   'version': deck.version, 'recipe_hash': deck.recipe_hash,
                                   'printing_hash': printing_hash(self._state, owner)}
                                  for owner, deck in enumerate(snapshot.deck(d) for d in decks))
        self._player = None
        self._generation = 0
        self.replay_mode = False
        self.controllers = tuple(controllers)
        self.policy = policy
        self.ai_seed = seed+1000003 if ai_seed is None else ai_seed
        if type(self.ai_seed) is not int:
            raise ValueError('AI seedは整数を指定してください')
        self.full_info = False
        self.intervention_actor = None
        self._reset_history()

    def _reset_history(self):
        self.teacher_recorder = None
        self.teacher_error = None
        self.last_teacher_path = None
        strategy = self.policy if self.policy in POLICIES else 'deck'
        config = {'controllers': self.controllers, 'policy': strategy, 'seed': self.ai_seed} if 'ai' in self.controllers else None
        self.history = ReplayHistory(self._state, self.deck_records, config, version_for_policy(self.policy))

    @classmethod
    def from_replay(cls, path, cancelled=None):
        history = ReplayHistory.load(path, cancelled)
        return cls.from_history(history)

    @classmethod
    def from_history(cls, history):
        session = cls.__new__(cls)
        session.history = history
        session._state = history.current.state
        session.deck_records = history.decks
        session.deck_names = tuple(deck['name'] for deck in history.decks)
        session._player = None
        session._generation = 0
        session.replay_mode = True
        config = history.ai_config or {'controllers': ('human', 'human'), 'policy': 'deck', 'seed': session._state.seed+1000003}
        session.controllers = config['controllers']
        session.policy = history.ai_version if history.ai_version and history.ai_version not in VERSIONS else 'baseline' if history.ai_version == BASELINE and config['policy'] == 'deck' else config['policy']
        session.ai_seed = config['seed']
        session.full_info = False
        session.intervention_actor = None
        session.teacher_recorder = None
        session.teacher_error = None
        session.last_teacher_path = None
        return session

    def start_teaching(self, path, actors, *, consent=False):
        from poketcgsim.teaching.records import HumanRecorder
        self._require_unassisted()
        if self.teacher_recorder is not None or self.replay_mode:
            raise ValueError('収集を停止し、対戦再開後に開始してください')
        self.teacher_recorder = HumanRecorder.start(path, self.history, actors, consent=consent)
        self.last_teacher_path = self.teacher_recorder.store.path
        self.teacher_error = None

    def stop_teaching(self):
        self.teacher_recorder = None

    def resume_teaching(self, path, *, consent=False):
        from poketcgsim.teaching.records import HumanRecorder
        self._require_unassisted()
        if self.teacher_recorder is not None or self.replay_mode:
            raise ValueError('収集を停止し、対戦再開後に開始してください')
        self.teacher_recorder = HumanRecorder.resume(path, self.history, consent=consent)
        self.last_teacher_path = self.teacher_recorder.store.path
        self.teacher_error = None

    def _require_unassisted(self):
        from poketcgsim.coaching.service import exposed, group_for_history
        if exposed(group_for_history(self.history)):
            raise ValueError('Coaching支援を要求した対戦・分岐は未支援の教師記録へ収集できません。新しい対戦を使用してください')

    def coaching_actor(self):
        if self.replay_mode or self.spectator or self.full_info or self.history.full_info_seen or self.needs_handoff:
            raise ValueError('本人の手札を閲覧できる対戦画面でのみ振り返れます。引継ぎ/公開リプレイ/全情報観戦は対象外です')
        actor=self.controllers.index('human') if self.practice else self._player
        if actor is None or self.controllers[actor]!='human':raise ValueError('本人の手番の引継ぎを確認してください')
        return actor

    def coaching_positions(self):
        actor=self.coaching_actor()
        return [(i,entry.state.step,entry.action.kind) for i,entry in enumerate(self.history.path[:self.history.position+1])
                if i and entry.action and entry.action.actor==actor and entry.operator=='human' and not entry.intervention]

    def prepare_coaching(self, position):
        from poketcgsim.coaching.service import history_context,mark_exposed
        context=history_context(self.history,position,self.coaching_actor())
        # Persist exposure before any feedback; conservative even if evaluation later fails.
        mark_exposed(context['split_group'],context['actor'],context['decision_ref'])
        if self.teacher_recorder:
            self.stop_teaching()
            self.teacher_error='Coaching支援を要求したため教師収集を停止しました。支援後の選択を未支援データへ混ぜません。'
        return context

    def save_replay(self, path, cancelled=None):
        self.history.save(path, cancelled)

    def _enter_replay(self, state):
        if self.intervention_actor is not None:
            self.controllers = self.history.ai_config['controllers']
            self.intervention_actor = None
        self._state = state
        self._player = None
        self.replay_mode = True
        self._generation += 1

    def seek(self, position):
        self._enter_replay(self.history.seek(position))

    def switch_branch(self, branch_id):
        self._enter_replay(self.history.switch(branch_id))

    def fork(self):
        self.history.fork()
        self._enter_replay(self.history.current.state)

    def delete_branch(self, branch_id):
        self._enter_replay(self.history.delete(branch_id))

    def resume(self):
        self.replay_mode = False
        self._player = None
        self._generation += 1

    def intervene(self):
        if not self.spectator or self._state.phase == 'finished':
            raise ValueError('AI観戦の実行可能な判断境界を選択してください')
        self.history.fork()
        actor = self.current
        self.intervention_actor = actor
        self.controllers = tuple('human' if i == actor else 'ai' for i in (0, 1))
        self.full_info = False
        self.history.full_info_seen = True
        self.resume()

    def return_to_ai(self):
        if self.intervention_actor is None:
            raise ValueError('人間介入中ではありません')
        self.controllers = self.history.ai_config['controllers']
        self.intervention_actor = None
        self.full_info = False
        self.resume()

    @property
    def spectator(self):
        return self.controllers == ('ai', 'ai')

    @property
    def practice(self):
        return 'ai' in self.controllers and not self.spectator

    @property
    def ai_turn(self):
        return self.controllers[self.current] == 'ai' and not self.replay_mode and self._state.phase != 'finished'

    @property
    def can_ai_step(self):
        return self.ai_turn and self._state.step < AI_STEP_LIMIT

    def set_full_info(self, enabled):
        if enabled and not self.spectator:
            raise ValueError('全情報表示はAI対AIの観戦でのみ利用できます')
        self.full_info = bool(enabled)
        if self.full_info:
            self.history.full_info_seen = True

    def ai_step(self):
        if not self.can_ai_step:
            raise ValueError('AIの行動が可能な状態ではありません')
        observation = observe_version(self.history.ai_version, self._state, self.current, self.history.path[:self.history.position+1])
        decision = choose_version(self.history.ai_version, observation, self.deck_records[self.current]['deck_id'], self.history.ai_config['policy'], self.ai_seed)
        return self._commit_actions((decision.selected.action,), decision)

    def decision_context(self):
        if not self.spectator or not self.full_info or not self.history.current.decision or not self.history.position:
            return None
        before = self.history.path[self.history.position-1].state
        return observe_version(self.history.ai_version, before, self.history.current.action.actor, self.history.path[:self.history.position])

    def turn_position(self, direction):
        path = self.history.path
        turn = self._state.turn
        if direction > 0:
            return next((i for i, entry in enumerate(path) if entry.state.turn > turn), self.history.position)
        previous = [entry.state.turn for entry in path[:self.history.position] if entry.state.turn < turn]
        if not previous:
            return 0
        previous_turn = max(previous)
        return next(i for i, entry in enumerate(path) if entry.state.turn == previous_turn)

    def timeline(self):
        path = self.history.path
        return {'position': self.history.position, 'branch_id': self.history.branch_id,
                'branches': tuple({'id': b.branch_id, 'label': b.label, 'parent': b.parent_branch_id,
                                   'fork_step': b.fork_step, 'length': len(b.snapshots)} for b in self.history.branches.values()),
                'steps': tuple({'step': e.state.step, 'turn': e.state.turn, 'label': '\n'.join(self._public_lines(e, path[i-1].state if i else None))} for i, e in enumerate(path)),
                'replay': self.replay_mode}

    @property
    def current(self):
        return self._state.current

    @property
    def needs_handoff(self):
        return not self.replay_mode and self.controllers == ('human', 'human') and self._player != self.current

    def acknowledge(self):
        if not self.replay_mode:
            self._player = self.current

    def view(self):
        state = self._state
        if self.teacher_recorder:
            self.teacher_recorder.shown(state, enabled=not self.needs_handoff and not self.replay_mode
                                       and not self.ai_turn and not self.full_info and state.phase != 'finished')
        if self.needs_handoff:
            return {"handoff": True, "current": self.current, "generation": self._generation,
                    "phase": state.phase, "turn_owner": state.resume_player if state.resume_player is not None else state.current}
        viewer = self.controllers.index('human') if self.practice else self._player if self._player is not None else self.current
        result = observe(state, viewer)
        public_only = self.replay_mode or self.spectator
        full_info = self.spectator and self.full_info
        if full_info:
            # Explicit spectator display only. The agent adapter never receives this view.
            result['players'] = tuple({**board, 'hand': actual.hand, 'deck': actual.deck, 'prizes': actual.prizes,
                                       'active': actual.active, 'bench': actual.bench}
                                      for board, actual in zip(result['players'], state.players))
            result['visible_definitions'] = {i.id: state.definition(i.id) for i in state.instances}
            result['actions'] = ()
        elif public_only:
            # Replays use only public zones. The original actor can explicitly
            # resume and acknowledge handoff to make a private decision.
            visible = {c for c in (state.stadium, state.stadium_partner) if c}
            boards = []
            for board in result['players']:
                board = {**board, 'hand': None}
                if state.phase.startswith('setup'):
                    board.update(active=None, bench=())
                visible.update(board['discard']+board['lost'])
                for pokemon in ((board['active'],) if board['active'] else ()) + board['bench']:
                    visible.update(field_cards(pokemon))
                boards.append(board)
            result.update(players=tuple(boards), actions=(), visible_definitions={k: v for k, v in result['visible_definitions'].items() if k in visible})
        if self.ai_turn:
            result['actions'] = ()
        history_path = self.history.path
        result.update({"handoff": False, "viewer": viewer, "generation": self._generation,
                       "step": state.step, "reason": state.reason,
                       "turn_owner": state.resume_player if state.resume_player is not None else state.current,
                       "replay": self.replay_mode,
                       "spectator": self.spectator, "practice": self.practice, "ai_turn": self.ai_turn,
                       "full_info": full_info, "full_info_seen": self.history.full_info_seen,
                       "ai_limited": self.ai_turn and not self.can_ai_step,
                       "controllers": self.controllers,
                       "ai_decision": self.history.current.decision if full_info else None,
                       "logs": tuple(line for i, entry in enumerate(history_path[:self.history.position+1]) for line in self._public_lines(entry, history_path[i-1].state if i else None))[-60:]})
        setup = state.phase.startswith('setup') and not full_info
        result["max_hp"] = {p.stack[0]: state.definition(p.stack[-1]).hp if setup else maximum_hp(state, p) for b in result["players"]
                            for p in ((b["active"],) if b["active"] else ()) + b["bench"]}
        result["retreat_cost"] = {p.stack[0]: state.definition(p.stack[-1]).retreat if setup else retreat_cost(state, owner, p) for owner, b in enumerate(result["players"])
                                  for p in ((b["active"],) if b["active"] else ()) + b["bench"]}
        # A copied attack is selected from a public discarded Pokemon.
        result["copy_definition"] = result["visible_definitions"].get(state.ability_source) if not self.replay_mode and state.phase == "inspiration_choice" else None
        return result

    def submit(self, index, generation):
        if self.replay_mode or self.ai_turn or self.needs_handoff or generation != self._generation:
            raise ValueError("表示が切り替わりました")
        view = self.view()
        options = view["actions"]
        if type(index) is not int or not 0 <= index < len(options):
            raise ValueError("合法手を選択してください")
        return self._commit_actions((options[index],))

    def _batch_plan(self, generation, selected, payment_action=None):
        if self.replay_mode or self.ai_turn or self.needs_handoff or generation != self._generation:
            raise ValueError("表示が切り替わりました")
        state = self._state
        legal = legal_actions(state)
        if payment_action is not None:
            if not is_payment_batch(payment_action) or payment_action not in legal:
                raise ValueError("合法手を選択してください")
            group = tuple(a for a in legal if (a.kind, a.card, a.target) ==
                          (payment_action.kind, payment_action.card, payment_action.target))
            cards = dict.fromkeys(card for action in group for card in action.payment)
            singles = tuple(replace(payment_action, payment=(card,)) for card in cards)
            if any(a not in singles for a in selected) or len(set(selected)) != len(selected):
                raise ValueError("選択できないカードです")
            payment = {a.payment[0] for a in selected}
            compatible = tuple(a for a in group if payment <= set(a.payment))
            if selected and not compatible:
                raise ValueError("選択枚数を確認してください")
            choices = tuple(a for a in singles if a not in selected and any(set(a.payment) <= set(b.payment) for b in compatible))
            final = next((a for a in compatible if set(a.payment) == payment), None)
            return choices, (final,) if final else None

        phase, player = state.phase, state.current
        if phase not in BATCH_PHASES:
            raise ValueError("この行動は一括選択の対象外です")
        for action in selected:
            if state.phase != phase or state.current != player or action not in legal_actions(state) or not (action.card or action.target):
                raise ValueError("選択できない対象です")
            state, _ = apply_action(state, action)
        if state.phase != phase or state.current != player:
            return (), tuple(selected)
        options = legal_actions(state)
        stop = next((a for a in options if not (a.card or a.target or a.payment)), None)
        choices = tuple(a for a in options if a.card or a.target)
        return choices, tuple(selected)+(stop,) if stop else None

    def batch_preview(self, generation, selected=(), payment_action=None):
        choices, plan = self._batch_plan(generation, selected, payment_action)
        return {"choices": choices, "can_commit": plan is not None}

    def submit_batch(self, generation, selected, payment_action=None):
        _, plan = self._batch_plan(generation, selected, payment_action)
        if plan is None:
            raise ValueError("必要な対象をすべて選択してください")
        return self._commit_actions(plan)

    def _commit_actions(self, actions, decision=None):
        state = self._state
        before = state
        start_position = self.history.position
        teacher_timing = self.teacher_recorder.submitted(before) if self.teacher_recorder else None
        if self.teacher_recorder:
            try:self._require_unassisted()
            except (ValueError,OSError,sqlite3.Error):
                self.stop_teaching()
                self.teacher_error='Coaching支援履歴の確認により教師収集を停止しました。この操作は未支援教師データへ記録しません。'
        completed = []
        for action in actions:
            state, events = apply_action(state, action)
            completed.append((state, action, events))
        self.history.record(self._state, completed, decision, intervention=self.intervention_actor is not None and decision is None)
        if self.teacher_recorder:
            try:
                self.teacher_recorder.record(self.history, before, completed, start_position,
                                             human=decision is None, tainted=self.history.full_info_seen, timing=teacher_timing)
            except (ValueError, OSError, sqlite3.Error) as exc:
                # Gameplay remains committed; a failed archive write is visible and collection stops.
                self.teacher_error = f'教師記録の保存失敗：{type(exc).__name__}。収集を停止しました。この操作は記録されていません。'
                self.teacher_recorder = None
        self._state = state
        self._generation += len(completed)
        if self._player != self.current:
            self._player = None
        return self.view()

    @staticmethod
    def _public_lines(entry, before=None):
        # Resolve only public attacks and field targets from the pre-action state.
        if entry.action is None:
            return ('000  対戦開始',)
        action = entry.action
        actor = f'P{action.actor+1}'+(' AI' if entry.operator == 'ai' else ' 介入' if entry.intervention else '')
        lines = [f"{entry.state.step:03}  {actor}  {ACTION_NAMES.get(action.kind, action.kind)}"]
        if before and action.kind in ('attack', 'copy_attack'):
            board = before.players[action.actor]
            pokemon = next((p for p in board.bench if action.payment and p.stack[0] == action.payment[0]), board.active)
            source = before.definition(before.ability_source if action.kind == 'copy_attack' else pokemon.stack[-1])
            attack = ((source.attack,) + source.extra_attacks)[int(action.target or 0)]
            lines[0] += f'：{attack.name}'
            lines.append(f'       {public_pokemon_name(before, board.active.stack[0])}')
            if action.kind == 'copy_attack':
                lines.append(f'       コピー元：{public_card_name(before, before.ability_source)}')
            elif pokemon != board.active:
                lines.append(f'       ワザ参照：{public_pokemon_name(before, pokemon.stack[0])}')
        if before and action.kind in ('energy_switch', 'volt_move'):
            source, energy = action.payment if action.kind == 'energy_switch' else (before.players[action.actor].active.stack[0], action.card)
            lines.extend((f'       移動元：{public_pokemon_name(before, source)}',
                          f'       移動先：{public_pokemon_name(before, action.target)}',
                          f'       {public_card_name(before, energy)}'))
        # The first engine event repeats the action and can contain both the
        # selected card and its target. Only subsequent effect events are detail.
        for event in entry.events[1:]:
            prefix = f'       P{event.actor+1} '
            if event.kind in ("damage", "recoil", "damage_counters", "coin", "knockout"):
                label = {"damage": "ダメージ", "recoil": "反動", "damage_counters": "ダメカン",
                         "coin": "コイン", "knockout": "きぜつ"}[event.kind]
                target = public_pokemon_name(before, event.cards[0]) if before and event.cards else ''
                lines.append(f"{prefix}{label} {event.value if event.kind != 'knockout' else ''} {target}".rstrip())
            elif event.kind in ('draw', 'reveal', 'discard', 'cost'):
                label = {'draw': 'ドロー', 'reveal': '公開', 'discard': 'トラッシュ', 'cost': 'コスト'}[event.kind]
                lines.append(f'{prefix}{label} {len(event.cards)}枚')
            elif event.kind == 'attach':
                count = sum(entry.state.definition(card).kind == 'energy' for card in event.cards)
                lines.append(f'{prefix}エネルギー付属 {count}枚')
            elif event.kind in ('shuffle', 'move_energy', 'move_damage_counters', 'transform', 'game_over'):
                if event.kind == 'move_energy' and action.kind == 'energy_switch' and before:
                    continue
                label = {'shuffle': '山札シャッフル', 'move_energy': 'エネルギー移動', 'move_damage_counters': 'ダメカン移動',
                         'transform': '入れ替え効果', 'game_over': '対戦終了'}[event.kind]
                lines.append(f'{prefix}{label}')
        return tuple(lines)

"""Hot-seat game controller. The UI receives only the active player's observation."""
from poketcgsim.rules.engine import observe, apply_action
from poketcgsim.simulation.official_match import start_official_match
from poketcgsim.effects.continuous import maximum_hp

ACTION_NAMES = {
    "setup_active": "最初のバトルポケモンを出す", "bench": "ベンチに出す",
    "setup_done": "準備完了", "end_turn": "番を終える", "attach": "エネルギー手貼り",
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
    "hikari": "ヒカリ", "hikari_search": "進化段階別検索", "touko": "トウコ", "touko_search": "進化/エネルギー検索",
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


class ManualMatch:
    def __init__(self, snapshot, decks, seed, first=0):
        self._state = start_official_match(snapshot, *decks, seed=seed, first=first)
        self.deck_names = tuple(snapshot.deck(d).short_name for d in decks)
        self._player = None
        self._log = []
        self._generation = 0

    @property
    def current(self):
        return self._state.current

    @property
    def needs_handoff(self):
        return self._player != self.current

    def acknowledge(self):
        self._player = self.current

    def view(self):
        state = self._state
        if self.needs_handoff:
            return {"handoff": True, "current": self.current, "generation": self._generation}
        viewer = self._player if self._player is not None else self.current
        result = observe(state, viewer)
        result.update({"handoff": False, "viewer": viewer, "generation": self._generation,
                       "step": state.step, "reason": state.reason,
                       "logs": tuple(self._log[-60:])})
        result["max_hp"] = {p.stack[0]: maximum_hp(state, p) for b in result["players"]
                            for p in ((b["active"],) if b["active"] else ()) + b["bench"]}
        # A copied attack is selected from a public discarded Pokemon.
        result["copy_definition"] = result["visible_definitions"].get(state.ability_source) if state.phase == "inspiration_choice" else None
        return result

    def submit(self, index, generation):
        if self.needs_handoff or generation != self._generation:
            raise ValueError("表示が切り替わりました")
        view = self.view()
        options = view["actions"]
        if type(index) is not int or not 0 <= index < len(options):
            raise ValueError("合法手を選択してください")
        action = options[index]
        state, events = apply_action(self._state, action)
        self._state = state
        self._generation += 1
        # Never expose event card identities; some engine events contain hidden draws.
        self._log.append(f"{state.step:03}  P{action.actor+1}  {ACTION_NAMES.get(action.kind, action.kind)}")
        for event in events:
            if event.kind in ("damage", "recoil", "damage_counters", "coin", "knockout"):
                label = {"damage": "ダメージ", "recoil": "反動", "damage_counters": "ダメカン",
                         "coin": "コイン", "knockout": "きぜつ"}[event.kind]
                self._log.append(f"       {label} {event.value if event.kind != 'knockout' else ''}")
        if self._player != self.current:
            self._player = None
        return self.view()

"""Native PySide6 manual match board."""
import json
import html
import re
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QUrl, QTimer
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap, QFontDatabase, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFrame, QLabel, QPushButton, QComboBox, QSpinBox, QListWidget, QListWidgetItem,
    QScrollArea, QLineEdit, QPlainTextEdit, QMessageBox, QDialog, QDialogButtonBox, QFileDialog,
    QSplitter, QSlider, QProgressDialog, QCheckBox, QTabWidget)

from poketcgsim.assets.cards import CardImages
from poketcgsim.ui.card_images import LiveCardImages
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.ui.session import ManualMatch, ACTION_NAMES, PHASE_NAMES, BATCH_PHASES, is_payment_batch
from poketcgsim.ui.batch_dialog import BatchDialog
from poketcgsim.replay.history import PRIVATE_WARNING, ReplayCompatibilityError, ReplayCancelled
from poketcgsim.ui.replay_worker import ReplayFileWorker
from poketcgsim.agents.policy import REASON_NAMES
from poketcgsim.agents.tactical.features import NAMES as TACTICAL_NAMES

REASON_NAMES = REASON_NAMES | TACTICAL_NAMES

STYLE = """
QWidget { background:#101a23; color:#e4eced; font-family:'Meiryo UI'; font-size:13px; }
QLabel { background:transparent; }
QFrame#panel { background:#172631; border:1px solid #334957; border-radius:9px; }
QFrame#board { background:#123a39; border:1px solid #3a6660; border-radius:9px; }
QLabel#section { font-size:14px; font-weight:600; color:#c1e5d8; }
QLabel#title { font-size:22px; font-weight:650; color:#f2f7f5; }
QPushButton { background:#283e4b; border:1px solid #526977; border-radius:5px; padding:6px 10px; }
QPushButton:hover { background:#385967; }
QPushButton:disabled { color:#718590; background:#18242d; }
QPushButton#primary { background:#177e70; border:1px solid #5ba597; color:white; font-weight:600; }
QPushButton#primary:disabled { color:#718590; background:#18242d; border:1px solid #425766; }
QPushButton#card { background:#223e45; border:1px solid #729d9a; padding:4px; text-align:center; }
QPushButton#card:hover { border:2px solid #9ae9d0; }
QPushButton#energy_thumbnail { background:#101a23; border:1px solid #729d9a; padding:1px; font-size:10px; }
QPushButton#energy_count { background:#203e42; border:1px solid #729d9a; padding:1px; font-size:11px; }
QListWidget,QPlainTextEdit,QLineEdit,QComboBox,QSpinBox { background:#0e1820; border:1px solid #425766; padding:5px; border-radius:4px; }
QListWidget::item { padding:0px; border-bottom:1px solid #273945; }
QListWidget::item:selected { background:#225e62; color:#e8ffff; }
QScrollArea { border:none; background:transparent; }
QSplitter::handle { background:#243b47; width:4px; }
"""

TYPES = {"water":"水","fire":"炎","electric":"雷","psychic":"超","dark":"悪","steel":"鋼",
         "fighting":"闘","grass":"草","dragon":"竜","none":"無色"}
KINDS = {"basic":"たね","evolution":"進化","energy":"エネルギー","goods":"グッズ",
         "supporter":"サポート","stadium":"スタジアム","tool":"ポケモンのどうぐ"}


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


def panel(name="panel"):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


def heading(text):
    label = QLabel(text)
    label.setObjectName("section")
    return label


def search_report_text(decision):
    report = decision.search
    modes = {'beam': 'Beam Search', 'ismcts': 'ISMCTS', 'heuristic': '既存評価'}
    stops = {'steps': '状態遷移の上限', 'time': '時間上限', 'budget_complete': '設定範囲の探索終了',
             'trivial_or_unsupported': '強制選択・既存評価を使用する局面'}
    lines = [f"方式：{modes.get(report['mode'], report['mode'])}　遷移：{report['transitions']}回　時間：{report['seconds']*1000:.1f}ms",
             f"停止理由：{stops.get(report['stop'], report['stop'])}　既存評価へ復帰：{'はい' if report['fallback'] else 'いいえ'}"]
    if 'iterations' in report:
        lines.append(f"試行：{report['iterations']}　完了：{report['finished']}　勝利：{report['wins']}　引分：{report['draws']}　未完了：{report['incomplete']}")
        lines.append('適応的な仮想展開の勝率・区間は参考値です。独立した対戦評価が必要です。')
    for candidate in report.get('candidates', ()):
        action = decision.candidates[candidate['index']].action
        lines.append(f"候補 {candidate['index']+1}：{ACTION_NAMES.get(action.kind, action.kind)}　葉の評価 {candidate['value']:.3f}（勝率ではありません）　サンプル/訪問 {candidate['visits']}")
        if 'plan' in candidate:
            lines.append('行動列：'+' → '.join(ACTION_NAMES.get(kind, kind) for kind in candidate['plan']))
        if candidate.get('win_rate') is not None:
            interval = candidate['win_interval_95']
            lines.append(f"完了分の推定勝率 {candidate['win_rate']:.1%}　95%参考区間 {interval[0]:.1%}〜{interval[1]:.1%}　完了 {candidate['finished']}")
    return '\n'.join(lines)


class MatchWindow(QMainWindow):
    def __init__(self, snapshot, image_dir=None):
        super().__init__()
        if "Meiryo UI" not in QFontDatabase.families():
            font_file = Path("C:/Windows/Fonts/meiryo.ttc")
            if font_file.is_file():
                QFontDatabase.addApplicationFont(str(font_file))
        self.snapshot = snapshot
        self.images = LiveCardImages(image_dir, self)
        self.images.loaded.connect(self.refresh_card_images)
        self.detail_printing = None
        metadata_path = DEFAULT_SCHEMAS.parent / "rules" / "official-card-metadata.json"
        self.metadata = {f'official:{c["official_id"]}':c for c in json.loads(metadata_path.read_text(encoding="utf8"))["cards"]}
        self.session = None
        self.batch_window = None
        self.comparison_window = None
        self.training_center = None
        self.replay_worker = None
        self.search_worker = None
        self.close_after_search = False
        self.view_state = None
        self.selected_card = None
        self.setWindowTitle("Pokémon TCG Lab — 手動対戦")
        self.resize(1440, 900)
        self.setMinimumSize(1100, 720)
        self.setStyleSheet(STYLE)
        root = QWidget()
        self.setCentralWidget(root)
        self.root = QVBoxLayout(root)
        self.root.setContentsMargins(16, 10, 16, 10)
        top = QHBoxLayout()
        self.root.addLayout(top)
        title = QLabel("Pokémon TCG Lab")
        title.setObjectName("title")
        top.addWidget(title)
        top.addStretch()
        self.status = QLabel("ローカル手動対戦")
        top.addWidget(self.status)
        setup = QHBoxLayout()
        self.root.addLayout(setup)
        self.deck_a, self.deck_b = QComboBox(), QComboBox()
        for d in ROSTER:
            deck = snapshot.deck(d)
            for combo in (self.deck_a, self.deck_b):
                combo.addItem(f"{deck.short_name}  Ver.{deck.version}", d)
        self.deck_b.setCurrentIndex(2)
        self.first = QComboBox()
        self.first.addItem("P1 先攻", 0)
        self.first.addItem("P2 先攻", 1)
        self.seed = QSpinBox()
        self.seed.setRange(0, 2147483647)
        self.seed.setValue(42)
        self.mode = QComboBox()
        for name, controllers in (('手動対戦', ('human', 'human')), ('AI対AI（観戦）', ('ai', 'ai')),
                                  ('人間 P1 vs AI', ('human', 'ai')), ('AI vs 人間 P2', ('ai', 'human'))):
            self.mode.addItem(name, controllers)
        self.ai_policy = QComboBox()
        for name, policy in (('Level 2: デッキ専用AI', 'deck'), ('共通AI', 'common'), ('ランダム', 'random'), ('Level 1: Baseline AI', 'baseline')):
            self.ai_policy.addItem(name, policy)
        from poketcgsim.agents.versions import available_versions, VERSIONS
        for version in available_versions():
            if version not in VERSIONS:
                from poketcgsim.agents.search.config import label, defaults, load
                name = label(version)+(f' ({version[-6:]})' if version not in defaults() else '') if version.startswith('s10-') else version
                if version.startswith('s11h-'):
                    from poketcgsim.agents.tactical.policy import load
                    name = f'S11-H 戦術候補 ({load(version)["base_version"]})'
                if version.startswith('s11i-'):
                    from poketcgsim.agents.ablation.policy import load
                    name = f'S11-I1 倍率設定 ({load(version)["base"]["base_version"]}, {version[-6:]})'
                if version.startswith('s11j-'):
                    name = f'S11-J1 Tactical Planner ({version[-6:]})'
                if version.startswith('s11jb-'):
                    from poketcgsim.agents.selective.config import load as load_selective
                    name = f'S11-J1B 選択的探索 {load_selective(version).mode} ({version[-6:]})'
                if version.startswith('s11j2-'):
                    name=f'S11-J2 デッキ固有計画 ({version[-6:]})'
                if version.startswith('s11j3-'):
                    name=f'S11-J3-B 複数ターン計画 ({version[-6:]})'
                if version.startswith('s11jc-'):
                    name=f'S11-J3-C D1探索効率 ({version[-6:]})'
                if version.startswith('s11j4-'):
                    name=f'S11-J4 F＋探索統合 ({version[-6:]})'
                self.ai_policy.addItem(name, version)
                if version.startswith('s10-'):
                    self.ai_policy.setItemData(self.ai_policy.count()-1, json.dumps(load(version).__dict__, ensure_ascii=False, indent=2), Qt.ToolTipRole)
        self.mode.currentIndexChanged.connect(lambda: self.ai_policy.setEnabled('ai' in self.mode.currentData()))
        self.ai_policy.setEnabled(False)
        setup.addWidget(self.mode)
        setup.addWidget(self.ai_policy)
        for label, widget in (("P1", self.deck_a), ("P2",self.deck_b), ("先攻",self.first), ("seed",self.seed)):
            setup.addWidget(QLabel(label))
            setup.addWidget(widget)
        start = QPushButton("対戦開始")
        start.setObjectName("primary")
        start.clicked.connect(self.start_match)
        setup.addWidget(start)
        images = QPushButton("画像フォルダ")
        images.clicked.connect(self.select_images)
        setup.addWidget(images)
        batch = QPushButton('高速自動対戦')
        batch.clicked.connect(self.open_batch_window)
        setup.addWidget(batch)
        setup.addStretch()
        search_row = QHBoxLayout()
        training = QPushButton('自己対戦学習')
        training.clicked.connect(self.open_training_center)
        search_row.addWidget(training)
        search_settings = QPushButton('探索AIの予算設定')
        search_settings.clicked.connect(self.configure_search)
        search_row.addWidget(search_settings)
        search_row.addWidget(QLabel('Level 3〜5の幅・深さ・サンプル・時間を設定できます。レベル番号は強さを保証しません。'))
        search_row.addStretch()
        comparison = QPushButton('デッキ版比較')
        comparison.clicked.connect(self.open_version_comparison)
        search_row.insertWidget(0, comparison)
        self.root.addLayout(search_row)
        self.handoff = panel()
        notice = QVBoxLayout(self.handoff)
        notice.addStretch()
        self.handoff_text = QLabel("デッキを選んで対戦を開始")
        self.handoff_text.setAlignment(Qt.AlignCenter)
        self.handoff_text.setObjectName("title")
        notice.addWidget(self.handoff_text)
        self.ack = QPushButton("手番を引き継ぐ")
        self.ack.setObjectName("primary")
        self.ack.clicked.connect(self.acknowledge)
        notice.addWidget(self.ack, alignment=Qt.AlignCenter)
        self.ack.setEnabled(False)
        notice.addStretch()
        self.root.addWidget(self.handoff, 1)
        self.body = QSplitter()
        self.root.addWidget(self.body, 1)
        self.body.hide()
        board = panel("board")
        board_scroll = QScrollArea()
        board_scroll.setWidgetResizable(True)
        board_scroll.setWidget(board)
        self.body.addWidget(board_scroll)
        board_layout = QVBoxLayout(board)
        board_layout.setContentsMargins(12, 8, 12, 8)
        board_layout.setSpacing(4)
        self.opponent_line = QLabel()
        board_layout.addWidget(self.opponent_line)
        self.opponent_bench = QHBoxLayout()
        board_layout.addLayout(self.opponent_bench)
        self.opponent_active = QHBoxLayout()
        board_layout.addLayout(self.opponent_active)
        self.stadium = QHBoxLayout()
        board_layout.addLayout(self.stadium)
        self.own_active = QHBoxLayout()
        board_layout.addLayout(self.own_active)
        self.own_bench = QHBoxLayout()
        board_layout.addLayout(self.own_bench)
        self.own_line = QLabel()
        board_layout.addWidget(self.own_line)
        self.hand_title = heading("自分の手札（クリックで詳細）")
        board_layout.addWidget(self.hand_title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedHeight(116)
        self.hand_scroll = scroll
        hand = QWidget()
        self.hand = QHBoxLayout(hand)
        self.hand.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(hand)
        board_layout.addWidget(scroll)
        board_layout.addStretch()
        sidebar = panel()
        self.body.addWidget(sidebar)
        sidebar.setMinimumWidth(330)
        side = QVBoxLayout(sidebar)
        self.side_layout = side
        self.actions_title = heading("合法手")
        side.addWidget(self.actions_title)
        self.replay_help = QLabel('公開行動ログを選択して移動できます。対戦再開後に合法手を選択します。')
        self.replay_help.setWordWrap(True)
        self.replay_help.hide()
        side.addWidget(self.replay_help)
        self.ai_summary = QLabel()
        self.ai_summary.setWordWrap(True)
        self.ai_summary.hide()
        side.addWidget(self.ai_summary)
        self.ai_decision_button = QPushButton('AI判断ログ（候補・評価内訳）')
        self.ai_decision_button.clicked.connect(self.show_ai_decision)
        self.ai_decision_button.hide()
        side.addWidget(self.ai_decision_button)
        self.problem_button = QPushButton('AI対戦分析・問題候補')
        self.problem_button.clicked.connect(self.show_problem_browser)
        self.problem_button.hide()
        side.addWidget(self.problem_button)
        self.intervention_button = QPushButton('人間介入（学習用分岐）')
        self.intervention_button.clicked.connect(self.intervene_or_resume)
        self.intervention_button.hide()
        side.addWidget(self.intervention_button)
        self.branch_compare_button = QPushButton('分岐の対戦結果を比較')
        self.branch_compare_button.clicked.connect(self.show_branch_comparison)
        self.branch_compare_button.hide()
        side.addWidget(self.branch_compare_button)
        self.all_zones_button = QPushButton('両者の手札・山札・サイドを見る')
        self.all_zones_button.clicked.connect(self.show_all_zones)
        self.all_zones_button.hide()
        side.addWidget(self.all_zones_button)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("行動・カード名で絞り込み")
        self.filter.textChanged.connect(self.populate_actions)
        filters = QHBoxLayout()
        filters.addWidget(self.filter, 1)
        self.group = QComboBox()
        self.group.addItems(['すべての行動', '手札', '場・特性', 'ワザ・にげる', 'その他'])
        self.group.currentIndexChanged.connect(self.populate_actions)
        filters.addWidget(self.group)
        side.addLayout(filters)
        self.clear_selection = QPushButton('カード選択を解除')
        self.clear_selection.clicked.connect(self.clear_card_selection)
        side.addWidget(self.clear_selection)
        self.action_list = QListWidget()
        self.action_list.setWordWrap(True)
        self.action_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.action_list.setTextElideMode(Qt.ElideNone)
        self.action_list.itemDoubleClicked.connect(self.commit)
        self.action_list.currentItemChanged.connect(self.preview_action)
        side.addWidget(self.action_list, 3)
        self.execute = QPushButton("選択した行動を実行")
        self.execute.setObjectName("primary")
        self.execute.clicked.connect(self.commit)
        controls = QHBoxLayout()
        controls.addWidget(self.execute, 2)
        self.end_turn = QPushButton('番を終わる')
        self.end_turn.clicked.connect(self.finish_turn)
        controls.addWidget(self.end_turn, 1)
        side.addLayout(controls)
        side.addWidget(heading("カード詳細"))
        self.detail = QPlainTextEdit("盤面のカードを選択してください")
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(70)
        detail_row = QHBoxLayout()
        detail_row.addWidget(self.detail, 1)
        self.detail_image = QLabel()
        self.detail_image.setAlignment(Qt.AlignCenter)
        self.detail_image.setMaximumHeight(138)
        detail_row.addWidget(self.detail_image)
        side.addLayout(detail_row, 2)
        self.detail_image.hide()
        self.zoom = QPushButton("カード画像を拡大")
        self.zoom.setEnabled(False)
        self.zoom.clicked.connect(self.zoom_image)
        side.addWidget(self.zoom)
        self.zoom.hide()
        self.detail_path = None
        self.source = QPushButton("公式カード詳細を開く")
        self.source.setEnabled(False)
        self.source.clicked.connect(self.open_source)
        self.source_url = None
        side.addWidget(self.source)
        side.addWidget(heading("公開行動ログ"))
        self.log = QListWidget()
        self.log.setWordWrap(True)
        self.log.setTextElideMode(Qt.ElideNone)
        self.log.itemClicked.connect(lambda item: self.seek_replay(item.data(Qt.UserRole)))
        self._log_key = None
        side.addWidget(self.log, 1)
        self.body.setSizes([960, 420])
        self.build_replay_controls()

    def build_replay_controls(self):
        self.play_timer = QTimer(self)
        self.play_timer.timeout.connect(self.play_step)
        self.play_target_turn = None
        controls = QHBoxLayout()
        self.root.addLayout(controls)
        self.previous_turn = QPushButton('前Turn')
        self.previous_turn.clicked.connect(lambda: self.seek_replay(self.session.turn_position(-1)))
        self.previous_step = QPushButton('◀ 戻る')
        self.previous_step.clicked.connect(lambda: self.seek_replay(self.session.history.position-1))
        self.play_button = QPushButton('▶ 再生')
        self.play_button.clicked.connect(self.toggle_play)
        self.next_step = QPushButton('進む ▶')
        self.next_step.clicked.connect(self.advance_step)
        self.next_turn = QPushButton('次Turn')
        self.next_turn.clicked.connect(self.advance_turn)
        self.speed = QComboBox()
        for speed in (0.25, 0.5, 1, 2, 4, 8, 16):
            self.speed.addItem(f'{speed:g}倍', speed)
        self.speed.setCurrentIndex(2)
        self.speed.currentIndexChanged.connect(self.update_play_speed)
        self.resume_button = QPushButton('ここから対戦')
        self.resume_button.setObjectName('primary')
        self.resume_button.clicked.connect(self.resume_match)
        for widget in (self.previous_turn, self.previous_step, self.play_button, self.next_step, self.next_turn, self.speed):
            controls.addWidget(widget)
        self.timeline_slider = QSlider(Qt.Horizontal)
        self.timeline_slider.setRange(0, 0)
        self.timeline_slider.valueChanged.connect(self.seek_replay)
        controls.addWidget(self.timeline_slider, 1)
        self.timeline_position = QLabel('Step —')
        controls.addWidget(self.timeline_position)
        controls.addWidget(self.resume_button)
        branches = QHBoxLayout()
        self.root.addLayout(branches)
        branches.addWidget(QLabel('分岐'))
        self.branch_select = QComboBox()
        self.branch_select.currentIndexChanged.connect(self.change_branch)
        branches.addWidget(self.branch_select, 1)
        self.full_info_toggle = QCheckBox('全情報表示（学習用）')
        self.full_info_toggle.toggled.connect(self.change_full_info)
        self.full_info_toggle.hide()
        branches.addWidget(self.full_info_toggle)
        self.fork_button = QPushButton('分岐を作成')
        self.fork_button.clicked.connect(self.create_branch)
        branches.addWidget(self.fork_button)
        self.delete_branch_button = QPushButton('分岐を削除')
        self.delete_branch_button.clicked.connect(self.remove_branch)
        branches.addWidget(self.delete_branch_button)
        self.save_button = QPushButton('リプレイ保存')
        self.save_button.clicked.connect(self.save_replay)
        branches.addWidget(self.save_button)
        self.load_button = QPushButton('リプレイ読込')
        self.load_button.clicked.connect(self.load_replay)
        branches.addWidget(self.load_button)
        self.teaching_button = QPushButton('人間の判断記録')
        self.teaching_button.clicked.connect(self.open_teaching)
        teaching_controls = QHBoxLayout()
        self.root.addLayout(teaching_controls)
        teaching_controls.addWidget(self.teaching_button)
        self.teaching_status = QLabel('教師収集なし')
        self.teaching_status.setWordWrap(True)
        teaching_controls.addWidget(self.teaching_status, 1)
        self.coaching_button = QPushButton('AI Coaching（行動後）')
        self.coaching_button.clicked.connect(self.open_coaching)
        teaching_controls.addWidget(self.coaching_button)
        self.collection_button = QPushButton('収集状況・不足条件')
        self.collection_button.clicked.connect(self.open_collection_support)
        teaching_controls.addWidget(self.collection_button)
        self.collection_end_panel = QFrame()
        end_layout = QHBoxLayout(self.collection_end_panel)
        self.collection_end_text = QLabel()
        self.collection_end_text.setWordWrap(True)
        end_layout.addWidget(self.collection_end_text, 1)
        self.collection_end_save = QPushButton('リプレイを別保存')
        self.collection_end_save.clicked.connect(self.save_replay)
        end_layout.addWidget(self.collection_end_save)
        self.collection_end_check = QPushButton('記録・収集状況を確認')
        self.collection_end_check.clicked.connect(self.open_collection_support)
        end_layout.addWidget(self.collection_end_check)
        self.root.addWidget(self.collection_end_panel)
        self.collection_end_panel.hide()
        self.replay_shortcuts = []
        for key, callback in [('Space', self.toggle_play), ('Left', lambda: self.previous_step.click()), ('Right', lambda: self.next_step.click())]:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(callback)
            self.replay_shortcuts.append(shortcut)
        self.refresh_timeline()

    def open_teaching(self):
        self.stop_play()
        from poketcgsim.ui.teaching_dialog import TeachingDialog
        TeachingDialog(self.session, self).exec()
        if self.session:self.render()

    def open_coaching(self):
        self.stop_play()
        if not self.session:
            QMessageBox.warning(self,'Coaching','先に手動対戦または人間対AI練習を開始してください。')
            return
        from poketcgsim.ui.coaching_dialog import CoachingDialog
        try:CoachingDialog(self.session,self).exec()
        except ValueError as error:QMessageBox.warning(self,'振り返れません',str(error))
        self.render()

    def open_collection_support(self):
        self.stop_play()
        from poketcgsim.ui.collection_support import CollectionSupportDialog
        CollectionSupportDialog(self.session,self).exec()
        if self.session:self.render()

    def refresh_timeline(self):
        self.teaching_status.setText((self.session.teacher_error or
            ('教師記録中（ローカル）' if self.session.teacher_recorder else '教師収集なし')) if self.session else '教師収集なし')
        teacher_path = getattr(self.session,'last_teacher_path',None)
        show_end = bool(self.session and teacher_path and self.session._state.phase=='finished' and not self.session.replay_mode)
        self.collection_end_panel.setVisible(show_end)
        if show_end:
            self.collection_end_text.setText('対戦終了：教師原本は成功した操作ごとに保存されています。停止・欠測は収集状況で確認してください。\n'
                +f'原本：{teacher_path}\n再開用リプレイは別保存です。非公開情報を含むためローカルで保管してください。')
        timeline = self.session.timeline() if self.session else None
        self.branch_select.blockSignals(True)
        self.timeline_slider.blockSignals(True)
        self.branch_select.clear()
        for button in (self.previous_turn, self.previous_step, self.play_button, self.next_step, self.next_turn,
                       self.resume_button, self.fork_button, self.delete_branch_button, self.save_button,
                       self.timeline_slider, self.branch_select, self.speed):
            button.setEnabled(bool(timeline))
        for shortcut in self.replay_shortcuts:
            shortcut.setEnabled(bool(timeline and (timeline['replay'] or self.session.ai_turn)))
        if timeline:
            position = timeline['position']
            last = len(timeline['steps'])-1
            labels = {branch['id']: branch['label'] for branch in timeline['branches']}
            for branch in timeline['branches']:
                label = branch['label'] + (f"  ({labels[branch['parent']]} Step {branch['fork_step']}から)" if branch['parent'] else '')
                self.branch_select.addItem(label, branch['id'])
            self.branch_select.setCurrentIndex(self.branch_select.findData(timeline['branch_id']))
            self.timeline_slider.setRange(0, last)
            self.timeline_slider.setValue(position)
            self.timeline_position.setText(f"Step {timeline['steps'][position]['step']}/{timeline['steps'][-1]['step']}")
            self.previous_step.setEnabled(position > 0)
            self.previous_turn.setEnabled(self.session.turn_position(-1) != position)
            self.next_step.setEnabled(position < last or self.session.can_ai_step)
            self.next_turn.setEnabled(self.session.turn_position(1) != position or self.session.can_ai_step)
            self.play_button.setEnabled(position < last or self.session.can_ai_step or self.play_timer.isActive())
            self.resume_button.setEnabled(timeline['replay'])
            self.resume_button.setText('ここから対戦（分岐可能）' if position < last else '対戦を再開')
            self.delete_branch_button.setEnabled(timeline['branch_id'] != 'main')
            key = (id(self.session), timeline['branch_id'], last)
            if key != self._log_key:
                self.log.clear()
                for i, step in enumerate(timeline['steps']):
                    item = QListWidgetItem(step['label'])
                    item.setData(Qt.UserRole, i)
                    item.setSizeHint(QSize(0, 21*(step['label'].count('\n')+1)+8))
                    self.log.addItem(item)
                self._log_key = key
            self.log.setCurrentRow(position)
            self.log.scrollToItem(self.log.currentItem())
            self.full_info_toggle.blockSignals(True)
            self.full_info_toggle.setVisible(self.session.spectator)
            self.full_info_toggle.setChecked(self.session.full_info)
            self.full_info_toggle.blockSignals(False)
        else:
            self.log.clear()
            self._log_key = None
            self.timeline_slider.setRange(0, 0)
            self.timeline_position.setText('Step —')
            self.full_info_toggle.hide()
        self.branch_select.blockSignals(False)
        self.timeline_slider.blockSignals(False)
        if self.search_worker is not None:
            self.play_button.setEnabled(True)
            self.play_button.setText('■ 探索を停止')
            self.next_step.setEnabled(False)
            self.next_turn.setEnabled(False)

    def stop_play(self):
        self.play_timer.stop()
        if self.search_worker is not None:
            self.search_worker.cancel()
        self.play_target_turn = None
        self.play_button.setText('▶ 再生')

    def update_play_speed(self):
        self.play_timer.setInterval(max(50, int(800/self.speed.currentData())))

    def seek_replay(self, position, from_timer=False):
        if not self.session:
            return
        if not from_timer:
            self.stop_play()
        self.session.seek(position)
        self.render()

    def toggle_play(self):
        if self.search_worker is not None or self.play_timer.isActive():
            self.stop_play()
            self.refresh_timeline()
        elif self.session and self.session.can_ai_step:
            self.start_ai_play()
        elif self.session and self.session.history.position < len(self.session.history.branch.snapshots)-1:
            self.update_play_speed()
            self.play_button.setText('Ⅱ 停止')
            self.play_timer.start()
            self.session.seek(self.session.history.position)
            self.render()

    def start_ai_play(self):
        if self.session and self.session.can_ai_step:
            self.update_play_speed()
            self.play_button.setText('Ⅱ 停止')
            self.play_timer.start()
            self.refresh_timeline()

    def advance_step(self):
        if not self.session:
            return
        if self.session.can_ai_step:
            self.stop_play()
            self.run_ai_step()
        elif self.session.history.position < len(self.session.history.branch.snapshots)-1:
            self.seek_replay(self.session.history.position+1)

    def advance_turn(self):
        if not self.session:
            return
        position = self.session.turn_position(1)
        if self.session.can_ai_step:
            self.play_target_turn = self.session.history.current.state.turn+1
            self.start_ai_play()
        elif position != self.session.history.position:
            self.seek_replay(position)

    def run_ai_step(self):
        if self.session.history.ai_version.startswith(('s10-', 's11j-', 's11jb-', 's11j2-', 's11j3-', 's11jc-', 's11j4-')):
            if self.search_worker is None:
                from poketcgsim.ui.search_worker import SearchWorker
                self.search_worker = SearchWorker(self.session, self)
                self.search_worker.finished.connect(self.finish_search)
                self.search_worker.start()
                self.status.setText('探索中（停止・巻き戻しで結果を破棄できます）')
                self.refresh_timeline()
            return True
        try:
            self.session.ai_step()
            self.render()
        except ValueError as exc:
            self.stop_play()
            QMessageBox.warning(self, 'AI対戦を停止しました', str(exc))
            self.refresh_timeline()
            return False
        return True

    def finish_search(self):
        worker = self.search_worker
        self.search_worker = None
        try:
            if worker.applicable(self.session):
                if worker.error:
                    raise ValueError(str(worker.error))
                self.session._commit_actions((worker.result.selected.action,), worker.result)
                self.render()
                if not self.session.can_ai_step or (self.play_target_turn is not None and self.session._state.turn >= self.play_target_turn):
                    self.stop_play()
            elif self.session is worker.session and self.session._generation == worker.generation:
                self.status.setText('探索を停止しました')
            if not self.play_timer.isActive():
                self.play_button.setText('▶ 再生')
            self.refresh_timeline()
        except ValueError as error:
            self.stop_play()
            QMessageBox.warning(self, 'AI対戦を停止しました', str(error))
        finally:
            worker.deleteLater()
        if self.close_after_search:
            self.close_after_search = False
            self.close()

    def play_step(self):
        if self.search_worker is not None:
            return
        if self.session.can_ai_step:
            success = self.run_ai_step()
            if self.search_worker is not None:
                return
            if not success or not self.session.can_ai_step or (self.play_target_turn is not None and self.session.history.current.state.turn >= self.play_target_turn):
                self.stop_play()
                self.refresh_timeline()
            return
        position = self.session.history.position+1
        if position >= len(self.session.history.branch.snapshots):
            self.stop_play()
            self.refresh_timeline()
            return
        self.seek_replay(position, True)
        if position == len(self.session.history.branch.snapshots)-1:
            self.stop_play()
            self.refresh_timeline()

    def resume_match(self):
        self.stop_play()
        self.session.resume()
        self.render()
        self.start_ai_play()

    def change_full_info(self, enabled):
        if self.session and self.session.spectator:
            self.session.set_full_info(enabled)
            self.render()

    def show_all_zones(self):
        if not self.view_state or not self.view_state.get('full_info'):
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('全情報表示（学習用）')
        layout = QVBoxLayout(dialog)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        for owner, board in enumerate(self.view_state['players']):
            for zone, name in (('hand', '手札'), ('deck', '山札（上から順）'), ('prizes', 'サイド')):
                listing = QListWidget()
                for index, card in enumerate(board[zone], 1):
                    listing.addItem(f'{index}. {self.name(card)}')
                tabs.addTab(listing, f'P{owner+1} {name}')
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.button(QDialogButtonBox.Close).setText('閉じる')
        close.rejected.connect(dialog.reject)
        layout.addWidget(close)
        dialog.resize(780, 540)
        self.stop_play()
        dialog.exec()

    def search_config_dialog(self):
        from dataclasses import asdict
        from poketcgsim.agents.search.config import SearchConfig, load
        from poketcgsim.agents.versions import available_versions, CURRENT
        current = self.ai_policy.currentData()
        settings = load(current) if isinstance(current, str) and current.startswith('s10-') else SearchConfig()
        dialog = QDialog(self)
        dialog.setWindowTitle('探索AIの予算設定（次の対戦から適用）')
        layout = QVBoxLayout(dialog)
        grid = QGridLayout()
        layout.addLayout(grid)
        controls = {}
        labels = {'mode': '探索方式', 'width': '幅', 'depth': '深さ', 'samples': 'Beam サンプル数',
                  'iterations': 'ISMCTS 試行回数', 'steps': '状態遷移の上限', 'rollout': '1試行の最大ステップ',
                  'milliseconds': '時間上限 ms（0は回数制限のみ）', 'evaluator': '候補順位の評価AI'}
        for row, (key, value) in enumerate(asdict(settings).items()):
            if key in ('mode', 'evaluator'):
                widget = QComboBox()
                choices = ('beam', 'ismcts', 'hybrid') if key == 'mode' else (CURRENT,)+tuple(v for v in available_versions() if v.startswith('s9-'))
                for choice in choices:
                    widget.addItem(choice, choice)
                widget.setCurrentIndex(widget.findData(value))
            else:
                widget = QSpinBox()
                maximum = {'width': 64, 'depth': 64, 'samples': 64, 'iterations': 10000, 'steps': 100000, 'rollout': 1000, 'milliseconds': 60000}[key]
                widget.setRange(0 if key == 'milliseconds' else 1, maximum)
                widget.setValue(value)
            widget.setObjectName('search_'+key)
            controls[key] = widget
            grid.addWidget(QLabel(labels[key]), row, 0)
            grid.addWidget(widget, row, 1)
        note = QLabel('時間制限は状態遷移の境界で判定します。小さな予算では既存評価AIに戻ります。\n設定はローカルに保存し、リプレイでは版と実際の探索予算を維持します。')
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return dialog, controls

    def apply_search_controls(self, controls):
        from poketcgsim.agents.search.config import SearchConfig, register, label
        settings = SearchConfig(**{key: widget.currentData() if isinstance(widget, QComboBox) else widget.value()
                                   for key, widget in controls.items()})
        version = register(settings)
        index = self.ai_policy.findData(version)
        if index < 0:
            self.ai_policy.addItem(f'{label(version)} ({version[-6:]})', version)
            index = self.ai_policy.count()-1
        self.ai_policy.setCurrentIndex(index)
        self.ai_policy.setItemData(index, json.dumps(settings.__dict__, ensure_ascii=False, indent=2), Qt.ToolTipRole)
        if self.batch_window is not None:
            for combo in (self.batch_window.version_a, self.batch_window.version_b):
                if combo.findData(version) < 0:
                    combo.addItem(f'{label(version)} ({version})', version)

    def configure_search(self):
        dialog, controls = self.search_config_dialog()
        if dialog.exec() == QDialog.Accepted:
            try:
                self.apply_search_controls(controls)
            except ValueError as error:
                QMessageBox.warning(self, '探索設定', str(error))

    def show_integrated_plan(self):
        from poketcgsim.ui.integrated_text import report_text
        decision=self.view_state.get('ai_decision') if self.view_state else None
        context=self.session.decision_context() if self.session else None
        if context is None or not hasattr(decision,'integration'):return
        dialog=QDialog(self);dialog.setWindowTitle('J4 F＋探索統合')
        layout=QVBoxLayout(dialog);text=QPlainTextEdit();text.setReadOnly(True);text.setPlainText(report_text(decision.integration));layout.addWidget(text)
        close=QDialogButtonBox(QDialogButtonBox.Close);close.rejected.connect(dialog.reject);layout.addWidget(close)
        dialog.resize(760,600);dialog.exec()

    def show_multiturn_plan(self):
        from poketcgsim.ui.multiturn_text import report_text
        decision=self.view_state.get('ai_decision') if self.view_state else None
        context=self.session.decision_context() if self.session else None
        if context is None or not hasattr(decision,'multiturn'):return
        dialog=QDialog(self);dialog.setWindowTitle('J3-B 実行可能な複数ターン計画')
        layout=QVBoxLayout(dialog);text=QPlainTextEdit();text.setReadOnly(True)
        text.setPlainText(report_text(decision.multiturn));layout.addWidget(text)
        close=QDialogButtonBox(QDialogButtonBox.Close);close.rejected.connect(dialog.reject);layout.addWidget(close)
        dialog.resize(760,600);dialog.exec()

    def show_strategy_plan(self):
        from poketcgsim.agents.strategy_planner.session import analyze_session
        from poketcgsim.ui.strategy_plan_text import report_text
        context=self.session.decision_context() if self.session else None
        if context is None:return
        report=analyze_session(self.session)
        dialog=QDialog(self);dialog.setWindowTitle('J3 条件付きサイド計画（Shadow）')
        layout=QVBoxLayout(dialog);text=QPlainTextEdit();text.setReadOnly(True)
        text.setPlainText(report_text(report,context,self.metadata));layout.addWidget(text)
        close=QDialogButtonBox(QDialogButtonBox.Close);close.rejected.connect(dialog.reject);layout.addWidget(close)
        dialog.resize(760,600);dialog.exec()

    def show_ai_decision(self):
        decision = self.view_state.get('ai_decision') if self.view_state else None
        context = self.session.decision_context() if self.session else None
        if not decision or not context:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('AI判断ログ（優先度スコア）')
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel('候補ごとの評価内訳です。スコアは勝率を表しません。'))
        strategy=QPushButton('J3 条件付きサイド計画（Shadow）')
        strategy.clicked.connect(self.show_strategy_plan)
        layout.addWidget(strategy)
        if hasattr(decision,'integration'):
            integrated=QPushButton('J4 F＋探索統合')
            integrated.clicked.connect(self.show_integrated_plan);layout.addWidget(integrated)
        if hasattr(decision,'efficiency'):
            from poketcgsim.ui.efficient_text import report_text as efficient_text
            detail=QLabel(efficient_text(decision.efficiency));detail.setWordWrap(True);layout.addWidget(detail)
        if hasattr(decision,'multiturn'):
            multi=QPushButton('J3-B 実行可能な複数ターン計画')
            multi.clicked.connect(self.show_multiturn_plan);layout.addWidget(multi)
        if hasattr(decision,'selective'):
            from poketcgsim.ui.selective_text import report_text as selective_text
            report=QPlainTextEdit();report.setReadOnly(True)
            report.setPlainText(selective_text(decision.selective,context,self.metadata));report.setMinimumHeight(230);layout.addWidget(report)
        if hasattr(decision,'deckplan'):
            from poketcgsim.ui.deck_plan_text import report_text as deck_text
            deck_report=QPlainTextEdit();deck_report.setReadOnly(True);deck_report.setPlainText(deck_text(decision,context,self.metadata))
            deck_report.setMinimumHeight(130);deck_report.setMaximumHeight(170);layout.addWidget(deck_report)
        if hasattr(decision, 'planner'):
            from poketcgsim.ui.planner_text import report_text
            report = QPlainTextEdit()
            report.setReadOnly(True)
            report.setPlainText(report_text(decision.planner, context, self.metadata))
            report.setMinimumHeight(230)
            layout.addWidget(report)
        if hasattr(decision, 'search'):
            report = QPlainTextEdit()
            report.setReadOnly(True)
            report.setPlainText(search_report_text(decision))
            report.setMaximumHeight(200)
            layout.addWidget(QLabel('探索結果（打切り評価と実際に完了した仮想戦を区別。少数の推定値です）'))
            layout.addWidget(report)
        from poketcgsim.agents.analysis import inspect_decision
        inspection = inspect_decision(self.session.history, self.session.history.position)
        lines = []
        for plan in inspection['plan']:
            name = self.metadata.get(plan['printing'], {}).get('name', plan['printing'])
            slot = 'バトル場' if plan['slot'] == 'active' else 'ベンチ'
            needed = plan['needed_energy']
            lines.append(f"{slot} {name}　目標ワザに不足 {needed if needed is not None else '—'}　次番の想定脅威 {plan['estimated_threat'] if plan['estimated_threat'] is not None else '—'}　{plan['suggestion']}")
        plan_label = QLabel('次の番の準備・公開盤面からの脅威予測\n'+'\n'.join(lines))
        plan_label.setWordWrap(True)
        layout.addWidget(plan_label)
        listing = QListWidget()
        listing.setWordWrap(True)
        for candidate in sorted(decision.candidates, key=lambda c: c.score, reverse=True):
            action = candidate.action
            names = []
            for card in (action.card, action.target, *action.payment):
                definition = context['visible_definitions'].get(card)
                if definition:
                    for board in context['players']:
                        for pokemon in ((board['active'],) if board['active'] else ()) + board['bench']:
                            if card in pokemon.stack:
                                definition = context['visible_definitions'][pokemon.stack[-1]]
                    names.append(self.metadata.get(definition.id, {}).get('name', definition.id))
            if action.target and action.target.isdecimal():
                if action.kind not in ('attack', 'copy_attack'):
                    names.append(f'位置 {int(action.target)+1}')
            if action.kind in ('attack', 'copy_attack'):
                own = context['players'][action.actor]
                if action.kind == 'copy_attack':
                    source = context['visible_definitions'].get(context['ability_source'])
                else:
                    pokemon = next((p for p in own['bench'] if action.payment and p.stack[0] == action.payment[0]), own['active'])
                    source = context['visible_definitions'][pokemon.stack[-1]]
                if source:
                    attacks = (source.attack,)+source.extra_attacks
                    attack = attacks[int(action.target or 0)]
                    if attack:
                        names.insert(0, attack.name)
            elif action.kind == 'evolve' and len(names) == 2:
                names.reverse()
            elif action.kind == 'rare_candy' and len(names) == 3:
                names = [names[1], names[2]]
            elif action.kind == 'energy_switch' and len(names) == 4:
                names = [f'移動元：{names[2]}', f'移動先：{names[1]}', f'エネルギー：{names[3]}']
            elif action.kind == 'volt_move' and len(names) == 2:
                active = context['players'][action.actor]['active']
                source = context['visible_definitions'][active.stack[-1]]
                names = [f'移動元：{self.metadata.get(source.id, {}).get("name", source.id)}（バトル場）', f'移動先：{names[1]}', f'エネルギー：{names[0]}']
            label = ACTION_NAMES.get(action.kind, action.kind) + ('　'+' → '.join(names) if names else '')
            factors = '　'.join(f'{REASON_NAMES[f.code]} {f.value:+d}' for f in candidate.factors)
            if hasattr(decision, 'search'):
                tested = {r['index'] for r in decision.search.get('candidates', ())}
                if decision.candidates.index(candidate) not in tested:
                    factors = '探索未評価（既存AIの評価のみ）　'+factors
            item = QListWidgetItem(f'{"採用" if candidate == decision.selected else "候補"}　{candidate.score}　{label}\n{factors}')
            item.setData(Qt.UserRole, decision.candidates.index(candidate))
            item.setSizeHint(QSize(0, 60))
            listing.addItem(item)
        layout.addWidget(listing)
        compare = QPushButton('選択した候補を採用手と比較（8サンプル）')
        from poketcgsim.agents.sampling import supported_phase
        compare.setEnabled(supported_phase(inspection['phase']))
        def compare_selected():
            item = listing.currentItem()
            if item is None or item.data(Qt.UserRole) == decision.selected_index:
                QMessageBox.information(dialog, '比較候補', '採用手以外の候補を選択してください。')
                return
            from poketcgsim.ui.analysis_dialog import show_comparison
            show_comparison(dialog, self.session.history, self.session.history.position, item.data(Qt.UserRole))
        compare.clicked.connect(compare_selected)
        layout.addWidget(compare)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.button(QDialogButtonBox.Close).setText('閉じる')
        close.rejected.connect(dialog.reject)
        layout.addWidget(close)
        dialog.resize(920, 580)
        self.stop_play()
        dialog.exec()

    def show_problem_browser(self):
        if self.session and self.session.spectator and self.session.full_info:
            from poketcgsim.ui.analysis_dialog import ProblemBrowser
            self.stop_play()
            ProblemBrowser(self).exec()

    def intervene_or_resume(self):
        if not self.session:
            return
        self.stop_play()
        try:
            if self.session.intervention_actor is not None:
                self.session.return_to_ai()
                self.render()
                self.start_ai_play()
            else:
                self.session.intervene()
                self.render()
        except ValueError as error:
            QMessageBox.warning(self, '介入できません', str(error))

    def show_branch_comparison(self):
        from poketcgsim.agents.analysis import compare_branches
        if not self.session or len(self.session.history.branches) < 2:
            return
        self.stop_play()
        history = self.session.history
        dialog = QDialog(self)
        dialog.setWindowTitle('分岐の対戦結果比較')
        layout = QVBoxLayout(dialog)
        row = QHBoxLayout()
        left, right = QComboBox(), QComboBox()
        for branch in history.branches.values():
            left.addItem(branch.label, branch.branch_id)
            right.addItem(branch.label, branch.branch_id)
        right.setCurrentIndex(1)
        row.addWidget(left)
        row.addWidget(right)
        layout.addLayout(row)
        text = QPlainTextEdit()
        text.setReadOnly(True)
        layout.addWidget(text)
        def update():
            if left.currentData() == right.currentData():
                text.setPlainText('異なる分岐を選択してください。')
                return
            report = compare_branches(history, left.currentData(), right.currentData())
            lines = [f"共有境界 Step {report['shared_step']}（記録済みの対戦結果）"]
            for item in report['branches']:
                winner = '未完了' if not item['finished'] else '引分' if item['winner'] is None else f"P{item['winner']+1} 勝利"
                lines.extend((f"\n{item['label']}　{winner}　{item['steps']}手", f"P1/P2取得サイド {item['prizes_taken']}",
                              f"P1/P2最初の攻撃Turn {item['first_attack_turn']}", f"人間介入 {item['intervention_actions']}手"))
            text.setPlainText('\n'.join(lines))
        left.currentIndexChanged.connect(update)
        right.currentIndexChanged.connect(update)
        update()
        close = QPushButton('閉じる')
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.resize(560, 380)
        dialog.exec()

    def change_branch(self):
        if self.session and self.branch_select.currentData():
            self.stop_play()
            self.session.switch_branch(self.branch_select.currentData())
            self.render()

    def create_branch(self):
        self.stop_play()
        self.session.fork()
        self.render()

    def remove_branch(self):
        self.stop_play()
        identifier = self.session.history.branch_id
        if QMessageBox.question(self, '分岐を削除', '現在の分岐を削除しますか？') != QMessageBox.StandardButton.Yes:
            return
        try:
            self.session.delete_branch(identifier)
            self.render()
        except ValueError as exc:
            QMessageBox.warning(self, '削除できません', str(exc))

    def save_replay(self):
        self.stop_play()
        path, _ = QFileDialog.getSaveFileName(self, 'リプレイを保存（非公開情報を含む）', 'match.ptcgreplay.json', 'リプレイ (*.ptcgreplay.json)')
        if not path:
            return
        if not path.endswith('.ptcgreplay.json'):
            path += '.ptcgreplay.json'
        self.run_replay_io('save', path)

    def load_replay(self):
        self.stop_play()
        path, _ = QFileDialog.getOpenFileName(self, 'リプレイ・問題局面を読み込む', '', 'リプレイ / 問題局面 (*.ptcgreplay.json *.ptcgscenario.json);;JSON (*.json)')
        if not path:
            return
        if self.session and QMessageBox.question(self, '対戦履歴の切替', '現在の対戦履歴を閉じますか？必要に応じて先に保存してください。') != QMessageBox.StandardButton.Yes:
            return
        self.run_replay_io('load', path)

    def run_replay_io(self, operation, path):
        if self.replay_worker is not None:
            return
        self.replay_worker = ReplayFileWorker(operation, path, self.session, self)
        self.replay_progress = QProgressDialog('リプレイを保存中…' if operation == 'save' else '状態と行動を再検証中…',
                                                'キャンセル', 0, 0, self)
        self.replay_progress.setWindowModality(Qt.WindowModal)
        self.replay_progress.setMinimumDuration(0)
        self.replay_progress.setAutoClose(False)
        self.replay_progress.canceled.connect(self.replay_worker.requestInterruption)
        self.centralWidget().setEnabled(False)
        for shortcut in self.replay_shortcuts:
            shortcut.setEnabled(False)
        self.replay_worker.finished.connect(self.finish_replay_io)
        self.replay_progress.show()
        self.replay_worker.start()

    def finish_replay_io(self):
        worker = self.replay_worker
        self.replay_worker = None
        self.replay_progress.close()
        self.replay_progress.deleteLater()
        self.centralWidget().setEnabled(True)
        self.refresh_timeline()
        error = worker.error
        if isinstance(error, ReplayCancelled):
            worker.deleteLater()
            return
        if isinstance(error, ReplayCompatibilityError):
            dialog = QDialog(self)
            dialog.setWindowTitle('互換性のないリプレイ')
            layout = QVBoxLayout(dialog)
            layout.addWidget(QLabel(str(error)))
            log = QPlainTextEdit('\n'.join(error.public_lines))
            log.setReadOnly(True)
            layout.addWidget(log)
            dialog.resize(680, 440)
            dialog.exec()
            worker.deleteLater()
            return
        if error:
            QMessageBox.warning(self, 'リプレイ処理に失敗しました', str(error))
            worker.deleteLater()
            return
        if worker.operation == 'save':
            QMessageBox.information(self, 'リプレイ保存完了', PRIVATE_WARNING)
            worker.deleteLater()
            return
        session = worker.result
        worker.deleteLater()
        self.session = session
        self.mode.setCurrentIndex(next((i for i in range(self.mode.count()) if tuple(self.mode.itemData(i)) == session.controllers), 0))
        if self.ai_policy.findData(session.policy) < 0:
            self.ai_policy.addItem(session.policy, session.policy)
        self.ai_policy.setCurrentIndex(self.ai_policy.findData(session.policy))
        for combo, deck in zip((self.deck_a, self.deck_b), session.deck_records):
            index = combo.findData(deck['deck_id'])
            if index >= 0:
                combo.setCurrentIndex(index)
        self.seed.setValue(session.history.nodes['initial'].state.seed)
        self.first.setCurrentIndex(session.history.nodes['initial'].state.first)
        self.render()

    def closeEvent(self, event):
        self.stop_play()
        if self.training_center is not None and self.training_center.running:
            self.training_center.request('paused')
            self.training_center.show()
            event.ignore()
            return
        if self.search_worker is not None:
            self.close_after_search = True
            event.ignore()
            return
        if self.comparison_window is not None and self.comparison_window.running:
            self.comparison_window.request_stop()
            self.comparison_window.show()
            event.ignore()
            return
        if self.batch_window is not None and self.batch_window.running:
            self.batch_window.request_stop('paused')
            self.batch_window.show()
            event.ignore()
            return
        if self.replay_worker is not None:
            self.replay_worker.requestInterruption()
            event.ignore()
        else:
            super().closeEvent(event)

    def open_training_center(self):
        from poketcgsim.ui.training_center import TrainingCenter
        if self.training_center is None:
            self.training_center = TrainingCenter(self.snapshot, self)
        self.training_center.show()
        self.training_center.raise_()
        self.training_center.activateWindow()

    def open_version_comparison(self):
        from poketcgsim.ui.version_comparison import VersionComparisonWindow
        if self.comparison_window is None:
            self.comparison_window = VersionComparisonWindow(self)
        self.comparison_window.show()
        self.comparison_window.raise_()
        self.comparison_window.activateWindow()

    def open_batch_window(self):
        from poketcgsim.ui.batch_window import BatchWindow
        if self.batch_window is None:
            self.batch_window = BatchWindow(self.snapshot, self)
        self.batch_window.show()
        self.batch_window.raise_()
        self.batch_window.activateWindow()

    def start_match(self):
        self.stop_play()
        if self.session:
            if QMessageBox.question(self, "新しい対戦", "現在の対戦履歴を閉じて開始しますか？必要に応じて先に保存してください。") != QMessageBox.StandardButton.Yes:
                return
        try:
            session = ManualMatch(self.snapshot, (self.deck_a.currentData(), self.deck_b.currentData()),
                                  self.seed.value(), self.first.currentData(), tuple(self.mode.currentData()),
                                  self.ai_policy.currentData())
        except ValueError as exc:
            QMessageBox.warning(self, "対戦を開始できません", str(exc))
            return
        self.session = session
        self.render()
        self.start_ai_play()

    def acknowledge(self):
        if self.session:
            self.session.acknowledge()
            self.render()

    def name(self, card):
        if card is None:
            return ""
        definition = self.view_state["visible_definitions"].get(card)
        if not definition:
            return "非公開"
        info = self.metadata.get(definition.id)
        if info:
            return info["name"]
        if definition.id.startswith("official:50411"):
            return "伝説の溶岩洞 " + ("左" if definition.id.endswith("left") else "右")
        return definition.id

    def card_button(self, card, pokemon=None, width=108, height=92):
        name = self.name(card)
        definition = self.view_state["visible_definitions"].get(card)
        caption = name
        if pokemon:
            hp = self.view_state["max_hp"][pokemon.stack[0]]
            caption += f"\nHP {max(0,hp-pokemon.damage)}/{hp}  ●{pokemon.damage//10}"
            caption += f"\nにげる {self.view_state['retreat_cost'][pokemon.stack[0]]}"
            caption += " / 道具" if pokemon.tool else ""
            if pokemon.conditions:
                caption += "\n" + "・".join({"confused":"こんらん", "sleep":"ねむり", "paralyzed":"マヒ"}.get(c, c) for c in pokemon.conditions)
            if pokemon.ability_used_turn == self.view_state["turn"] and self.view_state["turn"]:
                caption += "\n特性使用済"
        button = QPushButton(caption)
        button.setObjectName("card")
        button.setFixedSize(width, height)
        button.setToolTip(caption)
        if definition:
            palette = {"water":"#24465c", "fire":"#5b3936", "electric":"#5b522d", "psychic":"#4c3d5d",
                       "dark":"#303748", "steel":"#384b54", "fighting":"#574034", "grass":"#34543b", "dragon":"#504c32"}
            color = palette.get(definition.pokemon_type or definition.energy_type)
            if color:
                button.setStyleSheet(f"QPushButton#card {{background:{color};}}")
            button.setProperty('printing_id', definition.id)
            button.setProperty('field_card', pokemon is not None)
            self.update_card_image(button, self.images.pixmap(definition.id))
        button.clicked.connect(lambda: self.show_detail(card, pokemon))
        return button

    def update_card_image(self, button, pixmap):
        if pixmap.isNull():
            return
        if button.property('energy_thumbnail'):
            button.setIcon(QIcon(pixmap))
            button.setIconSize(QSize(button.width()-4, button.height()-4))
            button.setText('')
        elif button.property('stadium_half'):
            button.setIcon(QIcon(pixmap))
            button.setIconSize(QSize(28, 39))
        elif button.property('field_card'):
            if button.layout() is None:
                content = QHBoxLayout(button)
                content.setContentsMargins(3, 3, 3, 3)
                content.setSpacing(4)
                art = QLabel()
                art.setObjectName('card_art')
                art.setFixedSize(43, 61)
                art.setAlignment(Qt.AlignCenter)
                art.setAttribute(Qt.WA_TransparentForMouseEvents)
                content.addWidget(art)
                summary = QLabel(button.toolTip())
                summary.setStyleSheet('font-size:11px;')
                summary.setWordWrap(True)
                summary.setAttribute(Qt.WA_TransparentForMouseEvents)
                content.addWidget(summary, 1)
                button.setText('')
            art = button.findChild(QLabel, 'card_art')
            art.setPixmap(pixmap.scaled(43, 61, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            button.setIcon(QIcon(pixmap))
            button.setIconSize(QSize(button.width()-12, button.height()-12))
            button.setText('')

    def refresh_card_images(self, number):
        if not self.view_state or self.view_state.get('handoff'):
            return
        for button in self.findChildren(QPushButton):
            printing = button.property('printing_id')
            if printing and button.isVisible() and printing.split(':')[-1].split('-')[0] == number:
                self.update_card_image(button, self.images.pixmap(printing))
        if self.detail_printing and self.detail_printing.split(':')[-1].split('-')[0] == number:
            self.display_detail_image(self.images.pixmap(self.detail_printing))

    def row(self, layout, label, pokemon):
        clear_layout(layout)
        text = QLabel(label)
        text.setFixedWidth(74)
        layout.addWidget(text)
        if label.endswith("バトル"):
            layout.addStretch()
        for p in pokemon:
            layout.addWidget(self.field_card(p))
        if not pokemon:
            placeholder = QLabel("—")
            placeholder.setFixedSize(138, 99)
            placeholder.setAlignment(Qt.AlignCenter)
            layout.addWidget(placeholder)
        layout.addStretch()

    def field_card(self, pokemon):
        container = QWidget()
        container.setObjectName('field_pokemon')
        container.setProperty('pokemon_id', pokemon.stack[0])
        container.setFixedWidth(138)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        layout.addWidget(self.card_button(pokemon.stack[-1], pokemon, 138, 73))
        restrictions = self.restriction_labels(pokemon)
        if restrictions:
            status = QLabel(' / '.join(restrictions))
            status.setObjectName('attack_restriction')
            status.setStyleSheet('color:#ffe4a0; background:#5c4320; border:1px solid #b68a3d; padding:2px; font-size:11px;')
            status.setAlignment(Qt.AlignCenter)
            status.setWordWrap(True)
            status.setToolTip('\n'.join(restrictions))
            layout.addWidget(status)
        strip = QHBoxLayout()
        strip.setContentsMargins(0, 0, 0, 0)
        strip.setSpacing(2)
        count = len(pokemon.attached)
        total = QPushButton(f'{count}枚')
        total.setObjectName('energy_count')
        total.setToolTip('付属エネルギーをすべて表示：' + '、'.join(self.name(c) for c in pokemon.attached))
        total.setFixedSize(34, 25)
        total.setEnabled(count > 0)
        total.clicked.connect(lambda: self.show_attached_energy(pokemon))
        strip.addWidget(total)
        if pokemon.tool:
            tool = self.card_button(pokemon.tool, width=28, height=25)
            tool.setObjectName('tool_thumbnail')
            tool.setProperty('energy_thumbnail', True)
            tool.setText('道具')
            tool.setToolTip('どうぐ：' + self.name(pokemon.tool))
            tool.setStyleSheet('border:1px solid #d9b36b;')
            self.update_card_image(tool, self.images.pixmap(tool.property('printing_id')))
            strip.addWidget(tool)
        capacity = 3 if pokemon.tool else 4
        visible = pokemon.attached if count <= capacity else pokemon.attached[:capacity-1]
        for card in visible:
            definition = self.view_state['visible_definitions'][card]
            thumb = QPushButton(TYPES.get(definition.energy_type, 'エネ'))
            thumb.setObjectName('energy_thumbnail')
            thumb.setProperty('printing_id', definition.id)
            thumb.setProperty('energy_thumbnail', True)
            thumb.setFixedSize(22, 25)
            thumb.setToolTip(self.name(card))
            thumb.clicked.connect(lambda checked=False, c=card: self.show_detail(c))
            self.update_card_image(thumb, self.images.pixmap(definition.id))
            strip.addWidget(thumb)
        if count > capacity:
            more = QPushButton(f'+{count-len(visible)}')
            more.setObjectName('energy_count')
            more.setFixedSize(28, 25)
            more.clicked.connect(lambda: self.show_attached_energy(pokemon))
            strip.addWidget(more)
        strip.addStretch()
        layout.addLayout(strip)
        return container

    def restriction_labels(self, pokemon, include_expired=False):
        turn = self.view_state['turn']
        labels = []
        for until, description in ((pokemon.attack_lock_turn, 'ワザ不可'),
                                   (pokemon.retreat_lock_turn, 'にげる不可'),
                                   (pokemon.paralysis_until, 'ワザ・にげる不可')):
            if not until:
                continue
            if until == turn:
                labels.append(f'この番：{description}')
            elif until > turn:
                labels.append(f'次の自分の番：{description}')
            elif include_expired:
                labels.append(f'解除済み（Turn {until}：{description}）')
        return labels

    def show_attached_energy(self, pokemon):
        dialog = QDialog(self)
        dialog.setWindowTitle(f'{self.name(pokemon.stack[-1])} — 付属エネルギー {len(pokemon.attached)}枚')
        layout = QVBoxLayout(dialog)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)
        for index, card in enumerate(pokemon.attached):
            grid.addWidget(self.card_button(card, width=96, height=125), index//5, index%5)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(dialog.reject)
        layout.addWidget(close)
        dialog.resize(580, 400)
        dialog.exec()
        dialog.deleteLater()

    def zone_summary(self, owner, board):
        return (f"P{owner+1}　{self.session.deck_names[owner]}  |  山札 {board['deck_count']}　"
                f"手札 {board['hand_count']}　サイド {board['prize_count']}　"
                f"トラッシュ {len(board['discard'])}　ロスト {len(board['lost'])}")

    def zone_button(self, name, cards):
        button = QPushButton(f"{name} {len(cards)}")
        button.clicked.connect(lambda: self.show_zone(name, cards))
        return button

    def show_zone(self, name, cards):
        dialog = QDialog(self)
        dialog.setWindowTitle(name)
        layout = QVBoxLayout(dialog)
        listing = QListWidget()
        layout.addWidget(listing)
        for card in cards:
            item = QListWidgetItem(self.name(card))
            item.setData(Qt.UserRole, card)
            listing.addItem(item)
        listing.itemDoubleClicked.connect(lambda item: self.show_detail(item.data(Qt.UserRole)))
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(dialog.reject)
        layout.addWidget(close)
        dialog.resize(380, 420)
        dialog.exec()

    def action_text(self, action, include_payment=True):
        label = ACTION_NAMES.get(action.kind, action.kind)
        def describe(value):
            if value is None:
                return ""
            if value in self.view_state["visible_definitions"]:
                for owner, board in enumerate(self.view_state["players"]):
                    side = "自分" if owner == self.view_state["viewer"] else "相手"
                    if board["active"] and value in board["active"].stack:
                        return f"{self.name(board['active'].stack[-1])}（{side}バトル場）"
                    for n, pokemon in enumerate(board["bench"], 1):
                        if value in pokemon.stack:
                            return f"{self.name(pokemon.stack[-1])}（{side}ベンチ{n}）"
                    if board["hand"] and value in board["hand"]:
                        return f"{self.name(value)}（手札{board['hand'].index(value)+1}）"
                return self.name(value)
            if value.isdecimal():
                return f"位置 {int(value)+1}" if "prize" in action.kind else value
            return {"yes":"使用する","no":"使用しない"}.get(value, "選択")
        if action.kind in ("attack", "copy_attack"):
            definition = self.view_state.get("copy_definition")
            board = self.view_state["players"][self.view_state["viewer"]]
            if action.kind == "attack":
                pokemon = board["active"]
                if action.payment:
                    pokemon = next((p for p in board["bench"] if p.stack[0] == action.payment[0]), pokemon)
                definition = self.view_state["visible_definitions"].get(pokemon.stack[-1]) if pokemon else None
            if definition:
                attacks = (definition.attack,)+definition.extra_attacks
                index = int(action.target or 0)
                if index < len(attacks) and attacks[index]:
                    return f"{label}  {attacks[index].name}"
        if action.kind in ('energy_switch', 'volt_move'):
            source, energy = action.payment if action.kind == 'energy_switch' else (self.view_state['players'][action.actor]['active'].stack[0], action.card)
            return f'{label}\n移動元：{describe(source)}\n移動先：{describe(action.target)}\nエネルギー：{describe(energy)}'
        details = [describe(action.card), describe(action.target)] + ([describe(x) for x in action.payment] if include_payment else [])
        if action.kind == "retreat":
            label += f"（エネルギー {len(action.payment)} 個）"
        if not any(details) and self.view_state['phase'] != 'main' and action.kind not in ('setup_done', 'bonus'):
            label += '（選択しない・終了）'
        return label + ("\n" + "\n→ ".join(d for d in details if d) if any(details) else "")

    def clear_card_selection(self):
        self.selected_card = None
        self.populate_actions()

    def action_group(self, action):
        if self.view_state['phase'] != 'main':
            return 4
        if action.kind in ('attack', 'retreat'):
            return 3
        if action.kind == 'end_turn':
            return 4
        own = self.view_state['players'][self.view_state['viewer']]
        if action.card in (own['hand'] or ()):
            return 1
        return 2

    def matches_card(self, action):
        card, pokemon = self.selected_card
        ids = set(pokemon.stack) if pokemon else {card}
        if ids.intersection((action.card, action.target, *action.payment)):
            return True
        own = self.view_state['players'][self.view_state['viewer']]
        return bool(pokemon and pokemon == own['active'] and action.kind in ('attack', 'retreat'))

    def populate_actions(self):
        self.action_list.clear()
        if not self.view_state or self.view_state.get("handoff"):
            self.execute.setEnabled(False)
            self.end_turn.setEnabled(False)
            return
        if self.view_state.get('replay') or self.view_state.get('spectator') or self.view_state.get('ai_turn'):
            self.execute.setEnabled(False)
            self.end_turn.setEnabled(False)
            return
        terms = self.filter.text().casefold()
        actions = enumerate(self.view_state["actions"])
        if self.view_state['phase'] == 'main':
            actions = sorted(actions, key=lambda pair: self.action_group(pair[1]))
        payment_groups = set()
        for index, action in actions:
            label = self.action_text(action)
            if self.group.currentIndex() and self.action_group(action) != self.group.currentIndex():
                continue
            if self.selected_card and not self.matches_card(action):
                continue
            if terms and terms not in label.casefold():
                continue
            if is_payment_batch(action):
                key = (action.kind, action.card, action.target)
                if key in payment_groups:
                    continue
                payment_groups.add(key)
                instruction = {'golden_flame': '炎エネルギーを選択（1～2枚）', 'ultra_ball': 'トラッシュする手札を選択（2枚）',
                               'retreat': f'トラッシュするエネルギーを選択（{len(action.payment)}枚）'}[action.kind]
                label = self.action_text(action, include_payment=False) + '\n' + instruction
            item = QListWidgetItem()
            item.setToolTip(label)
            item.setSizeHint(QSize(0, 45+22*label.count("\n")))
            item.setData(Qt.UserRole, index)
            self.action_list.addItem(item)
            group = self.group.itemText(self.action_group(action))
            row = QLabel(f"[{group}]  {label}" if self.view_state['phase'] == 'main' else label)
            row.setWordWrap(True)
            row.setMargin(4)
            row.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.action_list.setItemWidget(item, row)
        selected = f"・{self.name(self.selected_card[0])}" if self.selected_card else ''
        total = len({(a.kind, a.card, a.target) if is_payment_batch(a) else a for a in self.view_state['actions']})
        self.actions_title.setText(f"合法手  {self.action_list.count()} / {total}{selected}")
        batch = not self.view_state.get('replay') and self.view_state['phase'] in BATCH_PHASES
        self.execute.setText('複数選択を開く' if batch else '選択した行動を実行')
        self.execute.setEnabled(batch or self.action_list.count() > 0)
        self.end_turn.setEnabled(any(a.kind == 'end_turn' for a in self.view_state['actions']))
        self.clear_selection.setEnabled(self.selected_card is not None)

    def render(self):
        view = self.session.view()
        self.view_state = view
        self.refresh_timeline()
        self.detail.setPlainText("盤面のカードを選択してください")
        self.detail_image.clear()
        self.detail_image.hide()
        self.source.setEnabled(False)
        self.zoom.setEnabled(False)
        self.zoom.hide()
        self.detail_path = None
        self.detail_printing = None
        self.source_url = None
        self.selected_card = None
        self.group.setCurrentIndex(0)
        self.filter.clear()
        if view["handoff"]:
            self.body.hide()
            for layout in (self.hand, self.opponent_bench, self.opponent_active, self.own_bench, self.own_active, self.stadium):
                clear_layout(layout)
            self.action_list.clear()
            self.handoff.show()
            if view['phase'] in ('bomb_prize', 'bomb_promote'):
                reason = 'サイドを取る' if view['phase'] == 'bomb_prize' else 'バトル場へ出す'
                self.handoff_text.setText(f"P{view['current']+1}  {reason}\nカースドボム処理中：P{view['turn_owner']+1} の番を継続")
            else:
                self.handoff_text.setText(f"P{view['current']+1}  {self.session.deck_names[view['current']]} の手番です")
            self.ack.setEnabled(True)
            self.status.setText("手番の引き継ぎ待ち")
            return
        self.handoff.hide()
        self.body.show()
        replay_mode = view.get('replay', False)
        spectator = view.get('spectator', False)
        read_only = replay_mode or spectator or view.get('ai_turn', False)
        for widget in (self.filter, self.group, self.clear_selection, self.action_list, self.execute, self.end_turn):
            widget.setVisible(not read_only)
        self.replay_help.setVisible(read_only)
        self.replay_help.setText('公開行動ログを選択して移動できます。再開すると現在の対戦モードで進行します。' if replay_mode else
                                 '再生・停止・1手進む・ターン送りで観戦できます。' if spectator else 'AIが合法手から行動を選択しています。')
        self.actions_title.setText('リプレイ' if replay_mode else 'AI対AI観戦' if spectator else 'AIの番' if read_only else '合法手')
        self.side_layout.setStretchFactor(self.log, 5 if read_only else 1)
        decision = view.get('ai_decision')
        self.ai_summary.setVisible(spectator)
        if decision:
            chosen = decision.selected
            reasons = '　'.join(f'{REASON_NAMES[f.code]} {f.value:+d}' for f in chosen.factors)
            self.ai_summary.setText(f'AI採用手：{ACTION_NAMES.get(chosen.action.kind, chosen.action.kind)}　優先度 {chosen.score}\n{reasons}')
            if hasattr(decision,'selective'):
                r=decision.selective
                self.ai_summary.setText('主判断：既存AI B／戦術探索：'+('起動' if r['triggered'] else '不要')+'／'+('上書き' if r['overridden'] else 'Bを維持')+'\n'+self.ai_summary.text())
            if hasattr(decision, 'planner'):
                goal = decision.planner.get('goal') or {}
                self.ai_summary.setText(self.ai_summary.text()+'\n戦術目標：'+goal.get('name','補助評価器')+
                    f"　探索 {decision.planner.get('nodes',0)}ノード　"+
                    ('条件付き・再計画予定' if decision.planner.get('conditional') else '先頭1手を実行'))
        elif spectator:
            self.ai_summary.setText('AI判断詳細は全情報表示で確認できます。')
        self.ai_decision_button.setVisible(bool(decision))
        self.all_zones_button.setVisible(bool(view.get('full_info')))
        self.problem_button.setVisible(bool(spectator and view.get('full_info')))
        self.intervention_button.setVisible(bool((spectator and view['phase'] != 'finished') or self.session.intervention_actor is not None))
        self.intervention_button.setText('AIへ戻す' if self.session.intervention_actor is not None else '人間介入（学習用分岐）')
        self.branch_compare_button.setVisible(len(self.session.history.branches) > 1)
        player = view["viewer"]
        opponent = 1-player
        own, other = view["players"][player], view["players"][opponent]
        phase_name = PHASE_NAMES.get(view['phase'], ACTION_NAMES.get(view['phase'], '選択待ち'))
        mode = ('リプレイ  /  ' if replay_mode else 'AI観戦  /  ' if spectator else '練習  /  ' if view.get('practice') else '')
        if view.get('full_info_seen'):
            mode += '全情報閲覧済  /  '
        self.status.setText(f"{mode}Turn {view['turn']}  /  Step {view['step']}  /  P{view['turn_owner']+1} の番  /  P{view['current']+1} {phase_name}")
        if view['phase'] not in PHASE_NAMES:
            self.detail.setPlainText(ACTION_NAMES.get(view['phase'], 'カード選択') + '\n候補を選ぶとカード詳細を表示します。')
        if view["phase"] == "finished":
            self.status.setText(mode + "対戦終了 — " + ("引き分け" if view["winner"] is None else f"P{view['winner']+1} 勝利") + f" ({view['reason']})")
        elif view.get('ai_limited'):
            self.status.setText(mode+'ステップ上限（未完了）')
        self.opponent_line.setText(self.zone_summary(opponent, other))
        self.own_line.setText(self.zone_summary(player, own))
        self.row(self.opponent_bench, "相手ベンチ", other["bench"])
        self.opponent_bench.insertWidget(1, self.zone_button("トラッシュ", other["discard"]))
        self.row(self.opponent_active, "相手バトル", (other["active"],) if other["active"] else ())
        self.row(self.own_active, "自分バトル", (own["active"],) if own["active"] else ())
        self.row(self.own_bench, "自分ベンチ", own["bench"])
        self.own_bench.insertWidget(1, self.zone_button("トラッシュ", own["discard"]))
        clear_layout(self.stadium)
        self.stadium.addWidget(QLabel("スタジアム"))
        stadium_cards = [c for c in (view.get('stadium'), view.get('stadium_partner')) if c]
        stadium_cards.sort(key=lambda card: view['visible_definitions'][card].id.endswith('-right'))
        for card in stadium_cards:
            if card:
                button = self.card_button(card, width=136, height=45)
                if view['visible_definitions'][card].id.startswith('official:50411-'):
                    button.setProperty('stadium_half', True)
                    button.setText(self.name(card))
                    self.update_card_image(button, self.images.pixmap(button.property('printing_id')))
                self.stadium.addWidget(button)
        if not view.get("stadium"):
            self.stadium.addWidget(QLabel("—"))
        self.stadium.addStretch()
        clear_layout(self.hand)
        self.hand_title.setText('手札（非公開）' if own['hand'] is None else 'P'+str(player+1)+' 手札（クリックで詳細）')
        self.hand_scroll.setVisible(own['hand'] is not None)
        for card in own["hand"] or ():
            self.hand.addWidget(self.card_button(card, width=104, height=104))
        self.hand.addStretch()
        self.populate_actions()
        QTimer.singleShot(0, self.scroll_current_log)

    def scroll_current_log(self):
        if self.log.isVisible() and self.log.currentItem():
            self.log.scrollToItem(self.log.currentItem(), QListWidget.ScrollHint.EnsureVisible)

    def commit(self, *_):
        item = self.action_list.currentItem()
        if not self.session or self.view_state.get("handoff") or self.view_state.get('replay') or self.view_state.get('ai_turn') or self.view_state.get('spectator'):
            return
        if self.view_state['phase'] in BATCH_PHASES:
            self.open_batch()
            return
        if not item:
            return
        index = item.data(Qt.UserRole)
        action = self.view_state['actions'][index]
        if is_payment_batch(action):
            self.open_batch(action)
        else:
            self.submit_action(index)

    def open_batch(self, payment_action=None):
        dialog = BatchDialog(self, payment_action)
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.session.submit_batch(dialog.generation, tuple(dialog.selected), payment_action)
                self.render()
                self.start_ai_play()
        except ValueError as exc:
            QMessageBox.warning(self, '行動を実行できません', str(exc))
        finally:
            dialog.deleteLater()

    def finish_turn(self):
        index = next((i for i, a in enumerate(self.view_state['actions']) if a.kind == 'end_turn'), None)
        if index is not None:
            self.submit_action(index)

    def submit_action(self, index):
        try:
            self.session.submit(index, self.view_state["generation"])
            self.render()
            self.start_ai_play()
        except ValueError as exc:
            QMessageBox.warning(self, "行動を実行できません", str(exc))

    def preview_action(self, item, previous=None):
        if not item or not self.view_state or self.view_state.get('handoff'):
            return
        if self.view_state['phase'] == 'main':
            return
        action = self.view_state['actions'][item.data(Qt.UserRole)]
        for card in (action.card, action.target):
            if card in self.view_state['visible_definitions']:
                self.show_detail(card, filter_actions=False)
                return
        self.detail.setPlainText(self.action_text(action))
        self.detail_printing = None
        self.detail_image.clear()
        self.detail_image.hide()
        self.source.setEnabled(False)
        self.zoom.setEnabled(False)
        self.zoom.hide()

    def cached_effect_text(self, definition):
        # Read the already existing local official reference cache only.
        number = definition.id.removeprefix('official:').split('-')[0]
        if not number.isdecimal():
            return []
        path = DEFAULT_SCHEMAS.parents[1] / '.wrangler' / 'official-card-cache' / f'{number}.html'
        if not path.is_file():
            return []
        raw = path.read_text(encoding='utf-8-sig')
        box = re.search(r'<div class="RightBox-inner">(.*?)</div>\s*</div>\s*<div class="clear"', raw, re.S)
        if not box:
            return []
        return [line for p in re.findall(r'<p(?:\s[^>]*)?>(.*?)</p>', box[1], re.S)
                if (line := ' '.join(html.unescape(re.sub(r'<[^>]+>', '', p)).split()))]

    def card_detail_text(self, card, pokemon=None):
        definition = self.view_state["visible_definitions"][card]
        attacks = ((definition.attack,) if definition.attack else ()) + definition.extra_attacks
        lines = [f"{self.name(card)}   {KINDS.get(definition.kind, definition.kind)}"]
        info = self.metadata.get(definition.id, {})
        if definition.kind in ("basic", "evolution"):
            lines.append(f"HP {definition.hp} / にげる {definition.retreat} 個")
            if pokemon:
                lines.append(f"現在のにげるコスト {self.view_state['retreat_cost'][pokemon.stack[0]]} 個")
        if info.get('effects'):
            abilities = [e["name"] for e in info["effects"] if e["kind"] == "特性"]
            if abilities:
                lines.append("特性: " + " / ".join(abilities))
        lines.extend(f"{a.name}  {' '.join(TYPES.get(c,c) for c in a.typed_cost)} / {a.damage}" for a in attacks)
        if pokemon:
            lines.append(f"付属エネルギー {len(pokemon.attached)}枚: " + "、".join(self.name(c) for c in pokemon.attached))
            lines.extend(self.restriction_labels(pokemon, include_expired=True))
            if pokemon.tool:
                lines.append("どうぐ: " + self.name(pokemon.tool))
            if len(pokemon.stack)>1:
                lines.append("進化元: " + " → ".join(self.name(c) for c in pokemon.stack[:-1]))
        effect_text = self.cached_effect_text(definition)
        if effect_text:
            lines.extend(effect_text)
        elif definition.ability == "cursed_bomb":
            lines.append(f"自分をきぜつさせ、相手のポケモン1匹にダメカンを{5 if definition.id == 'official:46726' else 13}個のせる。")
        return "\n".join(lines)

    def show_detail(self, card, pokemon=None, filter_actions=True):
        if not self.view_state or self.view_state.get("handoff"):
            return
        definition = self.view_state["visible_definitions"].get(card)
        if not definition:
            return
        if filter_actions:
            self.selected_card = (card, pokemon)
            self.group.setCurrentIndex(0)
            self.populate_actions()
        self.detail.setPlainText(self.card_detail_text(card, pokemon))
        self.detail_image.clear()
        self.detail_image.hide()
        self.zoom.setEnabled(False)
        self.zoom.hide()
        self.detail_path = None
        self.detail_printing = definition.id
        self.display_detail_image(self.images.pixmap(definition.id))
        self.source_url = self.images.official_url(definition.id)
        self.source.setEnabled(bool(self.source_url))

    def display_detail_image(self, pix):
        if not pix.isNull():
            self.detail_image.setPixmap(pix.scaled(100, 138, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.detail_image.show()
            self.zoom.setEnabled(True)
            self.zoom.show()

    def open_source(self):
        if self.source_url:
            QDesktopServices.openUrl(QUrl(self.source_url))

    def zoom_image(self):
        if self.detail_printing is None or not self.view_state or self.view_state.get("handoff"):
            return
        pixmap = self.images.pixmap(self.detail_printing)
        if pixmap.isNull():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("カード画像")
        layout = QVBoxLayout(dialog)
        label = QLabel()
        label.setAlignment(Qt.AlignCenter)
        label.setPixmap(pixmap.scaled(520, 650, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        layout.addWidget(label)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(dialog.reject)
        layout.addWidget(close)
        dialog.exec()

    def select_images(self):
        directory = QFileDialog.getExistingDirectory(self, "使用許諾済み・提供画像のフォルダ")
        if directory:
            self.images.files = CardImages(directory)
            if self.session:
                self.render()


def main(snapshot, image_dir=None):
    app = QApplication.instance() or QApplication([])
    window = MatchWindow(snapshot, image_dir)
    window.show()
    return app.exec()

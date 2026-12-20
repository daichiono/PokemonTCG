"""Native PySide6 manual match board."""
import json
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap, QFontDatabase
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QVBoxLayout, QHBoxLayout,
    QGridLayout, QFrame, QLabel, QPushButton, QComboBox, QSpinBox, QListWidget, QListWidgetItem,
    QScrollArea, QLineEdit, QPlainTextEdit, QMessageBox, QDialog, QDialogButtonBox, QFileDialog,
    QSplitter)

from poketcgsim.assets.cards import CardImages
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.ui.session import ManualMatch, ACTION_NAMES, PHASE_NAMES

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
QPushButton#card { background:#223e45; border:1px solid #729d9a; padding:4px; text-align:center; }
QPushButton#card:hover { border:2px solid #9ae9d0; }
QListWidget,QPlainTextEdit,QLineEdit,QComboBox,QSpinBox { background:#0e1820; border:1px solid #425766; padding:5px; border-radius:4px; }
QListWidget::item { padding:7px; border-bottom:1px solid #273945; }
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


class MatchWindow(QMainWindow):
    def __init__(self, snapshot, image_dir=None):
        super().__init__()
        if "Meiryo UI" not in QFontDatabase.families():
            font_file = Path("C:/Windows/Fonts/meiryo.ttc")
            if font_file.is_file():
                QFontDatabase.addApplicationFont(str(font_file))
        self.snapshot = snapshot
        self.images = CardImages(image_dir) if image_dir else CardImages()
        metadata_path = DEFAULT_SCHEMAS.parent / "rules" / "official-card-metadata.json"
        self.metadata = {f'official:{c["official_id"]}':c for c in json.loads(metadata_path.read_text(encoding="utf8"))["cards"]}
        self.session = None
        self.view_state = None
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
        setup.addStretch()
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
        self.body.addWidget(board)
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
        board_layout.addWidget(heading("自分の手札（クリックで詳細）"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedHeight(132)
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
        self.actions_title = heading("合法手")
        side.addWidget(self.actions_title)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("行動・カード名で絞り込み")
        self.filter.textChanged.connect(self.populate_actions)
        side.addWidget(self.filter)
        self.action_list = QListWidget()
        self.action_list.setWordWrap(True)
        self.action_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.action_list.setTextElideMode(Qt.ElideNone)
        self.action_list.itemDoubleClicked.connect(self.commit)
        side.addWidget(self.action_list, 3)
        self.execute = QPushButton("選択した行動を実行")
        self.execute.setObjectName("primary")
        self.execute.clicked.connect(self.commit)
        side.addWidget(self.execute)
        side.addWidget(heading("カード詳細"))
        self.detail = QLabel("盤面のカードを選択してください")
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(70)
        side.addWidget(self.detail)
        self.detail_image = QLabel()
        self.detail_image.setAlignment(Qt.AlignCenter)
        self.detail_image.setMaximumHeight(138)
        side.addWidget(self.detail_image)
        self.zoom = QPushButton("登録画像を拡大")
        self.zoom.setEnabled(False)
        self.zoom.clicked.connect(self.zoom_image)
        side.addWidget(self.zoom)
        self.detail_path = None
        self.source = QPushButton("公式カード詳細を開く")
        self.source.setEnabled(False)
        self.source.clicked.connect(self.open_source)
        self.source_url = None
        side.addWidget(self.source)
        side.addWidget(heading("公開行動ログ"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        side.addWidget(self.log, 1)
        self.body.setSizes([960, 420])

    def start_match(self):
        if self.session and self.view_state and self.view_state.get("phase") != "finished":
            if QMessageBox.question(self, "新しい対戦", "現在の対戦を終了して開始しますか？") != QMessageBox.StandardButton.Yes:
                return
        try:
            session = ManualMatch(self.snapshot, (self.deck_a.currentData(), self.deck_b.currentData()),
                                  self.seed.value(), self.first.currentData())
        except ValueError as exc:
            QMessageBox.warning(self, "対戦を開始できません", str(exc))
            return
        self.session = session
        self.render()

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
            energies = [TYPES.get(self.view_state["visible_definitions"][c].energy_type, "?") for c in pokemon.attached]
            caption += "\nエネ " + (" ".join(energies) if energies else "0") + (" / 道具" if pokemon.tool else "")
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
            path = self.images.path(definition.id)
            if path:
                pixmap = QPixmap(str(path))
                if not pixmap.isNull():
                    button.setIcon(QIcon(pixmap))
                    button.setIconSize(QSize(48, 65))
        button.clicked.connect(lambda: self.show_detail(card, pokemon))
        return button

    def row(self, layout, label, pokemon):
        clear_layout(layout)
        text = QLabel(label)
        text.setFixedWidth(74)
        layout.addWidget(text)
        if label.endswith("バトル"):
            layout.addStretch()
        for p in pokemon:
            layout.addWidget(self.card_button(p.stack[-1], p, 112, 83))
        if not pokemon:
            placeholder = QLabel("—")
            placeholder.setFixedSize(112, 83)
            placeholder.setAlignment(Qt.AlignCenter)
            layout.addWidget(placeholder)
        layout.addStretch()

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

    def action_text(self, action):
        label = ACTION_NAMES.get(action.kind, action.kind)
        def describe(value):
            if value is None:
                return ""
            if value in self.view_state["visible_definitions"]:
                for owner, board in enumerate(self.view_state["players"]):
                    side = "自分" if owner == self.view_state["viewer"] else "相手"
                    if board["active"] and value in board["active"].stack:
                        return f"{self.name(value)}（{side}バトル場）"
                    for n, pokemon in enumerate(board["bench"], 1):
                        if value in pokemon.stack:
                            return f"{self.name(value)}（{side}ベンチ{n}）"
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
        details = [describe(action.card), describe(action.target)] + [describe(x) for x in action.payment]
        return label + ("\n" + "\n→ ".join(d for d in details if d) if any(details) else "")

    def populate_actions(self):
        self.action_list.clear()
        if not self.view_state or self.view_state.get("handoff"):
            self.execute.setEnabled(False)
            return
        terms = self.filter.text().casefold()
        for index, action in enumerate(self.view_state["actions"]):
            label = self.action_text(action)
            if terms and terms not in label.casefold():
                continue
            item = QListWidgetItem()
            item.setToolTip(label)
            item.setSizeHint(QSize(0, 30+22*label.count("\n")))
            item.setData(Qt.UserRole, index)
            self.action_list.addItem(item)
            row = QLabel(label)
            row.setWordWrap(True)
            row.setMargin(5)
            row.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.action_list.setItemWidget(item, row)
        self.actions_title.setText(f"合法手  {self.action_list.count()} / {len(self.view_state['actions'])}")
        self.execute.setEnabled(self.action_list.count() > 0)

    def render(self):
        view = self.session.view()
        self.view_state = view
        self.detail.setText("盤面のカードを選択してください")
        self.detail_image.clear()
        self.source.setEnabled(False)
        self.zoom.setEnabled(False)
        self.detail_path = None
        self.source_url = None
        self.filter.clear()
        if view["handoff"]:
            self.body.hide()
            for layout in (self.hand, self.opponent_bench, self.opponent_active, self.own_bench, self.own_active, self.stadium):
                clear_layout(layout)
            self.action_list.clear()
            self.log.clear()
            self.handoff.show()
            self.handoff_text.setText(f"P{view['current']+1}  {self.session.deck_names[view['current']]} の手番です")
            self.ack.setEnabled(True)
            self.status.setText("手番の引き継ぎ待ち")
            return
        self.handoff.hide()
        self.body.show()
        player = view["viewer"]
        opponent = 1-player
        own, other = view["players"][player], view["players"][opponent]
        self.status.setText(f"Turn {view['turn']}  /  Step {view['step']}  /  P{view['current']+1}  {PHASE_NAMES.get(view['phase'], '選択待ち')}")
        if view["phase"] == "finished":
            self.status.setText("対戦終了 — " + ("引き分け" if view["winner"] is None else f"P{view['winner']+1} 勝利") + f" ({view['reason']})")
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
        for card in (view.get("stadium"), view.get("stadium_partner")):
            if card:
                self.stadium.addWidget(self.card_button(card, width=136, height=35))
        if not view.get("stadium"):
            self.stadium.addWidget(QLabel("—"))
        self.stadium.addStretch()
        clear_layout(self.hand)
        for card in own["hand"] or ():
            self.hand.addWidget(self.card_button(card, width=104, height=112))
        self.hand.addStretch()
        self.populate_actions()
        self.log.setPlainText("\n".join(view["logs"]))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def commit(self, *_):
        item = self.action_list.currentItem()
        if not item or not self.session or self.view_state.get("handoff"):
            return
        try:
            self.session.submit(item.data(Qt.UserRole), self.view_state["generation"])
            self.render()
        except ValueError as exc:
            QMessageBox.warning(self, "行動を実行できません", str(exc))

    def show_detail(self, card, pokemon=None):
        if not self.view_state or self.view_state.get("handoff"):
            return
        definition = self.view_state["visible_definitions"].get(card)
        if not definition:
            return
        attacks = ((definition.attack,) if definition.attack else ()) + definition.extra_attacks
        lines = [f"{self.name(card)}   {KINDS.get(definition.kind, definition.kind)}"]
        info = self.metadata.get(definition.id, {})
        if info.get("effects"):
            abilities = [e["name"] for e in info["effects"] if e["kind"] == "特性"]
            if abilities:
                lines.append("特性: " + " / ".join(abilities))
        lines.extend(f"{a.name}  {' '.join(TYPES.get(c,c) for c in a.typed_cost)} / {a.damage}" for a in attacks)
        if pokemon:
            lines.append("付属: " + "、".join(self.name(c) for c in pokemon.attached))
            if pokemon.tool:
                lines.append("どうぐ: " + self.name(pokemon.tool))
            if len(pokemon.stack)>1:
                lines.append("進化元: " + " → ".join(self.name(c) for c in pokemon.stack[:-1]))
        self.detail.setText("\n".join(lines))
        self.detail_image.clear()
        self.zoom.setEnabled(False)
        self.detail_path = None
        path = self.images.path(definition.id)
        if path:
            pix = QPixmap(str(path))
            if not pix.isNull():
                self.detail_image.setPixmap(pix.scaled(100, 138, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                self.detail_path = path
                self.zoom.setEnabled(True)
        self.source_url = self.images.official_url(definition.id)
        self.source.setEnabled(bool(self.source_url))

    def open_source(self):
        if self.source_url:
            QDesktopServices.openUrl(QUrl(self.source_url))

    def zoom_image(self):
        if self.detail_path is None or not self.view_state or self.view_state.get("handoff"):
            return
        pixmap = QPixmap(str(self.detail_path))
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
            self.images = CardImages(directory)
            if self.session:
                self.render()


def main(snapshot, image_dir=None):
    app = QApplication.instance() or QApplication([])
    window = MatchWindow(snapshot, image_dir)
    window.show()
    return app.exec()

"""Stage choices using the controller's legal-action preview."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QLineEdit,
                               QPushButton, QVBoxLayout, QPlainTextEdit)
from poketcgsim.ui.session import ACTION_NAMES

BATCH_TITLES = {
    'poffin_search': 'なかよしポフィン — 山札からベンチへ',
    'cyan_search': 'シアノ — 山札からポケモンexを選択',
    'cipher_search': '暗号マニアの解読 — 山札の上に置く順番',
    'lantern_search': 'ぼうけんのランタン — エネルギー選択',
    'akamatsu_search': 'アカマツ — エネルギー選択',
    'gilly_search': 'ギリー — サポート・スタジアムを合計3枚まで検索',
    'hikari_search': 'ヒカリ — 進化段階別の山札検索',
    'touko_search': 'トウコ — 進化ポケモン・エネルギー検索',
    'gypso_energy': 'ジプソ — トラッシュの鋼エネルギー選択',
    'mei_energy': 'メイのはげまし — トラッシュのエネルギー選択',
    'revive_duskull': 'むかえにいく — トラッシュのヨマワル選択',
}


class BatchDialog(QDialog):
    def __init__(self, window, payment_action=None):
        super().__init__(window)
        self.window = window
        self.session = window.session
        self.generation = window.view_state['generation']
        self.payment_action = payment_action
        self.selected = []
        self.setWindowTitle('複数選択')
        self.resize(960, 600)
        layout = QVBoxLayout(self)
        phase = window.view_state['phase']
        self.cipher_order = phase == 'cipher_search'
        title = BATCH_TITLES.get(phase, ACTION_NAMES.get(phase, '対象を選択'))
        if payment_action:
            title = {'golden_flame': 'こんじきのほのお：炎エネルギーを1～2枚選択',
                     'ultra_ball': 'ハイパーボール：トラッシュする手札を2枚選択',
                     'retreat': f'にげる：トラッシュするエネルギーを{len(payment_action.payment)}枚選択'}[payment_action.kind]
        layout.addWidget(QLabel(title))
        if payment_action:
            context = window.action_text(payment_action, include_payment=False).partition('\n')[2]
            layout.addWidget(QLabel(context))
        instructions = ('1枚目が山札の一番上、2枚目がその下になります。確定前に順番を入れ替えられます。'
                        if self.cipher_order else '候補のチェック欄で複数選択できます。確定するまで対戦状態は変わりません。')
        layout.addWidget(QLabel(instructions))
        columns = QHBoxLayout()
        layout.addLayout(columns, 1)
        left = QVBoxLayout()
        right = QVBoxLayout()
        columns.addLayout(left, 1)
        columns.addLayout(right, 1)
        left.addWidget(QLabel('選択可能な候補'))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText('カード名で絞り込み')
        left.addWidget(self.filter)
        self.candidates = QListWidget()
        self.candidates.setIconSize(QSize(42, 58))
        self.candidates.setWordWrap(True)
        self.candidates.setStyleSheet('QListWidget::indicator { width:16px; height:16px; border:1px solid #86a49f; background:#263a46; border-radius:3px; } QListWidget::indicator:checked { background:#177e70; }')
        left.addWidget(self.candidates, 1)
        self.add = QPushButton('選択に追加 →')
        self.add.clicked.connect(self.add_choice)
        left.addWidget(self.add)
        self.candidates.itemDoubleClicked.connect(self.add_choice)
        self.candidates.itemChanged.connect(self.check_choice)
        self.candidates.currentItemChanged.connect(lambda item, _: self.add.setEnabled(item is not None))
        self.selected_title = QLabel()
        right.addWidget(self.selected_title)
        self.selection = QListWidget()
        self.selection.setIconSize(QSize(42, 58))
        self.selection.setWordWrap(True)
        right.addWidget(self.selection, 1)
        undo = QHBoxLayout()
        self.remove = QPushButton('選択を取り消す')
        self.remove.clicked.connect(self.undo)
        undo.addWidget(self.remove)
        self.clear = QPushButton('すべて解除')
        self.clear.clicked.connect(self.reset)
        undo.addWidget(self.clear)
        right.addLayout(undo)
        if self.cipher_order:
            self.swap_order = QPushButton('↑↓ 山札の順番を入れ替える')
            self.swap_order.clicked.connect(self.swap_cipher_order)
            right.addWidget(self.swap_order)
        details = QVBoxLayout()
        columns.addLayout(details, 1)
        details.addWidget(QLabel('カード詳細'))
        self.detail_image = QLabel()
        self.detail_image.setAlignment(Qt.AlignCenter)
        self.detail_image.setMaximumHeight(178)
        details.addWidget(self.detail_image)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        details.addWidget(self.detail, 1)
        self.detail_printing = None
        self.candidates.currentItemChanged.connect(self.preview_card)
        self.selection.currentItemChanged.connect(self.preview_card)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        cancel = QPushButton('キャンセル')
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.confirm = QPushButton('まとめて確定')
        self.confirm.setObjectName('primary')
        self.confirm.clicked.connect(self.accept)
        buttons.addWidget(self.confirm, 1)
        layout.addLayout(buttons)
        window.images.loaded.connect(self.refresh_icons)
        self.filter.textChanged.connect(self.refresh)
        self.refresh()

    def describe(self, action):
        if self.payment_action:
            card = action.payment[0]
            own = self.window.view_state['players'][action.actor]
            if self.payment_action.kind == 'retreat':
                position = f'付属エネルギー{own["active"].attached.index(card)+1}'
            else:
                position = f'手札{own["hand"].index(card)+1}'
            return f'{self.window.name(card)}（{position}）'
        label = self.window.action_text(action)
        return (label.partition('\n')[2] or label).replace('\n', '　')

    def add_item(self, listing, action, prefix=''):
        item = QListWidgetItem(prefix + self.describe(action))
        item.setData(Qt.UserRole, action)
        item.setSizeHint(QSize(0, 66))
        if listing is self.candidates:
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
        card, pokemon = self.card_for_action(action)
        definition = self.window.view_state['visible_definitions'].get(card)
        if definition:
            item.setData(Qt.UserRole+1, definition.id)
            pixmap = self.window.images.pixmap(definition.id)
            if not pixmap.isNull():
                item.setIcon(QIcon(pixmap))
        listing.addItem(item)

    def card_for_action(self, action):
        card = action.payment[0] if self.payment_action else action.card or action.target
        for board in self.window.view_state['players']:
            for pokemon in ((board['active'],) if board['active'] else ()) + board['bench']:
                if card in pokemon.stack:
                    return pokemon.stack[-1], pokemon
        return card, None

    def preview_card(self, item, previous=None):
        if not item:
            return
        card, pokemon = self.card_for_action(item.data(Qt.UserRole))
        definition = self.window.view_state['visible_definitions'].get(card)
        if not definition:
            return
        self.detail.setPlainText(self.window.card_detail_text(card, pokemon))
        self.detail_printing = definition.id
        self.detail_image.clear()
        self.update_preview_image()

    def update_preview_image(self):
        pixmap = self.window.images.pixmap(self.detail_printing)
        if not pixmap.isNull():
            self.detail_image.setPixmap(pixmap.scaled(128, 178, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def refresh_icons(self, number):
        for listing in (self.candidates, self.selection):
            for row in range(listing.count()):
                item = listing.item(row)
                printing = item.data(Qt.UserRole+1)
                if printing and printing.split(':')[-1].split('-')[0] == number:
                    item.setIcon(QIcon(self.window.images.pixmap(printing)))
        if self.detail_printing and self.detail_printing.split(':')[-1].split('-')[0] == number:
            self.update_preview_image()

    def refresh(self):
        preview = self.session.batch_preview(self.generation, tuple(self.selected), self.payment_action)
        self.candidates.clear()
        terms = self.filter.text().casefold()
        for action in preview['choices']:
            if terms in self.describe(action).casefold():
                self.add_item(self.candidates, action)
        self.selection.clear()
        for index, action in enumerate(self.selected, 1):
            prefix = ('山札の一番上（最初）\n' if index == 1 else '上から2枚目（次）\n') if self.cipher_order else f'{index}. '
            self.add_item(self.selection, action, prefix)
        self.selected_title.setText('山札の一番上からの順番' if self.cipher_order else f'選択済み：{len(self.selected)} 件（選択順）')
        self.add.setEnabled(False)
        if self.selection.count():
            self.selection.setCurrentRow(self.selection.count()-1)
        elif self.candidates.count():
            self.candidates.setCurrentRow(0)
        self.remove.setEnabled(bool(self.selected))
        self.clear.setEnabled(bool(self.selected))
        self.confirm.setEnabled(preview['can_commit'])
        if self.cipher_order:
            self.swap_order.setEnabled(len(self.selected) == 2)
            if preview['can_commit']:
                self.status.setText('一番上からこの順で置きます。順番を確認して確定してください。')
            elif self.selected:
                self.status.setText('次に、山札の上から2枚目に置くカードを選んでください。')
            else:
                self.status.setText('山札の一番上に置くカードを選んでください。')
        elif preview['can_commit']:
            self.status.setText('確定できます。さらに選択するか、まとめて確定してください。' if preview['choices'] else '選択完了。まとめて確定してください。')
        else:
            self.status.setText('必要な対象を選択してください。')

    def add_choice(self, *_):
        item = self.candidates.currentItem()
        if item:
            self.selected.append(item.data(Qt.UserRole))
            self.refresh()

    def check_choice(self, item):
        if item.checkState() == Qt.Checked:
            self.selected.append(item.data(Qt.UserRole))
            self.refresh()

    def undo(self):
        if self.selected:
            row = self.selection.currentRow()
            self.selected.pop(row if row >= 0 else -1)
            self.refresh()

    def reset(self):
        self.selected.clear()
        self.refresh()

    def swap_cipher_order(self):
        if self.cipher_order and len(self.selected) == 2:
            self.selected.reverse()
            self.refresh()

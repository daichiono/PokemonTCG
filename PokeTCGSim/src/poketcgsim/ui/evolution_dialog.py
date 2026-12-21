"""Population settings and explicit reuse of retained S9 parameter versions."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QSpinBox, QComboBox,
    QListWidget, QListWidgetItem, QLabel, QDialogButtonBox)
from poketcgsim.agents.versions import available_versions


class EvolutionDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle('S11-E 集団・交叉・過去候補の再利用')
        self.resize(700, 500)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.population = QSpinBox()
        self.population.setRange(3, 16)
        self.population.setValue(settings['population_size'])
        self.rate = QSpinBox()
        self.rate.setRange(0, 100)
        self.rate.setSuffix(' %')
        self.rate.setValue(settings['crossover_rate'])
        self.elites = QSpinBox()
        self.elites.setRange(1, self.population.value()-2)
        self.elites.setValue(settings['elites'])
        self.population.valueChanged.connect(lambda n: self.elites.setMaximum(n-2))
        self.kind = QComboBox()
        for label, value in (('一様交叉', 'uniform'), ('共通評価・デッキ別ブロック交叉', 'block'),
                             ('両方式を交互に使用', 'mixed')):
            self.kind.addItem(label, value)
        self.kind.setCurrentIndex(self.kind.findData(settings['crossover_kind']))
        for label, widget in (('集団サイズ（Aでは比較予算の計算に使用）', self.population),
            ('交叉率（Cのみ）', self.rate), ('交叉方式（Cのみ）', self.kind), ('保存する上位エリート数', self.elites)):
            form.addRow(label, widget)
        layout.addLayout(form)
        layout.addWidget(QLabel('過去候補を初期親に再利用（不足分は同じseedで生成、多すぎる場合は距離で選択）'))
        self.archive = QListWidget()
        for version in available_versions():
            if not version.startswith('s9-'):
                continue
            item = QListWidgetItem(version)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if version in settings['initial_population'] else Qt.CheckState.Unchecked)
            self.archive.addItem(item)
        layout.addWidget(self.archive, 1)
        note = QLabel('B/Cは学習勝率で集団を選抜し、エリート・検証用の親・多様な個体を保存します。正式AIの採用とは別です。')
        note.setWordWrap(True)
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.threshold = settings['diversity_threshold']

    def settings(self):
        return {'population_size': self.population.value(), 'crossover_rate': self.rate.value(),
            'crossover_kind': self.kind.currentData(), 'elites': self.elites.value(),
            'diversity_threshold': self.threshold,
            'initial_population': tuple(self.archive.item(i).text() for i in range(self.archive.count())
                if self.archive.item(i).checkState() == Qt.CheckState.Checked)}

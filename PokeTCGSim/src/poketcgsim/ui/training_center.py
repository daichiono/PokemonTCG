"""Non-modal S11 controls. Training and its workers run outside the GUI process."""
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QSpinBox,
    QCheckBox, QPushButton, QPlainTextEdit, QFileDialog, QLabel, QComboBox)

from poketcgsim.agents.optimize import SeedRange
from poketcgsim.agents.training.pipeline import TrainingConfig, read_config, read_state, report
from poketcgsim.agents.training.resources import run_training
from poketcgsim.agents.versions import available_versions, CURRENT
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS

DIRECTORY = DEFAULT_SCHEMAS.parents[1]/'PokeTCGSim/data/training_runs'


class TrainingWorker(QThread):
    progress = Signal(object)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, snapshot, directory, config, parent=None):
        super().__init__(parent)
        self.snapshot, self.directory, self.config = snapshot, directory, config
        self.requested = None

    def run(self):
        try:
            self.done.emit(run_training(self.snapshot, self.directory, self.config,
                stop_requested=lambda: self.requested, progress=self.progress.emit))
        except Exception as exc:
            self.failed.emit(str(exc))


class TrainingCenter(QDialog):
    def __init__(self, snapshot, parent=None):
        super().__init__(parent)
        self.snapshot, self.worker, self.directory, self.config = snapshot, None, None, None
        self.setWindowTitle('自己対戦学習 / AI League')
        self.resize(900, 680)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f'正式AI: {CURRENT}  /  候補の採否は学習内のみ。正式採用はレビューで決定します。'))
        deck_row = QHBoxLayout()
        self.decks = {}
        for deck in ROSTER:
            box = QCheckBox(snapshot.deck(deck).short_name)
            box.setChecked(True)
            self.decks[deck] = box
            deck_row.addWidget(box)
        layout.addLayout(deck_row)
        form = QFormLayout()
        self.fields = {}
        defaults = TrainingConfig()
        for key, label, low, high in (
            ('generations', '世代数', 1, 100), ('candidates', '各世代の候補数', 1, 100),
            ('workers', 'CPUプロセス数', 1, 61), ('max_seconds', '累積時間上限（秒）', 1, 604800),
            ('max_memory_mib', '子プロセス全体のメモリ上限（MiB）', 128, 1048576),
            ('patience', '改善なしで停止する世代数', 1, 100)):
            spin = QSpinBox()
            spin.setRange(low, high)
            spin.setValue(getattr(defaults, key))
            self.fields[key] = spin
            form.addRow(label, spin)
        self.seed_fields = {}
        for key, label in (('train', '学習'), ('validation', '検証'), ('final', '最終評価')):
            row = QHBoxLayout()
            start, count = QSpinBox(), QSpinBox()
            start.setRange(51000, 2000000000)
            count.setRange(1, 10000)
            start.setValue(getattr(defaults, key).start)
            count.setValue(getattr(defaults, key).count)
            row.addWidget(QLabel('開始seed'))
            row.addWidget(start)
            row.addWidget(QLabel('seed数（各対面×先後×両配置×League相手）'))
            row.addWidget(count)
            self.seed_fields[key] = start, count
            form.addRow(label, row)
        self.search_steps = QSpinBox()
        self.search_steps.setRange(1, 100000)
        self.search_steps.setValue(defaults.search.steps)
        form.addRow('Hybrid固定相手の探索遷移予算', self.search_steps)
        self.initial = QComboBox()
        self.initial.addItem('正式AIから開始', CURRENT)
        for v in available_versions():
            if v.startswith('s9-'):
                self.initial.addItem(v, v)
        form.addRow('開始する親AI（旧版へ戻して新規学習も可能）', self.initial)
        layout.addLayout(form)
        self.estimate = QLabel()
        self.estimate.setWordWrap(True)
        layout.addWidget(self.estimate)
        for box in self.decks.values():
            box.toggled.connect(self.update_estimate)
        for widgets in self.seed_fields.values():
            for widget in widgets:
                widget.valueChanged.connect(self.update_estimate)
        for widget in self.fields.values():
            widget.valueChanged.connect(self.update_estimate)
        self.initial.currentIndexChanged.connect(self.update_estimate)
        self.update_estimate()
        buttons = QHBoxLayout()
        self.start = QPushButton('新規学習')
        self.open = QPushButton('保存済みを開く')
        self.resume = QPushButton('保存条件で再開')
        self.pause = QPushButton('一時停止')
        self.stop = QPushButton('停止')
        for button, handler in ((self.start, self.start_new), (self.open, self.open_saved),
            (self.resume, self.launch), (self.pause, lambda: self.request('paused')),
            (self.stop, lambda: self.request('stopped'))):
            buttons.addWidget(button)
            button.clicked.connect(handler)
        layout.addLayout(buttons)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output, 1)
        self.set_running(False)

    @property
    def running(self):
        return self.worker is not None and self.worker.isRunning()

    def set_running(self, running):
        for widget in (*self.fields.values(), *self.decks.values(), self.search_steps, self.initial, self.start, self.open):
            widget.setEnabled(not running)
        for row in self.seed_fields.values():
            for widget in row:
                widget.setEnabled(not running)
        self.resume.setEnabled(not running and self.directory is not None)
        self.pause.setEnabled(running)
        self.stop.setEnabled(running)

    def update_estimate(self):
        decks = sum(box.isChecked() for box in self.decks.values())
        pairs = decks*(decks+1)//2
        generations, candidates = self.fields['generations'].value(), self.fields['candidates'].value()
        # Rejected candidates also enter the league; duplicate versions reduce this upper estimate.
        league_size = 3+(self.initial.currentData() != CURRENT)
        total = 0
        for generation in range(generations):
            opponents = league_size+generation*candidates
            total += 4*pairs*opponents*(self.seed_fields['train'][1].value()*(candidates+1)+
                                       2*self.seed_fields['validation'][1].value())
        total += 8*pairs*league_size*self.seed_fields['final'][1].value()
        self.estimate.setText(f'予定対戦数（上限目安）: {total:,}戦 + 分析用対戦。改善なし停止・資源上限で早期終了します。')

    def start_new(self):
        try:
            defaults = TrainingConfig()
            retained = () if self.initial.currentData() == CURRENT else (self.initial.currentData(),)
            self.config = replace(defaults, decks=tuple(d for d, box in self.decks.items() if box.isChecked()),
                **{k: spin.value() for k, spin in self.fields.items()},
                **{k: SeedRange(start.value(), count.value()) for k, (start, count) in self.seed_fields.items()},
                search=replace(defaults.search, steps=self.search_steps.value()), retained=retained,
                initial_parent=self.initial.currentData()).validate()
            self.directory = DIRECTORY/f's11-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}'
            self.launch()
        except (ValueError, OSError) as exc:
            self.output.setPlainText(str(exc))

    def launch(self):
        if self.running or self.directory is None:
            return
        self.worker = TrainingWorker(self.snapshot, self.directory, self.config, self)
        self.worker.progress.connect(self.update_progress)
        self.worker.done.connect(self.update_progress)
        self.worker.failed.connect(lambda text: self.output.appendPlainText('エラー: '+text))
        self.worker.finished.connect(self.finished_worker)
        self.set_running(True)
        self.worker.start()

    def request(self, status):
        if self.running:
            self.worker.requested = status
            self.output.appendPlainText('チェックポイントを保存して停止中…')

    def open_saved(self):
        directory = QFileDialog.getExistingDirectory(self, '学習フォルダ', str(DIRECTORY))
        if directory:
            try:
                config = read_config(directory)
                state = report(read_state(directory))
                self.directory, self.config = Path(directory), config
                self.update_progress(state)
                self.set_running(False)
            except (ValueError, OSError, KeyError) as exc:
                self.output.setPlainText(str(exc))

    def update_progress(self, value):
        if 'batch' in value:
            b = value['batch']
            self.output.appendPlainText(f'{value["stage"]}: {b["processed"]}/{b["requested"]}戦')
            return
        lines = [str(self.directory), f'状態: {value.get("status")} / {value.get("stage", "")}',
            f'経過: {value.get("elapsed_seconds", 0):.1f}秒 / 学習の親: {value.get("parent")}',
            'AI League（過去候補を削除せず保持）:']
        lines += [f'  {e["version"]} / {e["role"]}' for e in value.get('league', [])]
        for g in value.get('generations', []):
            lines.append(f'世代{g["index"]+1}: {g.get("selected", "候補生成中")}')
            if 'decision' in g:
                lines.append(json.dumps(g['decision'], ensure_ascii=False))
        if 'final_assessment' in value:
            lines.append('独立最終評価: '+json.dumps(value['final_assessment'], ensure_ascii=False))
        self.output.setPlainText('\n'.join(lines))

    def finished_worker(self):
        self.worker.deleteLater()
        self.worker = None
        selected = self.initial.currentData()
        for version in available_versions():
            if version.startswith('s9-') and self.initial.findData(version) < 0:
                self.initial.addItem(version, version)
        self.initial.setCurrentIndex(self.initial.findData(selected))
        self.set_running(False)

    def closeEvent(self, event):
        if self.running:
            self.hide()
            event.ignore()
        else:
            event.accept()

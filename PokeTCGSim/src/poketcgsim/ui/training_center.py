"""Non-modal S11 controls. Training and its workers run outside the GUI process."""
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QSpinBox,
    QCheckBox, QPushButton, QPlainTextEdit, QFileDialog, QLabel, QComboBox, QWidget, QScrollArea)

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
            from poketcgsim.agents.evolution.config import EvolutionConfig
            runner = run_training
            if isinstance(self.config, EvolutionConfig):
                from poketcgsim.agents.evolution.resources import run_training as evolution_run
                runner = evolution_run
            self.done.emit(runner(self.snapshot, self.directory, self.config,
                stop_requested=lambda: self.requested, progress=self.progress.emit))
        except Exception as exc:
            if self.requested:
                # An information-set comparison may report cancellation as an
                # exception; the supervisor has already committed its pause.
                try:
                    from poketcgsim.agents.evolution.pipeline import STATE as EVO_STATE, read_state as evo_state
                    state = evo_state(self.directory) if (Path(self.directory)/EVO_STATE).exists() else read_state(self.directory)
                    if state['status'] in ('paused', 'stopped'):
                        self.done.emit(report(state))
                        return
                except (ValueError, OSError, KeyError):
                    pass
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
        self.method = QComboBox()
        for label, value in (('既存方式（従来の実行・保存形式）', 'legacy'),
            ('A: 単一親の突然変異＋選択（同予算比較）', 'A'),
            ('B: 集団の突然変異＋選択', 'B'), ('C: 集団の交叉＋突然変異＋選択', 'C')):
            self.method.addItem(label, value)
        form.addRow('進化方式', self.method)
        self.evolution_settings = {'population_size': 3, 'crossover_rate': 75, 'crossover_kind': 'mixed',
            'elites': 1, 'diversity_threshold': 1, 'initial_population': ()}
        self.evolution_button = QPushButton('集団・交叉・過去候補の再利用を設定')
        self.evolution_button.clicked.connect(self.configure_evolution)
        form.addRow('S11-E', self.evolution_button)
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
        form_widget = QWidget()
        form_layout = QVBoxLayout(form_widget)
        form_layout.addLayout(form)
        scroller = QScrollArea()
        scroller.setWidgetResizable(True)
        scroller.setWidget(form_widget)
        scroller.setMinimumHeight(260)
        scroller.setMaximumHeight(460)
        layout.addWidget(scroller, 2)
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
        self.method.currentIndexChanged.connect(self.update_estimate)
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
        for widget in (*self.fields.values(), *self.decks.values(), self.search_steps, self.initial, self.start, self.open,
                       self.method, self.evolution_button):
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
            if self.method.currentData() == 'legacy':
                opponents, slots = league_size+generation*candidates, candidates+1
            else:
                opponents, slots = league_size, self.evolution_settings['population_size']+candidates
            total += 4*pairs*opponents*(self.seed_fields['train'][1].value()*slots+
                                       2*self.seed_fields['validation'][1].value())
        total += 8*pairs*league_size*self.seed_fields['final'][1].value()
        setting = self.evolution_settings
        detail = '' if self.method.currentData() == 'legacy' else f' 集団{setting["population_size"]} / 交叉{setting["crossover_rate"]}% ({setting["crossover_kind"]})。Aは同予算のため候補を集団サイズ−1件追加。'
        self.estimate.setText(f'予定対戦数（上限目安）: {total:,}戦 + 分析用対戦。{detail}')

    def configure_evolution(self):
        from poketcgsim.ui.evolution_dialog import EvolutionDialog
        dialog = EvolutionDialog(self.evolution_settings, self)
        if dialog.exec():
            self.evolution_settings = dialog.settings()
            self.update_estimate()

    def start_new(self):
        try:
            defaults = TrainingConfig()
            retained = () if self.initial.currentData() == CURRENT else (self.initial.currentData(),)
            self.config = replace(defaults, decks=tuple(d for d, box in self.decks.items() if box.isChecked()),
                **{k: spin.value() for k, spin in self.fields.items()},
                **{k: SeedRange(start.value(), count.value()) for k, (start, count) in self.seed_fields.items()},
                search=replace(defaults.search, steps=self.search_steps.value()), retained=retained,
                initial_parent=self.initial.currentData()).validate()
            if self.method.currentData() != 'legacy':
                from poketcgsim.agents.evolution.config import EvolutionConfig
                self.config = EvolutionConfig(**{**self.config.__dict__, **self.evolution_settings,
                                                 'mode': self.method.currentData()}).validate()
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
                config_reader, state_reader = read_config, read_state
                from poketcgsim.agents.evolution.pipeline import STATE as EVO_STATE
                if (Path(directory)/EVO_STATE).exists():
                    from poketcgsim.agents.evolution.pipeline import read_config as ec, read_state as es
                    config_reader, state_reader = ec, es
                config = config_reader(directory)
                state = report(state_reader(directory))
                self.directory, self.config = Path(directory), config
                self.method.setCurrentIndex(self.method.findData(getattr(config, 'mode', 'legacy')))
                if hasattr(config, 'mode'):
                    self.evolution_settings = {key: getattr(config, key) for key in self.evolution_settings}
                for key, spin in self.fields.items():
                    spin.setValue(getattr(config, key))
                for key, (start, count) in self.seed_fields.items():
                    start.setValue(getattr(config, key).start)
                    count.setValue(getattr(config, key).count)
                for deck, box in self.decks.items():
                    box.setChecked(deck in config.decks)
                self.initial.setCurrentIndex(self.initial.findData(config.initial_parent))
                self.search_steps.setValue(config.search.steps)
                self.update_estimate()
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
            lines.append(f'世代{g["index"]+1}: {g.get("proposal", g.get("selected", "候補生成中"))}')
            proposal = g.get('proposal')
            if proposal in g.get('training', {}):
                training = g['training'][proposal]['summary']['overall']
                lines.append(f'学習勝率 {training["win_rate"]:.1%} ({training["wins"]}/{training["games"]})')
                individual = value.get('individuals', {}).get(proposal, {})
                lines.append('親: '+(', '.join(individual.get('parents', [])) or '初期・保存済み版'))
            if 'validation' in g:
                v = g['validation']
                lines.append(f'検証: 候補 {v["proposal"]["overall"]["win_rate"]:.1%} / 親 {v["control"]["overall"]["win_rate"]:.1%}')
            if 'population_selected' in g:
                lines.append('集団: '+', '.join(g['population_selected']))
                lines.append('多様性: '+json.dumps(g.get('diversity', {}), ensure_ascii=False))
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

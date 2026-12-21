"""Non-modal local S8 batch control; game windows stay responsive."""
from datetime import datetime
from itertools import combinations
from pathlib import Path
import sqlite3
from uuid import uuid4

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox,
                               QSpinBox, QDoubleSpinBox, QCheckBox, QPushButton, QProgressBar,
                               QPlainTextEdit, QFileDialog, QMessageBox)

from poketcgsim.agents.versions import available_versions
from poketcgsim.simulation.batch import (BatchConfig, DEFAULT_WORKERS, MAX_WORKERS, run_batch,
                                        read_batch_config, read_batch_summary, export_batch)
from poketcgsim.storage.official_decks import ROSTER
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS


DIRECTORY = DEFAULT_SCHEMAS.parents[1]/'PokeTCGSim/data/batch_runs'


class BatchWorker(QThread):
    progress = Signal(object)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, snapshot, config, path, workers, parent=None):
        super().__init__(parent)
        self.snapshot, self.config, self.path, self.workers = snapshot, config, path, workers
        self.stop_status = None

    def request(self, status):
        self.stop_status = status

    def run(self):
        try:
            result = run_batch(self.snapshot, self.config, self.path, workers=self.workers,
                               stop_requested=lambda: self.stop_status, progress=self.progress.emit)
            self.succeeded.emit(result)
        except Exception as error:
            self.failed.emit(str(error))


class BatchWindow(QDialog):
    def __init__(self, snapshot, parent=None):
        super().__init__(parent)
        self.snapshot = snapshot
        self.worker = None
        self.path = None
        self.config = None
        self.last_summary = None
        self.setWindowTitle('高速並列自動対戦')
        self.setModal(False)
        self.resize(780, 660)
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        self.all_pairs = QCheckBox('全10対面（先攻・後攻均等）')
        self.all_pairs.setChecked(True)
        grid.addWidget(self.all_pairs, 0, 0, 1, 4)
        self.deck_a, self.deck_b = QComboBox(), QComboBox()
        for deck in ROSTER:
            for combo in (self.deck_a, self.deck_b):
                combo.addItem(snapshot.deck(deck).short_name, deck)
        self.deck_b.setCurrentIndex(1)
        self.version_a, self.version_b = QComboBox(), QComboBox()
        for version in available_versions():
            for combo in (self.version_a, self.version_b):
                from poketcgsim.agents.search.config import label
                combo.addItem(f'{label(version)} ({version})' if version.startswith('s10-') else version, version)
        self.count = QSpinBox()
        self.count.setRange(1, 100000000)
        self.count.setValue(1000)
        self.workers = QSpinBox()
        self.workers.setRange(1, MAX_WORKERS)
        self.workers.setValue(DEFAULT_WORKERS)
        self.seed = QSpinBox()
        self.seed.setRange(-2147483648, 2147483647)
        self.seed.setValue(42)
        self.step_limit = QSpinBox()
        self.step_limit.setRange(1, 1000)
        self.step_limit.setValue(1000)
        self.timeout = QDoubleSpinBox()
        self.timeout.setRange(0, 86400)
        self.timeout.setSpecialValueText('なし')
        self.timeout.setSuffix(' 秒')
        self.strategy = QComboBox()
        for label, value in (('デッキ専用', 'deck'), ('共通', 'common'), ('ランダム', 'random')):
            self.strategy.addItem(label, value)
        self.log_actions = QCheckBox('公開行動ログも保存')
        for row, pairs in enumerate(((('P1 デッキ', self.deck_a), ('P2 デッキ', self.deck_b)),
                                     (('P1 AI版', self.version_a), ('P2 AI版', self.version_b)),
                                     (('対戦数', self.count), ('CPUプロセス数', self.workers)),
                                     (('seed', self.seed), ('1戦のステップ上限', self.step_limit)),
                                     (('戦術', self.strategy), ('1戦のタイムアウト', self.timeout))), 1):
            for col, (label, widget) in enumerate(pairs):
                grid.addWidget(QLabel(label), row, col*2)
                grid.addWidget(widget, row, col*2+1)
        grid.addWidget(self.log_actions, 6, 0, 1, 4)
        layout.addLayout(grid)
        self.all_pairs.toggled.connect(self.set_pair_controls)
        self.set_pair_controls(True)
        presets = QHBoxLayout()
        for count in (100, 1000, 10000, 100000):
            button = QPushButton(f'{count:,}戦')
            button.clicked.connect(lambda checked=False, n=count: self.count.setValue(n))
            presets.addWidget(button)
        layout.addLayout(presets)
        self.presets = presets
        controls = QHBoxLayout()
        self.start_button = QPushButton('新規開始')
        self.pause_button = QPushButton('一時停止')
        self.resume_button = QPushButton('保存条件で再開')
        self.stop_button = QPushButton('停止')
        self.open_button = QPushButton('保存済みを開く')
        self.export_button = QPushButton('JSON出力')
        for button, handler in ((self.start_button, self.start_new), (self.pause_button, lambda: self.request_stop('paused')),
                                (self.resume_button, self.resume), (self.stop_button, lambda: self.request_stop('stopped')),
                                (self.open_button, self.open_saved), (self.export_button, self.export)):
            button.clicked.connect(handler)
            controls.addWidget(button)
        layout.addLayout(controls)
        self.path_label = QLabel('保存先：新規開始で自動作成します')
        self.path_label.setWordWrap(True)
        layout.addWidget(self.path_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        layout.addWidget(self.report, 1)
        self.set_running(False)

    def set_pair_controls(self, all_pairs):
        self.deck_a.setEnabled(not all_pairs)
        self.deck_b.setEnabled(not all_pairs)

    @property
    def running(self):
        return self.worker is not None and self.worker.isRunning()

    def set_running(self, running):
        for widget in (self.all_pairs, self.deck_a, self.deck_b, self.version_a, self.version_b, self.count,
                       self.workers, self.seed, self.step_limit, self.timeout, self.strategy, self.log_actions, self.start_button, self.open_button):
            widget.setEnabled(not running)
        for i in range(self.presets.count()):
            self.presets.itemAt(i).widget().setEnabled(not running)
        if not running:
            self.set_pair_controls(self.all_pairs.isChecked())
        self.pause_button.setEnabled(running)
        self.stop_button.setEnabled(running)
        self.resume_button.setEnabled(not running and self.path is not None and (self.last_summary is None or self.last_summary['remaining'] > 0))
        self.export_button.setEnabled(not running and self.path is not None)

    def make_config(self):
        pairs = tuple(combinations(ROSTER, 2)) if self.all_pairs.isChecked() else ((self.deck_a.currentData(), self.deck_b.currentData()),)
        return BatchConfig(self.count.value(), pairs, (self.version_a.currentData(), self.version_b.currentData()),
                           self.seed.value(), self.strategy.currentData(), self.step_limit.value(), self.timeout.value() or None, self.log_actions.isChecked())

    def start_new(self):
        DIRECTORY.mkdir(parents=True, exist_ok=True)
        path = DIRECTORY/f'batch-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}.ptcgbatch.sqlite3'
        self.launch(path, self.make_config())

    def launch(self, path, config):
        if self.running:
            return
        self.path, self.config = Path(path), config
        self.last_summary = None
        if not self.path.exists():
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat(f'0 / {config.total:,} 戦 (%p%)')
        self.path_label.setText(f'保存先：{self.path}')
        self.report.setPlainText('対戦を準備中…')
        self.worker = BatchWorker(self.snapshot, config, self.path, self.workers.value(), self)
        self.worker.progress.connect(self.update_progress)
        self.worker.succeeded.connect(self.update_progress)
        self.worker.failed.connect(self.failure)
        self.worker.finished.connect(self.worker_finished)
        self.set_running(True)
        self.worker.start()

    def request_stop(self, status):
        if self.running:
            self.worker.request(status)
            self.pause_button.setEnabled(False)
            self.stop_button.setEnabled(False)
            self.report.appendPlainText('実行中の対戦が終了した時点でチェックポイントを保存します。')

    def resume(self):
        if self.path and self.config:
            self.launch(self.path, self.config)

    def open_saved(self):
        path, _ = QFileDialog.getOpenFileName(self, '保存済みバッチを開く', str(DIRECTORY), 'バッチ (*.ptcgbatch.sqlite3);;SQLite (*.sqlite3)')
        if not path:
            return
        try:
            config = read_batch_config(path)
            summary = read_batch_summary(path)
            self.path, self.config = Path(path), config
            self.path_label.setText(f'保存先：{path}')
            self.all_pairs.setChecked(config.pairs == tuple(combinations(ROSTER, 2)))
            if len(config.pairs) == 1:
                for combo, deck in zip((self.deck_a, self.deck_b), config.pairs[0]):
                    combo.setCurrentIndex(combo.findData(deck))
            for combo, version in zip((self.version_a, self.version_b), config.versions):
                if combo.findData(version) < 0:
                    combo.addItem(version, version)
                combo.setCurrentIndex(combo.findData(version))
            self.count.setValue(min(config.total, self.count.maximum()))
            self.seed.setValue(max(self.seed.minimum(), min(config.seed, self.seed.maximum())))
            self.strategy.setCurrentIndex(self.strategy.findData(config.strategy))
            self.step_limit.setValue(config.step_limit)
            self.timeout.setValue(config.timeout_seconds or 0)
            self.log_actions.setChecked(config.log_actions)
            self.update_progress(summary)
            self.set_running(False)
        except (ValueError, OSError, sqlite3.Error) as error:
            self.failure(str(error))

    def export(self):
        if not self.path:
            return
        destination, _ = QFileDialog.getSaveFileName(self, 'バッチ結果JSON', str(self.path.with_suffix('.json')), 'JSON (*.json)')
        if destination:
            try:
                export_batch(self.path, destination)
                self.report.appendPlainText(f'JSON出力完了：{destination}')
            except (ValueError, OSError, sqlite3.Error) as error:
                self.failure(str(error))

    def update_progress(self, summary):
        self.last_summary = summary
        processed, requested = summary['processed'], summary['requested']
        self.progress_bar.setValue(int(100*processed/requested))
        self.progress_bar.setFormat(f'{processed:,} / {requested:,} 戦 (%p%)')
        outcomes = summary['outcomes']
        status = {'running': '実行中', 'finished': '完了', 'paused': '一時停止', 'stopped': '停止', 'error': '異常終了', 'ready': '準備済み'}.get(summary['status'], summary['status'])
        peak = summary['peak_worker_rss_bytes']
        speed = summary['matches_per_second']
        eta = summary['remaining']/speed if speed else None
        lines = [f'{status}   完走 {summary["completed"]:,} / 処理済み {processed:,}',
                 f'P1勝 {outcomes["p1_win"]:,}　P2勝 {outcomes["p2_win"]:,}　引分 {outcomes["draw"]:,}',
                 f'異常 {outcomes["error"]:,}　タイムアウト {outcomes["timeout"]:,}　ステップ上限 {outcomes["step_limit"]:,}',
                 f'速度 {speed:.2f} 戦/秒　{summary["actions_per_second"]:,.0f} 行動/秒',
                 f'経過 {summary["elapsed_seconds"]:.1f} 秒　残り推定 {eta:.1f} 秒' if eta is not None else f'経過 {summary["elapsed_seconds"]:.1f} 秒',
                 f'CPU（計測対象worker） {summary["worker_core_percent"]:.1f}% / 全論理CPU換算 {summary["worker_machine_percent"]:.1f}%',
                 f'worker最大メモリ {peak/1024**2:.1f} MiB' if peak is not None else 'worker最大メモリ 未計測', '']
        if summary.get('search_seconds') is not None:
            lines.insert(-1, f'探索時間（全worker合計） {summary["search_seconds"]:.2f} 秒')
        for row in summary['matchup_results']:
            label = ' / '.join(self.snapshot.deck(d).short_name for d in row['decks'])
            result = {'p1_win': 'P1勝', 'p2_win': 'P2勝', 'draw': '引分', 'error': '異常', 'timeout': '時間上限', 'step_limit': 'ステップ上限'}[row['outcome']]
            lines.append(f'{label}　P{row["first"]+1}先攻　{result} {row["count"]:,}')
        self.report.setPlainText('\n'.join(lines))

    def failure(self, message):
        self.report.appendPlainText('エラー：'+message)

    def worker_finished(self):
        if self.worker:
            self.worker.deleteLater()
            self.worker = None
        self.set_running(False)

    def closeEvent(self, event):
        if self.running:
            self.hide()
            event.ignore()
        else:
            event.accept()

"""AI problem browser and counterfactual report for local spectator analysis."""
from PySide6.QtCore import Qt, QThread
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QPlainTextEdit, QFileDialog,
                               QMessageBox, QProgressDialog)

from poketcgsim.agents.analysis import detect_problems, LABELS
from poketcgsim.agents.counterfactual import compare_decision
from poketcgsim.storage.problem_scenarios import save_problem, list_problems, DIRECTORY


class CompareWorker(QThread):
    def __init__(self, history, position, alternative, parent=None):
        super().__init__(parent)
        self.history, self.position, self.alternative = history, position, alternative
        self.result, self.error = None, None

    def run(self):
        try:
            self.result = compare_decision(self.history, self.position, self.alternative, cancelled=self.isInterruptionRequested)
        except Exception as error:
            self.error = error


def choose_destination(parent, history, position, category, reason, result=None):
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    path, _ = QFileDialog.getSaveFileName(parent, '問題局面を保存（学習用・非公開情報含む）', str(DIRECTORY/f'problem-{history.path[position-1].hash[:12]}.ptcgscenario.json'), '問題局面 (*.ptcgscenario.json)')
    if not path:
        return
    if not path.endswith('.ptcgscenario.json'):
        path += '.ptcgscenario.json'
    try:
        save_problem(path, history, position, category, reason, result)
    except (ValueError, OSError) as error:
        QMessageBox.warning(parent, '保存できません', str(error))


def report_text(result):
    summary = result['summary']
    lines = [f"Turn {result['turn']} / Step {result['position']}   P{result['actor']+1}",
             f"未知情報サンプル {result['requested_samples']} / 比較完走 {summary['paired_complete']} / 未完了 {summary['paired_incomplete']} / 棄却 {result['rejected_samples']}",
             '登録レシピ・公開盤面・本人の手札・公開された手札・既知の山札上を条件に再サンプリング。',
             '勝率は有限サンプルの推定値。後続AIの戦術と仮定に依存します。', '']
    for label, key in (('採用手', 'original'), ('代替手', 'alternative')):
        values = summary[key]
        action = result[f'{key}_action']
        from poketcgsim.ui.session import ACTION_NAMES
        detail = result.get(f'{key}_detail', {})
        from poketcgsim.ui.session import _card_names
        names = [detail['attack']] if detail.get('attack') else []
        names.extend(_card_names().get(p, p) for p in detail.get('printings', ()))
        lines.append(f"{label}  {ACTION_NAMES.get(action['kind'], action['kind'])} {' / '.join(names)}")
        if values['win_rate'] is None:
            lines.append('  完走したペアがありません')
            continue
        low, high = values['win_interval_95']
        lines.extend((f"  {values['wins']}勝 {values['losses']}敗 {values['draws']}引分  勝率 {values['win_rate']:.1%} (95% Wilson {low:.1%}–{high:.1%})",
                      f"  平均取得サイド {values['mean_prizes_taken']:.2f} / 被取得 {values['mean_prizes_lost']:.2f}",
                      f"  初回攻撃 Turn {values['mean_first_attack_turn'] if values['mean_first_attack_turn'] is not None else '未観測'} ({values['attack_observed']}件)"))
    if summary['win_rate_difference'] is not None:
        lines.append(f"\n代替手の勝率差 {summary['win_rate_difference']*100:+.1f} pt")
        interval = summary.get('paired_difference_interval_95_hoeffding')
        if interval:
            lines.append(f"ペア差の保守的95%範囲 {interval[0]*100:+.1f}〜{interval[1]*100:+.1f} pt")
        lines.append(f"取得サイド差 {summary['mean_prizes_taken_difference']:+.2f} / 被取得差 {summary['mean_prizes_lost_difference']:+.2f}")
        if summary['mean_first_attack_turn_difference'] is not None:
            lines.append(f"初回攻撃Turn差 {summary['mean_first_attack_turn_difference']:+.2f}（両方で攻撃 {summary['paired_attack_observed']}件）")
    return '\n'.join(lines)


def show_comparison(parent, history, position, alternative, category='manual', reason='手動比較'):
    progress = QProgressDialog('未知情報を再構成して代替手を比較中…', 'キャンセル', 0, 0, parent)
    progress.setWindowModality(Qt.WindowModal)
    progress.setMinimumDuration(0)
    worker = CompareWorker(history, position, alternative, parent)
    worker.finished.connect(progress.accept)
    progress.canceled.connect(worker.requestInterruption)
    worker.start()
    if worker.isRunning():
        progress.exec()
    worker.wait()
    if worker.error:
        if not worker.isInterruptionRequested():
            QMessageBox.warning(parent, '比較できません', str(worker.error))
        worker.deleteLater()
        return
    result = worker.result
    worker.deleteLater()
    dialog = QDialog(parent)
    dialog.setWindowTitle('反実仮想比較結果')
    layout = QVBoxLayout(dialog)
    report = QPlainTextEdit(report_text(result))
    report.setReadOnly(True)
    layout.addWidget(report)
    row = QHBoxLayout()
    save = QPushButton('問題局面と比較を保存')
    save.clicked.connect(lambda: choose_destination(dialog, history, position, category, reason, result))
    close = QPushButton('閉じる')
    close.clicked.connect(dialog.accept)
    row.addWidget(save)
    row.addStretch()
    row.addWidget(close)
    layout.addLayout(row)
    dialog.resize(760, 450)
    dialog.exec()


class ProblemBrowser(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.history = window.session.history
        self.problems = detect_problems(self.history)
        self.setWindowTitle('AI対戦分析・問題候補')
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f'{len(self.problems)}件の問題候補・状況。敗北だけを根拠に悪手認定しません。'))
        self.listing = QListWidget()
        self.listing.setWordWrap(True)
        for i, p in enumerate(self.problems):
            item = QListWidgetItem(f'Turn {p.turn} / Step {p.position} / P{p.actor+1}　{LABELS[p.category]}\n{p.reason}')
            item.setData(Qt.UserRole, i)
            self.listing.addItem(item)
        layout.addWidget(self.listing, 1)
        row = QHBoxLayout()
        for label, slot in (('判断へ移動', self.jump), ('代替手を比較', self.compare), ('問題局面を保存', self.save), ('直前から人間介入', self.intervene), ('閉じる', self.reject)):
            button = QPushButton(label)
            button.clicked.connect(slot)
            row.addWidget(button)
        layout.addLayout(row)
        library = QPushButton('保存済み問題局面一覧')
        library.clicked.connect(self.open_library)
        layout.addWidget(library)
        self.resize(900, 540)

    def selected(self):
        item = self.listing.currentItem()
        return self.problems[item.data(Qt.UserRole)] if item else None

    def jump(self):
        if (problem := self.selected()):
            self.accept()
            self.window.seek_replay(problem.position)

    def compare(self):
        if (problem := self.selected()) and problem.alternative is not None:
            show_comparison(self, self.history, problem.position, problem.alternative, problem.category, problem.reason)
        else:
            QMessageBox.information(self, '比較候補', '代替手が記録された問題候補を選択してください。')

    def save(self):
        if (problem := self.selected()):
            choose_destination(self, self.history, problem.position, problem.category, problem.reason)

    def intervene(self):
        if (problem := self.selected()):
            self.accept()
            self.window.seek_replay(problem.position-1)
            self.window.intervene_or_resume()

    def open_library(self):
        items = list_problems()
        dialog = QDialog(self)
        dialog.setWindowTitle('保存済み問題局面')
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(f'{DIRECTORY}  ({len(items)}件)'))
        listing = QListWidget()
        for i, record in enumerate(items):
            item = QListWidgetItem(f"{record['path'].name}　{LABELS.get(record['category'], record['category'])}　Step {record['step']}\n{record['reason']}")
            item.setData(Qt.UserRole, i)
            listing.addItem(item)
        layout.addWidget(listing)
        button = QPushButton('選択した局面を開く')
        def open_selected():
            item = listing.currentItem()
            if item:
                record = items[item.data(Qt.UserRole)]
                dialog.accept()
                self.accept()
                self.window.run_replay_io('load', str(record['path']))
        button.clicked.connect(open_selected)
        layout.addWidget(button)
        dialog.resize(760, 400)
        dialog.exec()

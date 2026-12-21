"""Replay file validation and writing outside the Qt GUI thread."""
from PySide6.QtCore import QThread
from pathlib import Path
from poketcgsim.ui.session import ManualMatch


class ReplayFileWorker(QThread):
    def __init__(self, operation, path, session, parent=None):
        super().__init__(parent)
        self.operation = operation
        self.path = path
        self.session = session
        self.result = None
        self.error = None

    def run(self):
        try:
            if self.operation == 'save':
                self.session.save_replay(self.path, self.isInterruptionRequested)
            elif Path(self.path).name.endswith('.ptcgscenario.json'):
                from poketcgsim.storage.problem_scenarios import load_problem
                _, history = load_problem(self.path, self.isInterruptionRequested)
                self.result = ManualMatch.from_history(history)
            else:
                self.result = ManualMatch.from_replay(self.path, self.isInterruptionRequested)
        except Exception as error:
            self.error = error

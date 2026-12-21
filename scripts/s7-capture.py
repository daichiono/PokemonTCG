"""Review screenshots of actual S7 analysis dialogs."""
import os
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from poketcgsim.agents.analysis import detect_problems
from poketcgsim.simulation.ai_match import run_ai_match
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.ui.analysis_dialog import show_comparison
from poketcgsim.ui.desktop import MatchWindow

root = Path(__file__).resolve().parents[1]
output = root/'PokeTCGSim/test-results'
snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
match, _ = run_ai_match(snapshot, ('rayquaza', 'dragapult'), seed=42, policy='baseline')
problem = next(p for p in detect_problems(match.history) if p.alternative is not None and match.history.path[p.position-1].state.phase == 'main')
app = QApplication([])
window = MatchWindow(snapshot)
window.images.online = False
window.session = match
window.mode.setCurrentIndex(1)
window.resize(1440, 900)
window.show()
match.seek(problem.position)
match.set_full_info(True)
window.render()
app.processEvents()


def capture_modal(title, filename):
    timer = QTimer(window)
    timer.setInterval(50)
    def capture():
        modal = app.activeModalWidget()
        if modal and title in modal.windowTitle():
            assert modal.grab().save(str(output/filename))
            modal.accept()
            timer.stop()
    timer.timeout.connect(capture)
    timer.start()
    return timer


timer = capture_modal('問題候補', 's7-problem-browser.png')
window.show_problem_browser()
timer.stop()
timer = capture_modal('AI判断ログ', 's7-decision-inspector.png')
window.show_ai_decision()
timer.stop()
timer = capture_modal('反実仮想比較結果', 's7-counterfactual.png')
show_comparison(window, match.history, problem.position, problem.alternative, problem.category, problem.reason)
timer.stop()
window.close()
print('S7 analysis screenshots captured')

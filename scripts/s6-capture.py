"""Capture observation, decision log and practice screens; save a local AI sample."""
import os
import time
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.ui.session import ManualMatch
from poketcgsim.ui.desktop import MatchWindow

snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')
session = ManualMatch(snapshot, ('rayquaza', 'dragapult'), 42, controllers=('ai', 'ai'))
start = time.perf_counter()
while session.can_ai_step:
    session.ai_step()
    entry = session.history.current
    if entry.state.turn >= 4 and entry.state.phase == 'main' and entry.decision and len(entry.decision.candidates) >= 2:
        break
assert session.history.current.decision
partial_time = time.perf_counter()-start
output = Path(__file__).resolve().parents[1] / 'PokeTCGSim/test-results'
output.mkdir(parents=True, exist_ok=True)
app = QApplication([])
window = MatchWindow(snapshot)
window.session = session
window.mode.setCurrentIndex(1)
window.deck_a.setCurrentIndex(3)
window.deck_b.setCurrentIndex(4)
window.resize(1440, 900)
window.show()


def capture(name):
    window.render()
    deadline = time.monotonic()+30
    while window.images.pending and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.03)
    app.processEvents()
    window.grab().save(str(output/name))


capture('s6-spectator-1440.png')
window.full_info_toggle.setChecked(True)
capture('s6-spectator-detail-1440.png')


def capture_dialog():
    dialog = app.activeModalWidget()
    dialog.grab().save(str(output/'s6-ai-decision.png'))
    dialog.reject()


QTimer.singleShot(0, capture_dialog)
window.show_ai_decision()
window.full_info_toggle.setChecked(False)
window.resize(1280, 720)
capture('s6-spectator-1280.png')
assert window.size().width() == 1280 and window.size().height() == 720
start = time.perf_counter()
while session.can_ai_step:
    session.ai_step()
elapsed = partial_time+time.perf_counter()-start
assert session.history.current.state.phase == 'finished'
capture('s6-ai-finished.png')
sample = output/'s6-ai-sample.ptcgreplay.json'
start = time.perf_counter()
session.save_replay(sample)
save_time = time.perf_counter()-start
start = time.perf_counter()
loaded = ManualMatch.from_replay(sample)
load_time = time.perf_counter()-start
assert loaded.history.current == session.history.current
print(f'AI match: {session.history.current.state.step} steps, {elapsed:.3f}s; save {save_time:.3f}s; '
      f'validated load {load_time:.3f}s; file {sample.stat().st_size} bytes', flush=True)

practice = ManualMatch(snapshot, ('water', 'lucario'), 42, first=1, controllers=('human', 'ai'))
while practice.history.current.state.phase != 'main' or practice.current != 0:
    if practice.can_ai_step:
        practice.ai_step()
    else:
        view = practice.view()
        actions = view['actions']
        kind = 'setup_active' if view['phase'] == 'setup_active' else 'setup_done' if view['phase'] == 'setup_bench' else 'bonus' if view['phase'] == 'bonus' else 'end_turn'
        practice.submit(next(i for i, a in enumerate(actions) if a.kind == kind), view['generation'])
window.session = practice
window.mode.setCurrentIndex(2)
window.deck_a.setCurrentIndex(0)
window.deck_b.setCurrentIndex(2)
window.first.setCurrentIndex(1)
window.resize(1440, 900)
capture('s6-practice-1440.png')
assert window.view_state['players'][1]['hand'] is None and window.view_state['players'][0]['hand'] is not None
window.close()
print('Spectator, full-information decision log, 1280 and practice screenshots captured', flush=True)

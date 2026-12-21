"""Capture the S6 review corrections using actual confirmed card definitions."""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'PokeTCGSim/tests'))
from PySide6.QtWidgets import QApplication
from poketcgsim.ui.desktop import MatchWindow
from poketcgsim.simulation.ai_match import run_ai_match
from test_s5 import SNAPSHOT, scenario, submit

app = QApplication([])
window = MatchWindow(SNAPSHOT)
window.resize(1440, 900)
window.show()
output = root / 'PokeTCGSim/test-results'


def capture(name):
    window.render()
    deadline = time.monotonic() + 25
    while window.images.pending and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.03)
    app.processEvents()
    assert window.grab().save(str(output / name))


match = scenario(('rayquaza', 'dragapult'), ({'active': ['50396'], 'energy': ['50609'], 'bench': [['48543']],
    'hand': ['49354', '48300', '50411-left', '50411-right']}, {'active': ['46779']}))
submit(match, 'attach_tool')
submit(match, 'stadium_play')
window.session = match
window.deck_a.setCurrentIndex(window.deck_a.findData('rayquaza'))
window.deck_b.setCurrentIndex(window.deck_b.findData('dragapult'))
capture('s6-review-attachments.png')
move = next(a for a in window.view_state['actions'] if a.kind == 'energy_switch')
assert '移動元' in window.action_text(move) and '移動先' in window.action_text(move)
submit(match, 'energy_switch')
capture('s6-review-energy-move.png')
ai, report = run_ai_match(SNAPSHOT, ('rayquaza', 'dragapult'))
assert report['completed']
step = next(i for i, entry in enumerate(ai.history.path) if entry.action and entry.action.kind == 'attack')
ai.seek(step)
window.session = ai
window.mode.setCurrentIndex(1)
capture('s6-review-attack-replay.png')
assert 'ワザ：' in ai.timeline()['steps'][step]['label']
window.close()
print('S6 review screens captured')

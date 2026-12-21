"""Capture attack prohibition in a reproducible Palafin match timeline."""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'PokeTCGSim/tests'))
from PySide6.QtWidgets import QApplication
from poketcgsim.ui.desktop import MatchWindow
from test_s5 import SNAPSHOT, scenario, submit

app = QApplication([])
window = MatchWindow(SNAPSHOT)
window.resize(1440, 900)
window.session = match = scenario(('water', 'rayquaza'), ({'active': ['46705', '48932'], 'energy': ['47905'], 'bench': [['49653']]}, {'active': ['50396']}))
window.deck_a.setCurrentIndex(window.deck_a.findData('water'))
window.deck_b.setCurrentIndex(window.deck_b.findData('rayquaza'))
window.show()
output = root/'PokeTCGSim/test-results'


def capture(name):
    window.render()
    p = match._state.players[0].active
    window.show_detail(p.stack[-1], p, filter_actions=False)
    deadline = time.monotonic()+20
    while window.images.pending and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.03)
    app.processEvents()
    assert window.grab().save(str(output/name))


submit(match, 'attack')
match.seek(match.history.position)
capture('s6-restriction-next-turn.png')
match.resume()
submit(match, 'end_turn')
match.seek(match.history.position)
capture('s6-restriction-current-turn.png')
window.resize(1280, 720)
capture('s6-restriction-1280.png')
window.close()
print('Attack restriction screenshots captured')

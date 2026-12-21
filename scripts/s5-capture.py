"""Generate a deterministic S5 sample and capture public replay screens."""
import os
import time
from pathlib import Path
from random import Random

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.rules.engine import legal_actions
from poketcgsim.ui.session import ManualMatch
from poketcgsim.ui.desktop import MatchWindow

snapshot = load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json')
session = ManualMatch(snapshot, ('water', 'lucario'), 42)
rng = Random(81)


def move(match, action=None):
    if match.needs_handoff:
        match.acknowledge()
    view = match.view()
    choices = view['actions']
    if action is None:
        priority = ('attack', 'evolve', 'rare_candy', 'attach', 'bench')
        pool = next((tuple(a for a in choices if a.kind == kind) for kind in priority if any(a.kind == kind for a in choices)), choices)
        action = rng.choice(pool)
    match.submit(choices.index(action), view['generation'])


begin = time.perf_counter()
for _ in range(1000):
    if session._state.phase == 'finished':
        break
    move(session)
assert session._state.phase == 'finished'
played = time.perf_counter()-begin
main_path = session.history.path
main_hash = main_path[-1].hash
fork_position = next(i for i, entry in enumerate(main_path[:-1])
                     if entry.state.turn >= 3 and entry.state.phase == 'main' and len(legal_actions(entry.state)) > 1)
original = main_path[fork_position+1].action
alternatives = [a for a in legal_actions(main_path[fork_position].state) if a != original]
alternative = next((a for a in alternatives if a.kind == 'end_turn'), alternatives[0])
session.seek(fork_position)
session.resume()
move(session, alternative)
assert session.history.branch_id != 'main'
child = session.history.branch_id
for _ in range(4):
    if session._state.phase == 'finished':
        break
    move(session)
assert session.history.nodes[session.history.branches['main'].snapshots[-1]].hash == main_hash
session.seek(session.history.position)
output = Path(__file__).resolve().parents[1] / 'PokeTCGSim/test-results'
output.mkdir(parents=True, exist_ok=True)
file = output/'s5-sample.ptcgreplay.json'
begin = time.perf_counter()
session.save_replay(file)
saved = time.perf_counter()-begin
begin = time.perf_counter()
loaded = ManualMatch.from_replay(file)
restored = time.perf_counter()-begin
assert loaded.history.current.hash == session.history.current.hash
print(f'Main: {len(main_path)-1} steps; fork: Step {main_path[fork_position].state.step}; '
      f'branches: {len(loaded.history.branches)}; snapshots: {len(loaded.history.nodes)}; '
      f'play: {played:.3f}s; save: {saved:.3f}s; validate/load: {restored:.3f}s; bytes: {file.stat().st_size}', flush=True)

app = QApplication([])
window = MatchWindow(snapshot)
window.session = loaded
window.deck_a.setCurrentIndex(0)
window.deck_b.setCurrentIndex(2)
window.seed.setValue(42)
window.resize(1440, 900)
window.show()


def capture(filename):
    window.render()
    deadline = time.monotonic()+25
    while window.images.pending and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.03)
    app.processEvents()
    window.grab().save(str(output/filename))


loaded.switch_branch('main')
loaded.seek(fork_position)
capture('s5-rewind-main-1440.png')
loaded.switch_branch(child)
loaded.seek(len(loaded.history.branch.snapshots)-1)
capture('s5-branch-1440.png')
window.resize(1280, 720)
app.processEvents()
capture('s5-branch-1280.png')
assert window.size().width() == 1280 and window.size().height() == 720
window.close()
print('Replay screens captured at 1440x900 and 1280x720', flush=True)

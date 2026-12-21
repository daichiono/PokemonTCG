"""Capture three reproducible S4 multiple-selection dialogs."""
import os
import sys
import time
from dataclasses import replace
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'PokeTCGSim/tests'))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.ui.batch_dialog import BatchDialog
from poketcgsim.ui.desktop import MatchWindow
from test_s4_batch import batch_fixture

app = QApplication([])
window = MatchWindow(load_snapshot(DEFAULT_SCHEMAS.parent / 'seed/dashboard.json'))
window.images.online = '--offline' not in sys.argv
window.resize(1440, 900)
window.show()
output = root / 'PokeTCGSim/test-results'
output.mkdir(parents=True, exist_ok=True)

for effect, count, filename in (
    ('golden_flame', 2, 's4-batch-golden-flame.png'),
    ('poffin_search', 1, 's4-batch-search.png'),
    ('gypso_energy', 2, 's4-batch-recovery.png'),
    ('cipher_search', 2, 's4-batch-cipher.png'),
):
    window.session = batch_fixture(effect)
    window.render()
    golden = next((a for a in window.view_state['actions'] if a.kind == 'golden_flame'), None) if effect == 'golden_flame' else None
    dialog = BatchDialog(window, golden)
    dialog.show()
    for position in range(count):
        row = 0
        if effect == 'cipher_search' and position == 1:
            first_name = window.name(dialog.selected[0].card)
            row = next(i for i in range(dialog.candidates.count())
                       if window.name(dialog.candidates.item(i).data(Qt.UserRole).card) != first_name)
        dialog.candidates.item(row).setCheckState(Qt.Checked)
    deadline = time.monotonic() + 30
    while window.images.pending and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.03)
    app.processEvents()
    assert dialog.selection.count() == count and dialog.confirm.isEnabled()
    if window.images.online and dialog.detail_image.pixmap().isNull():
        raise RuntimeError('Card preview image could not be loaded')
    dialog.grab().save(str(output / filename))
    dialog.reject()
    dialog.deleteLater()
    app.processEvents()
    print(f'{effect}: {count} selections, preview saved', flush=True)

# Use the real Rayquaza/Lucario card pool to verify attached-energy artwork.
window.session = batch_fixture('retreat')
window.deck_a.setCurrentIndex(3)
window.deck_b.setCurrentIndex(2)
window.seed.setValue(81)
state = window.session._state
for owner, board in enumerate(state.players):
    pokemon = board.bench[0] if owner == 0 else board.active
    energies = tuple(c for c in board.deck if state.definition(c).kind == 'energy')[:2]
    updated = replace(pokemon, attached=pokemon.attached+energies)
    remaining = tuple(c for c in board.deck if c not in energies)
    changes = {'deck': remaining}
    if owner == 0:
        changes['bench'] = (updated,)+board.bench[1:]
        changes['hand'] = remaining[:5]
        changes['deck'] = remaining[5:]
    else:
        changes['active'] = updated
    state = state.board(owner, replace(board, **changes))
window.session._state = state
window.session._reset_history()
window.render()
active = state.players[0].active
window.show_detail(active.stack[-1], active)
deadline = time.monotonic() + 30
while window.images.pending and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.03)
app.processEvents()
window.grab().save(str(output / 's4-energy-board-1440.png'))
window.resize(1280, 720)
app.processEvents()
assert window.size().height() == 720
window.grab().save(str(output / 's4-energy-board-1280.png'))
print('Attached energy board captured at 1440 and 1280', flush=True)
window.close()

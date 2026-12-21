"""Capture a reproducible manual board state for local review."""
import os
import sys
import time
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.ui.desktop import MatchWindow

app = QApplication([])
window = MatchWindow(load_snapshot(DEFAULT_SCHEMAS.parent/"seed"/"dashboard.json"))
def wait_for_images(seconds=90):
    deadline = time.monotonic() + seconds
    while window.images.pending and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.03)

if '--verify-images' in sys.argv:
    for number in window.images.links:
        window.images.pixmap(f'official:{number}')
    wait_for_images()
    print(f'Official images decoded: {len(window.images.pixmaps)}/{len(window.images.links)}; '
          f'failed: {sorted(window.images.failed)}; pending: {sorted(window.images.pending)}', flush=True)
    if len(window.images.pixmaps) != len(window.images.links):
        raise SystemExit(1)
window.deck_a.setCurrentIndex(2)
window.deck_b.setCurrentIndex(4)
window.seed.setValue(81)
window.resize(1440, 900)
window.show()
window.start_match()
for _ in range(45):
    if window.view_state["handoff"]:
        window.acknowledge()
        continue
    view = window.view_state
    if view["phase"] == "main" and view["turn"] >= 2:
        break
    actions = view["actions"]
    if view["phase"] == "setup_active":
        kind = "setup_active"
    elif view["phase"] == "setup_bench":
        kind = "bench" if any(a.kind=="bench" for a in actions) else "setup_done"
    elif view["phase"] == "bonus":
        kind = "bonus"
    else:
        kind = "end_turn"
    index = next(i for i,a in enumerate(actions) if a.kind == kind)
    window.action_list.setCurrentRow(next(row for row in range(window.action_list.count())
                                          if window.action_list.item(row).data(256) == index))
    window.commit()
    app.processEvents()
view = window.view_state
if view["phase"] == "main":
    active = view["players"][view["viewer"]]["active"]
    window.show_detail(active.stack[-1], active)
if '--wait-images' in sys.argv:
    wait_for_images()
    if window.detail_image.pixmap().isNull():
        raise SystemExit('Visible card image failed to display')
app.processEvents()
output = Path("PokeTCGSim/test-results")
output.mkdir(parents=True, exist_ok=True)
window.grab().save(str(output/"s4-desktop-1440.png"))
window.resize(1280, 720)
app.processEvents()
window.grab().save(str(output/"s4-desktop-1280.png"))
window.resize(1440, 900)
window.clear_card_selection()
view = window.view_state
poffin = next((i for i, action in enumerate(view['actions']) if action.kind == 'poffin'), None)
if poffin is not None:
    window.submit_action(poffin)
    candidate = next((row for row in range(window.action_list.count())
                      if window.view_state['actions'][window.action_list.item(row).data(256)].card), None)
    if candidate is not None:
        window.action_list.setCurrentRow(candidate)
        if '--wait-images' in sys.argv:
            wait_for_images()
        app.processEvents()
        window.grab().save(str(output/'s4-desktop-search.png'))
print("captured", window.view_state["phase"], window.view_state.get("turn"), window.size())
window.close()

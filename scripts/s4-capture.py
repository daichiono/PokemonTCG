"""Capture a reproducible manual board state for local review."""
import os
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.ui.desktop import MatchWindow

app = QApplication([])
window = MatchWindow(load_snapshot(DEFAULT_SCHEMAS.parent/"seed"/"dashboard.json"))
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
    window.action_list.setCurrentRow(index)
    window.commit()
    app.processEvents()
view = window.view_state
if view["phase"] == "main":
    active = view["players"][view["viewer"]]["active"]
    window.show_detail(active.stack[-1], active)
app.processEvents()
output = Path("test-results")
output.mkdir(exist_ok=True)
window.grab().save(str(output/"s4-desktop-1440.png"))
window.resize(1280, 720)
app.processEvents()
window.grab().save(str(output/"s4-desktop-1280.png"))
print("captured", window.view_state["phase"], window.view_state.get("turn"), window.size())
window.close()

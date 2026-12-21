"""Capture the non-modal S8 control while a real Windows batch is running."""
import os
import time
from pathlib import Path
from uuid import uuid4


def main():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    from poketcgsim.simulation.batch import BatchConfig
    from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
    from poketcgsim.ui.desktop import MatchWindow

    root = Path(__file__).resolve().parents[1]
    output = root/'PokeTCGSim/test-results'
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    app = QApplication([])
    window = MatchWindow(snapshot)
    window.images.online = False
    window.resize(1440, 900)
    window.show()
    window.start_match()
    window.acknowledge()
    window.open_batch_window()
    batch = window.batch_window
    batch.count.setValue(100)
    batch.workers.setValue(4)
    path = output/f's8-ui-{uuid4().hex[:8]}.ptcgbatch.sqlite3'
    config = batch.make_config()
    batch.launch(path, config)
    captured = False
    deadline = time.monotonic()+120
    while batch.worker is not None and time.monotonic() < deadline:
        app.processEvents()
        if not captured and batch.last_summary and 0 < batch.last_summary['processed'] < config.total:
            assert batch.grab().save(str(output/'s8-batch-running.png'))
            assert window.grab().save(str(output/'s8-game-during-batch.png'))
            captured = True
        time.sleep(.02)
    assert batch.worker is None and batch.last_summary['processed'] == config.total and captured
    assert batch.grab().save(str(output/'s8-batch-finished.png'))
    batch.close()
    window.close()
    app.processEvents()
    print('S8 parallel progress and finished screenshots captured')


if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    main()

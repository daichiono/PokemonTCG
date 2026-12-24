"""Windows checkpoint replacement: real denied-delete handle, bounded retry."""
import ctypes
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
from s12_atomic import write_json


@unittest.skipUnless(sys.platform == 'win32', 'Windows sharing semantics')
class AtomicCheckpointTests(unittest.TestCase):
    def lock(self, path):
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.CreateFileW.restype = ctypes.c_void_p
        api.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_ulong, ctypes.c_ulong,
                                   ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_void_p]
        api.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = api.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        return api, handle

    def test_denied_replace_retries_until_reader_releases(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'progress.json'
            write_json(path, {'completed': 3})
            api, handle = self.lock(path)
            thread = threading.Thread(target=lambda: (time.sleep(.15), api.CloseHandle(handle)))
            thread.start()
            try:
                write_json(path, {'completed': 4})
            finally:
                thread.join()
            self.assertEqual(json.loads(path.read_text()), {'completed': 4})
            self.assertEqual(list(Path(folder).glob('*.tmp')), [])

    def test_timeout_preserves_last_valid_checkpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'progress.json'
            write_json(path, {'completed': 3})
            api, handle = self.lock(path)
            try:
                with self.assertRaises(PermissionError):
                    write_json(path, {'completed': 4}, retry_seconds=.05)
                self.assertEqual(json.loads(path.read_text()), {'completed': 3})
            finally:
                api.CloseHandle(handle)
            self.assertEqual(list(Path(folder).glob('*.tmp')), [])

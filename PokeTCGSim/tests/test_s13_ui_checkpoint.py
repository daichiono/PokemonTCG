"""Product checkpoint sharing failures and local comparison controls."""
import ctypes
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from poketcgsim.storage.checkpoint import write_json
from poketcgsim.ui.version_comparison import VersionComparisonWindow
from poketcgsim.ui.desktop import STYLE


class ProductCheckpointTests(unittest.TestCase):
    def lock(self,path):
        api=ctypes.WinDLL('kernel32',use_last_error=True)
        api.CreateFileW.restype=ctypes.c_void_p
        api.CreateFileW.argtypes=[ctypes.c_wchar_p,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_void_p,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_void_p]
        api.CloseHandle.argtypes=[ctypes.c_void_p]
        handle=api.CreateFileW(str(path),0x80000000,1,None,3,0,None)
        self.assertNotEqual(handle,ctypes.c_void_p(-1).value)
        return api,handle

    def test_temporary_Windows_reader_denial_retries_and_cleans(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'progress.json';write_json(p,{'done':1})
            api,handle=self.lock(p)
            thread=threading.Thread(target=lambda:(time.sleep(.1),api.CloseHandle(handle)));thread.start()
            try:write_json(p,{'done':2})
            finally:thread.join()
            self.assertEqual(json.loads(p.read_text()),{'done':2})
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def test_permanent_reader_denial_retains_last_checkpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'progress.json';write_json(p,{'done':1})
            api,handle=self.lock(p)
            try:
                with self.assertRaises(PermissionError):write_json(p,{'done':2},retry_seconds=.05)
                self.assertEqual(json.loads(p.read_text()),{'done':1})
            finally:api.CloseHandle(handle)
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])


class ComparisonUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/meiryo.ttc')

    def setUp(self):
        self.window=VersionComparisonWindow();self.window.setStyleSheet(STYLE);self.addCleanup(self.window.close)

    def choose_water(self):
        w=self.window;w.family.setCurrentIndex(w.family.findData('water'))
        for listing,chosen in ((w.ais,{'s6-heuristic-2'}),(w.opponents,{'water-v1.0'})):
            for i in range(listing.count()):
                item=listing.item(i);item.setCheckState(Qt.Checked if item.data(Qt.UserRole) in chosen else Qt.Unchecked)
        w.opponent_ai.setCurrentIndex(w.opponent_ai.findData('s6-heuristic-2'))
        w.seeds.setValue(1);w.seed.setValue(4044200)

    def test_version_selection_unconfirmed_scope_and_invalid_pair(self):
        w=self.window;w.family.setCurrentIndex(w.family.findData('lucario'))
        self.assertEqual((w.before.currentData(),w.after.currentData()),('lucario-v2.1','lucario-v2.2'))
        self.assertIn('所持印刷版は未確認',w.support_label.text())
        w.after.setCurrentIndex(0)
        with patch('poketcgsim.ui.version_comparison.QMessageBox.question') as confirm:w.freeze()
        confirm.assert_not_called();self.assertIn('異なる2つ',w.report.toPlainText())

    def test_freeze_open_and_new_show_actual_saved_conditions(self):
        w=self.window;self.choose_water()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'frozen.sqlite3'
            with patch('poketcgsim.ui.version_comparison.QMessageBox.question',return_value=QMessageBox.Yes),patch('poketcgsim.ui.version_comparison.QFileDialog.getSaveFileName',return_value=(str(path),'')):
                w.freeze()
            self.assertEqual(w.path,path);self.assertTrue(w.run_button.isEnabled());self.assertTrue(w.scroll.isHidden())
            self.assertIn('4044200',w.report.toPlainText());self.assertIn('water-v1.0 / s6-heuristic-2',w.report.toPlainText())
            w.new_plan();self.assertIsNone(w.path);self.assertFalse(w.run_button.isEnabled());self.assertFalse(w.scroll.isHidden())
            with patch('poketcgsim.ui.version_comparison.QFileDialog.getOpenFileName',return_value=(str(path),'')):w.open_saved()
            self.assertEqual(w.last['physical_planned'],6);self.assertIn('4044200',w.report.toPlainText())

    def test_responsive_controls_fit_375_and_1440(self):
        w=self.window;w.show()
        for width in (375,1440):
            w.resize(width,900);self.app.processEvents()
            self.assertLessEqual(w.minimumSizeHint().width(),375)
            self.assertEqual(w.width(),width)
            self.assertTrue(w.preview_button.isVisible());self.assertTrue(w.open_button.isVisible())
            self.assertLess(w.report.geometry().bottom(),w.height())
            self.assertEqual(w.scroll.horizontalScrollBar().maximum(),0)

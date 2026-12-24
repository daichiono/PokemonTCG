"""Personal post-action coaching. A worker receives only a permitted DTO."""
import sqlite3
from PySide6.QtCore import QThread
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QLabel,QComboBox,QPushButton,QPlainTextEdit,QFileDialog,QMessageBox)
from poketcgsim.coaching.core import CONDITIONAL_C, REFERENCES, report_text
from poketcgsim.coaching.service import evaluate_context,export_report


class CoachingWorker(QThread):
    def __init__(self,context,reference,parent=None):
        super().__init__(parent)
        self.context,self.reference=context,reference
        self.result=self.error=None

    def run(self):
        try:
            if self.isInterruptionRequested():return
            result=evaluate_context(self.context,reference=self.reference)
            if not self.isInterruptionRequested():self.result=result
        except Exception as error:
            self.error=error


class CoachingDialog(QDialog):
    def __init__(self,session,parent=None):
        super().__init__(parent)
        self.session=session
        self.worker=None
        self.result=None
        self.setWindowTitle('AI Coaching Mode — 行動後の振り返り')
        self.resize(760,650)
        layout=QVBoxLayout(self)
        note=QLabel('完了した自分の操作を、選択時点の許可観測で振り返ります。\nAIは手を変更しません。助言を要求すると、この対戦の教師収集を停止し、再開を拒否します。\n本人のカードを含む説明です。他のプレイヤーへ画面を渡す前に閉じてください。')
        note.setWordWrap(True);layout.addWidget(note)
        self.positions=QComboBox()
        for index,step,kind in session.coaching_positions():self.positions.addItem(f'Step {step} / {kind}',index)
        self.positions.setCurrentIndex(self.positions.count()-1)
        layout.addWidget(self.positions)
        self.reference=QComboBox()
        for version in REFERENCES:self.reference.addItem(('C（条件付き推薦）' if version==CONDITIONAL_C else 'A（正式AI）')+' / '+version,version)
        layout.addWidget(self.reference)
        self.request=QPushButton('この操作の理由・代替・不確実性を確認')
        self.request.setEnabled(self.positions.count()>0)
        self.request.clicked.connect(self.evaluate);layout.addWidget(self.request)
        self.output=QPlainTextEdit();self.output.setReadOnly(True)
        self.output.setPlainText('完了済みの本人の操作がありません。' if not self.positions.count() else '参照AIの優先度を示します。勝率や正解確率ではありません。')
        layout.addWidget(self.output,1)
        self.save=QPushButton('振り返りをローカルへ明示保存')
        self.save.setEnabled(False);self.save.clicked.connect(self.export);layout.addWidget(self.save)

    def evaluate(self):
        if self.worker:return
        try:context=self.session.prepare_coaching(self.positions.currentData())
        except (ValueError,OSError,sqlite3.Error) as error:
            QMessageBox.warning(self,'振り返れません',str(error));return
        self.result=None;self.save.setEnabled(False)
        for widget in (self.request,self.positions,self.reference):widget.setEnabled(False)
        self.output.setPlainText('選択時点の許可観測だけで評価中…（教師収集は停止）')
        self.worker=CoachingWorker(context,self.reference.currentData(),self)
        self.worker.finished.connect(self.finish)
        self.worker.start()

    def finish(self):
        worker=self.worker;self.worker=None
        for widget in (self.request,self.positions,self.reference):widget.setEnabled(True)
        if worker.error:self.output.setPlainText('評価できません：'+str(worker.error))
        elif worker.result:
            self.result=worker.result;self.output.setPlainText(report_text(self.result));self.save.setEnabled(True)
        else:self.output.setPlainText('振り返りを中止しました。支援要求履歴は保持します。')
        worker.deleteLater()

    def export(self):
        if not self.result:return
        path,_=QFileDialog.getSaveFileName(self,'本人の振り返りをローカル保存（カード名を含む）','review.ptcgcoach.json','Coaching (*.ptcgcoach.json)')
        if not path:return
        try:export_report(path,self.result)
        except (ValueError,OSError) as error:QMessageBox.warning(self,'保存できません',str(error))

    def reject(self):
        if self.worker:
            self.worker.requestInterruption()
            self.output.setPlainText('処理終了を待っています。終了後に閉じてください。')
            return
        super().reject()

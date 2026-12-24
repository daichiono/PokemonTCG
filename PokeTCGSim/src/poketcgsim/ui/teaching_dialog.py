"""Explicit local collection controls; no remote or policy operations."""
from pathlib import Path
import sqlite3
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QCheckBox, QPushButton,
                              QFileDialog, QMessageBox)
from poketcgsim.teaching.records import TeachingStore, WARNING


class TeachingDialog(QDialog):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.session = session
        self.store = session.teacher_recorder.store if session and session.teacher_recorder else None
        self.setWindowTitle('人間の判断記録（S14-A・ローカル専用）')
        self.resize(600, 390)
        layout = QVBoxLayout(self)
        note = QLabel(WARNING+'\n検証原本は両者の手札・山札順・サイドを含むため、非公開で保存してください。\n開始後の人間操作だけを記録します。AI手や過去リプレイは教師選択にしません。\n全情報閲覧後は開始できません。公開要約は手札・候補・選択対象を除きます。')
        note.setWordWrap(True);layout.addWidget(note)
        self.actors = [QCheckBox(f'P{i+1} 本人がローカル記録に同意する') for i in (0, 1)]
        for checkbox in self.actors:
            layout.addWidget(checkbox)
        self.status = QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        for text, callback in [('収集を開始（新しい専用ファイル）', self.start), ('収集を停止', self.stop),
                               ('収集状況・不足条件を確認', self.progress),
                               ('保存済み記録を開く・検証', self.open), ('開いた記録への収集を再開', self.resume), ('公開要約を出力', lambda:self.export(False)),
                               ('本人許可観測版を出力', lambda:self.export(True)), ('同意を撤回（以後の収集・教師出力を禁止）', self.revoke)]:
            button = QPushButton(text);button.clicked.connect(callback);layout.addWidget(button)
        self.update_status()

    def update_status(self):
        if self.store:
            try:
                info = self.store.summary()
                active=self.session and self.session.teacher_recorder and self.session.teacher_recorder.store.path==self.store.path
                self.status.setText(f"保存判断 {info['decisions']} / 同意 {info['consent']} / {'収集中' if active else '収集停止'}\n{self.store.path}")
            except (ValueError, OSError, sqlite3.Error) as exc:
                self.status.setText(str(exc))
        else:
            self.status.setText('収集なし。保存先は明示指定します。')

    def start(self):
        if not self.session:
            QMessageBox.warning(self, '開始不可', '先に手動対戦または人間対AI練習を開始してください。');return
        path, _ = QFileDialog.getSaveFileName(self, 'ローカル教師記録を新規作成', 'human.ptcgteach.sqlite3', '教師記録 (*.ptcgteach.sqlite3)')
        if not path:return
        try:
            self.session.start_teaching(Path(path), tuple(i for i,c in enumerate(self.actors) if c.isChecked()), consent=True)
            self.store = self.session.teacher_recorder.store
            self.update_status()
        except (ValueError, OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, '開始できません', str(exc))

    def stop(self):
        if self.session:self.session.stop_teaching()
        self.update_status()

    def progress(self):
        from poketcgsim.ui.collection_support import CollectionSupportDialog
        dialog=CollectionSupportDialog(self.session,self)
        if self.store and self.store.path not in dialog.extra:
            dialog.extra.append(self.store.path);dialog.update_scope()
        dialog.exec()

    def resume(self):
        if not self.store or not self.session:return
        try:
            metadata,_=self.store.metadata()
            if not all(self.actors[a].isChecked() for a in metadata['actors']):
                raise ValueError('元記録の対象本人の同意を確認してください')
            self.session.resume_teaching(self.store.path,consent=True)
            self.update_status()
        except (ValueError,OSError,sqlite3.Error) as exc:
            QMessageBox.warning(self,'再開できません',str(exc))

    def open(self):
        path, _ = QFileDialog.getOpenFileName(self, '教師記録を検証', '', '教師記録 (*.ptcgteach.sqlite3)')
        if not path:return
        try:
            store = TeachingStore(path);store.verify();self.store = store;self.update_status()
        except (ValueError, OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, '検証失敗', str(exc))

    def export(self, teacher):
        if not self.store:return
        if teacher and QMessageBox.question(self, '本人許可観測の出力', '本人手札・合法候補・検索中カードを含みます。対象本人の許可を得て、ローカルの別ファイルへ出力しますか？') != QMessageBox.StandardButton.Yes:return
        path, _ = QFileDialog.getSaveFileName(self, '教師記録を明示出力', ('private' if teacher else 'public')+'.ptcgteach.json', '教師出力 (*.ptcgteach.json)')
        if not path:return
        try:
            self.store.export(path, teacher=teacher, permitted=teacher)
            QMessageBox.information(self, '出力完了', '指定ファイルに保存しました。自動送信は行いません。')
        except (ValueError, OSError, sqlite3.Error) as exc:
            QMessageBox.warning(self, '出力失敗', str(exc))

    def revoke(self):
        if not self.store:return
        if QMessageBox.question(self, '同意撤回', 'この収集セッションの同意を撤回しますか？既存の出力ファイルは別途削除してください。') != QMessageBox.StandardButton.Yes:return
        try:
            self.store.revoke()
            if self.session and self.session.teacher_recorder and self.session.teacher_recorder.store.path == self.store.path:
                self.session.stop_teaching()
            self.update_status()
        except (ValueError,OSError,sqlite3.Error) as exc:
            QMessageBox.warning(self,'撤回を保存できません',str(exc))

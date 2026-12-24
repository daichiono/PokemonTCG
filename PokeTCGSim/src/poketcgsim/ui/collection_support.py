"""User-requested read-only collection progress, separate from fitting and play."""
from pathlib import Path
from PySide6.QtCore import QThread
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFileDialog,
                              QPlainTextEdit,QTableWidget,QTableWidgetItem,QCheckBox)
from poketcgsim.imitation.data import inventory,audit,FAMILIES,THRESHOLDS

FAMILY_NAMES={'water':'水','lucario':'メガルカリオ','rayquaza':'レックウザ','dragapult':'ドラパルト','slowking':'ヤドキング'}


def progress_text(summary):
    collection=summary['collection']
    lines=[f"原本 {summary['files_found']}件 / 検証済み {summary['files_verified']}件 / 保留 {summary['invalid_files']}件",
           f"保存判断 {summary['observed_records']}件（初期配置・内部選択を含む）",
           f"収集済み有効選択 {collection['meaningful_choices']}件 / 対戦群 {collection['groups']}件",
           f"学習用途許可済み選択 {summary['eligible_choices']} / {THRESHOLDS['choices']}件、対戦群 {summary['eligible_groups']} / {THRESHOLDS['groups']}件",
           'データゲート：'+('最低条件を満たします（学習は未実行）' if summary['data_gate']['passed'] else '未達・学習は実行しません'),
           '収集実績と学習用途許可済みの件数を区別します。未支援の記録でも別途学習用途同意が必要です。']
    for name,title in (('train','学習用'),('validation','検証用'),('holdout','保留評価用')):
        row=summary['splits'][name]
        lines.append(f"{title}：{row['groups']}対戦群 / {row['choices']}選択（時期・同一対戦の分離後）")
    if summary['temporal_overlap']:lines.append('収集期間が集合間で重複しています。対象の整理が必要です。')
    if summary['excluded']:
        labels={'human_provenance_and_learning_consent_missing':'人間由来申告・学習用途同意なし',
                'collection_consent_revoked':'収集同意撤回','not_reconstructed_unassisted_human':'欠測・全情報等の対象外',
                'setup_forced_or_internal_choice':'初期配置・必須/内部選択','coaching_exposed':'Coaching要求後',
                'excluded_uncertain_or_corrected_review':'除外・不明・訂正レビュー','duplicate_repeated_choice':'重複選択',
                'conflicting_repeated_choice':'同じ局面で相反する選択','private_read_permission_missing':'原本読取未許可'}
        lines+=['','対象外・保留の内訳']+[f"{labels.get(k,k)}：{v}件" for k,v in summary['excluded'].items()]
    lines+=['','不足への対応：未支援の人間プレイを蓄積し、本人が許可した学習用途manifestを別途指定してください。',
            '最低条件は性能保証ではありません。この画面から学習・AI変更・データ送信は行いません。']
    return '\n'.join(lines)


class CollectionWorker(QThread):
    def __init__(self,root,extra,consent,parent=None):
        super().__init__(parent);self.root=Path(root);self.extra=tuple(extra);self.consent=consent
        self.result=self.error=None

    def run(self):
        try:
            if self.isInterruptionRequested():return
            paths=(*inventory(self.root),*self.extra)
            result=audit(paths,permitted=True,consent_manifest=self.consent).summary
            if not self.isInterruptionRequested():self.result=result
        except Exception as error:self.error=error


class CollectionSupportDialog(QDialog):
    def __init__(self,session=None,parent=None):
        super().__init__(parent);self.session=session;self.worker=None;self.result=None;self.consent=None
        self.root=Path(__file__).resolve().parents[4]
        current=getattr(session,'last_teacher_path',None)
        self.extra=[Path(current)] if current else []
        self.setWindowTitle('教師データ収集の進捗・不足条件');self.resize(780,720)
        layout=QVBoxLayout(self)
        note=QLabel('選んだ範囲の教師原本を背景で読み取り、収集実績と学習準備の最低条件を確認します。\n原本・AI・同意を変更せず、学習/ネットワーク送信は行いません。集計は更新ボタンを押した時点の保存内容です。')
        note.setWordWrap(True);layout.addWidget(note)
        self.scope=QLabel();self.scope.setWordWrap(True);layout.addWidget(self.scope)
        row=QHBoxLayout();layout.addLayout(row)
        self.buttons=[]
        for text,callback in [('対象フォルダー',self.choose_root),('原本を追加',self.add_file),('学習用途同意manifest（任意）',self.choose_consent)]:
            button=QPushButton(text);button.clicked.connect(callback);row.addWidget(button);self.buttons.append(button)
        self.permission=QCheckBox('指定した範囲の本人許可済み原本を読み取って集計する');layout.addWidget(self.permission)
        self.refresh_button=QPushButton('保存済み記録を集計・更新');self.refresh_button.clicked.connect(self.refresh)
        self.refresh_button.setEnabled(False);self.permission.toggled.connect(self.refresh_button.setEnabled)
        layout.addWidget(self.refresh_button)
        self.status=QLabel('未集計。読取範囲と許可を確認して更新してください。');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.table=QTableWidget(len(FAMILIES),5);self.table.setHorizontalHeaderLabels(['デッキ','収集対戦群','許可済み対戦群','最低目安','不足（許可済み）'])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True);layout.addWidget(self.table)
        self.detail=QPlainTextEdit();self.detail.setReadOnly(True);layout.addWidget(self.detail,1)
        self.update_scope()

    def update_scope(self):
        self.scope.setText(f"対象：{self.root}\n追加原本：{len(self.extra)}件 / 学習用途同意：{self.consent if self.consent else '未指定'}")
        self.result=None;self.table.clearContents();self.detail.clear()
        self.status.setText('未集計。指定した対象を更新して確認してください。')

    def choose_root(self):
        path=QFileDialog.getExistingDirectory(self,'教師原本の対象フォルダー',str(self.root))
        if path:self.root=Path(path);self.update_scope()

    def add_file(self):
        paths,_=QFileDialog.getOpenFileNames(self,'教師原本を追加','','教師原本 (*.ptcgteach.sqlite3)')
        self.extra=list(dict.fromkeys([*self.extra,*(Path(p) for p in paths)]));self.update_scope()

    def choose_consent(self):
        path,_=QFileDialog.getOpenFileName(self,'本人の学習用途同意manifestを指定','','研究用途同意 (*.ptcgimit.json);;JSON (*.json)')
        if path:self.consent=Path(path);self.update_scope()

    def refresh(self):
        if self.worker or not self.permission.isChecked():return
        self.result=None;self.status.setText('保存時点の原本を読取検証中…（対戦・学習は起動しません）')
        self.table.clearContents();self.detail.clear()
        for button in [*self.buttons,self.refresh_button,self.permission]:button.setEnabled(False)
        self.worker=CollectionWorker(self.root,self.extra,self.consent,self)
        self.worker.finished.connect(self.finish);self.worker.start()

    def finish(self):
        worker=self.worker;self.worker=None
        for button in [*self.buttons,self.permission]:button.setEnabled(True)
        self.refresh_button.setEnabled(self.permission.isChecked())
        if worker.error:
            self.status.setText('集計できません。対象/形式/版/読取権限を確認してください。')
            self.detail.setPlainText(str(worker.error))
        elif worker.result:
            self.result=worker.result;self.detail.setPlainText(progress_text(self.result))
            self.status.setText('更新済み・'+('データ最低条件達成（学習未実行）' if self.result['data_gate']['passed'] else '準備条件未達（学習未実行）'))
            for index,family in enumerate(FAMILIES):
                collected=self.result['collection']['family_groups'][family];eligible=self.result['family_groups'][family]
                values=(FAMILY_NAMES[family],collected,eligible,THRESHOLDS['groups_per_family'],max(0,THRESHOLDS['groups_per_family']-eligible))
                for column,value in enumerate(values):self.table.setItem(index,column,QTableWidgetItem(str(value)))
            self.table.resizeColumnsToContents()
        else:self.status.setText('集計を中止しました。')
        worker.deleteLater()

    def reject(self):
        if self.worker:
            self.worker.requestInterruption();self.status.setText('検証の終了を待っています。終了後に閉じてください。');return
        super().reject()

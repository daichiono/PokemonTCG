"""Local S13-A version selection and frozen comparison execution."""
from datetime import datetime
from pathlib import Path
from threading import Event
from uuid import uuid4
import sqlite3

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QGridLayout,QFormLayout,QWidget,QScrollArea,QLabel,
    QComboBox,QListWidget,QListWidgetItem,QSpinBox,QDoubleSpinBox,QPushButton,QPlainTextEdit,QProgressBar,
    QFileDialog,QMessageBox)

from poketcgsim.agents.versions import available_versions, CURRENT
from poketcgsim.storage.recipe_catalog import load_catalog, DEFAULT_CATALOG
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS
from poketcgsim.simulation.version_compare import (ComparisonConfig,make_manifest,create_comparison,
    comparison_status,run_comparison,export_comparison)

DIRECTORY=DEFAULT_SCHEMAS.parents[1]/'PokeTCGSim/data/comparison_runs'
C='s11i-2a1e18957f71dfaf'
F='s11jc-5e38542aa9f6edd0'


class ComparisonWorker(QThread):
    progress=Signal(object)
    failed=Signal(str)
    def __init__(self,path,parent=None):
        super().__init__(parent);self.path=path;self.stop=Event()
    def run(self):
        try:run_comparison(self.path,stop_requested=self.stop.is_set,progress=self.progress.emit)
        except Exception as exc:self.failed.emit(str(exc))


class VersionComparisonWindow(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.catalog=load_catalog();self.path=None;self.worker=None;self.last=None;self.close_after=False
        self.setWindowTitle('デッキバージョン比較 Simulation');self.resize(800,820);self.setMinimumSize(340,480)
        root=QVBoxLayout(self)
        notice=QLabel('保存済みの2版を同じ相手・seed・先後で比較します。\n構築の採否は自動で決定しません。実カード成績とは別に保存します。\nカードが実行可能でも、既存AIの新カード評価が十分とは限りません。')
        notice.setWordWrap(True);root.addWidget(notice)
        scroll=QScrollArea();self.scroll=scroll;scroll.setWidgetResizable(True);root.addWidget(scroll,2)
        self.form=QWidget();layout=QFormLayout(self.form);layout.setRowWrapPolicy(QFormLayout.WrapAllRows);scroll.setWidget(self.form)
        self.family=QComboBox();self.before=QComboBox();self.after=QComboBox()
        layout.addRow('デッキ',self.family);layout.addRow('変更前の版',self.before);layout.addRow('変更後の版',self.after)
        self.support_label=QLabel();self.support_label.setWordWrap(True);layout.addRow(self.support_label)
        self.ais=QListWidget();self.ais.setMaximumHeight(100);self.ais.setWordWrap(True)
        self.opponent_ai=QComboBox()
        versions=available_versions();versions=tuple(dict.fromkeys(v for v in (C,F,CURRENT,*versions) if v in versions))
        for ai in versions:
            label=('C（条件付き推薦）' if ai==C else 'F（追加検証候補）' if ai==F else '正式AI A' if ai==CURRENT else ai)+' / '+ai
            item=QListWidgetItem(label);item.setData(Qt.UserRole,ai);item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if ai==(C if C in versions else CURRENT) else Qt.Unchecked);self.ais.addItem(item)
            self.opponent_ai.addItem(label,ai)
        self.opponents=QListWidget();self.opponents.setMaximumHeight(135);self.opponents.setWordWrap(True)
        layout.addRow('比較するAI（複数可）',self.ais);layout.addRow('共通相手のAI',self.opponent_ai);layout.addRow('固定する相手レシピ（複数可）',self.opponents)
        self.seed=QSpinBox();self.seed.setRange(-2147483648,2147483647);self.seed.setValue(42)
        self.seeds=QSpinBox();self.seeds.setRange(1,10000);self.seeds.setValue(2)
        self.workers=QSpinBox();self.workers.setRange(1,4);self.workers.setValue(2)
        self.first=QComboBox();self.placements=QComboBox()
        for label,value in (('先攻・後攻を均等に実行','both'),('比較する側が先攻','first'),('比較する側が後攻','second')):self.first.addItem(label,value)
        for label,value in (('P1・P2の両配置','both'),('比較する側をP1','p1'),('比較する側をP2','p2')):self.placements.addItem(label,value)
        self.steps=QSpinBox();self.steps.setRange(1,1000);self.steps.setValue(1000)
        self.timeout=QDoubleSpinBox();self.timeout.setRange(.1,3600);self.timeout.setValue(90);self.timeout.setSuffix(' 秒')
        self.budget=QDoubleSpinBox();self.budget.setRange(5,7200);self.budget.setValue(600);self.budget.setSuffix(' 秒（累積）')
        self.memory=QSpinBox();self.memory.setRange(128,4096);self.memory.setValue(4096);self.memory.setSuffix(' MiB')
        for label,widget in (('開始seed',self.seed),('seed数（各条件に共通）',self.seeds),('worker数',self.workers),('先後',self.first),('AI配置',self.placements),('1戦のstep上限',self.steps),('1戦の時間上限',self.timeout),('比較全体の実行上限',self.budget),('全workerのメモリ上限',self.memory)):layout.addRow(label,widget)
        buttons=QGridLayout();root.addLayout(buttons)
        self.import_button=QPushButton('保存版を取り込む');self.preview_button=QPushButton('条件を確認・保存');self.run_button=QPushButton('実行 / 再開')
        self.pause_button=QPushButton('一時停止');self.open_button=QPushButton('保存結果を開く');self.export_button=QPushButton('Simulation JSON出力');self.new_button=QPushButton('新しい比較')
        handlers=((self.import_button,self.import_catalog),(self.preview_button,self.freeze),(self.run_button,self.launch),(self.pause_button,self.request_stop),(self.open_button,self.open_saved),(self.export_button,self.export),(self.new_button,self.new_plan))
        for index,(button,handler) in enumerate(handlers):buttons.addWidget(button,index//2,index%2);button.clicked.connect(handler)
        for combo in (self.family,self.before,self.after,self.opponent_ai,self.first,self.placements):
            combo.setMinimumContentsLength(10);combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.bar=QProgressBar();root.addWidget(self.bar)
        self.report=QPlainTextEdit();self.report.setReadOnly(True);self.report.setMinimumHeight(100);root.addWidget(self.report,1)
        self.family.currentIndexChanged.connect(self.fill_versions);self.before.currentIndexChanged.connect(self.show_support);self.after.currentIndexChanged.connect(self.show_support)
        self.fill_catalog();self.set_running(False)

        self.analysis_button=QPushButton('保存結果を分析')
        buttons.addWidget(self.analysis_button,3,1);self.analysis_button.clicked.connect(self.open_analysis)
        self.analysis_button.setEnabled(False)

    @property
    def running(self):return self.worker is not None and self.worker.isRunning()

    def fill_catalog(self):
        self.family.blockSignals(True);self.family.clear()
        for deck_id,d in self.catalog.decks.items():
            self.family.addItem(d['short_name'],deck_id)
        self.family.blockSignals(False);self.fill_versions();self.opponents.clear()
        old=('water-v1.0','slowking-v2.9','lucario-v2.1','rayquaza-v1.0','dragapult-v1.0')
        for v in self.catalog.versions.values():
            support=self.catalog.support(v.version_id)
            item=QListWidgetItem(f'{v.short_name} Ver.{v.version}'+('' if support['supported'] else '（実行不可）'))
            item.setData(Qt.UserRole,v.version_id);item.setToolTip(support['reason'] or support['reference_scope'])
            item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if v.version_id in old else Qt.Unchecked);self.opponents.addItem(item)
        # Prefer a deck with a real version history, rather than a single-version default.
        for i in range(self.family.count()):
            if sum(v.deck_id==self.family.itemData(i) for v in self.catalog.versions.values())>=2:
                self.family.setCurrentIndex(i);break

    def fill_versions(self):
        self.before.blockSignals(True);self.after.blockSignals(True);self.before.clear();self.after.clear()
        for v in self.catalog.versions.values():
            if v.deck_id==self.family.currentData():
                for combo in (self.before,self.after):combo.addItem(f'{v.short_name} Ver.{v.version} / {v.version_id}',v.version_id)
        if self.after.count()>1:self.after.setCurrentIndex(self.after.count()-1)
        self.before.blockSignals(False);self.after.blockSignals(False);self.show_support()

    def show_support(self):
        lines=[]
        for label,combo in (('前',self.before),('後',self.after)):
            key=combo.currentData()
            if key:
                v=self.catalog.version(key);s=self.catalog.support(key)
                lines.append(f"{label}：{v.size}枚 / "+('実行可能' if s['supported'] else s['reason']))
                if s['supported'] and s['physical_printings_confirmed'] is False:lines.append('同効果の公式参照で実行。所持印刷版は未確認です。')
        self.support_label.setText('\n'.join(lines))

    def selected(self,listing):
        return tuple(listing.item(i).data(Qt.UserRole) for i in range(listing.count()) if listing.item(i).checkState()==Qt.Checked)

    def config(self):
        return ComparisonConfig(self.before.currentData(),self.after.currentData(),self.selected(self.ais),
            tuple((v,self.opponent_ai.currentData()) for v in self.selected(self.opponents)),self.seed.value(),self.seeds.value(),self.workers.value(),
            self.first.currentData(),self.placements.currentData(),self.steps.value(),self.timeout.value(),self.budget.value(),self.memory.value())

    def import_catalog(self):
        files,_=QFileDialog.getOpenFileNames(self,'登録版のカタログ / Dashboardバックアップ / 交換JSON','', 'JSON (*.json)')
        if not files:return
        try:
            from poketcgsim.storage.recipe_catalog import merge_catalogs
            self.catalog=merge_catalogs([load_catalog(p) for p in files]);self.fill_catalog()
            self.report.setPlainText('保存版だけを読み込みました。実カード記録・所持情報は取り込みません。')
        except (ValueError,OSError,sqlite3.Error) as exc:self.failure(str(exc))

    def freeze(self):
        try:
            cfg=self.config();manifest=make_manifest(self.catalog,cfg);jobs=manifest['frozen']['jobs']
            message=f'{cfg.before} → {cfg.after}\n比較AI：{", ".join(cfg.ais)}\n固定相手：{len(cfg.opponents)}条件\nseed：{cfg.seed}〜{cfg.seed+cfg.seed_count-1}\n先後：{self.first.currentText()} / 配置：{self.placements.currentText()}\n実戦数：{len(jobs):,} / 評価視点：{sum(len(j["views"]) for j in jobs):,}\n全体上限：{cfg.max_seconds:g}秒 / {cfg.workers}worker\n\n保存後は条件を変更できません。この条件を保存しますか？'
            if QMessageBox.question(self,'比較条件の確認',message)!=QMessageBox.Yes:return
            DIRECTORY.mkdir(parents=True,exist_ok=True)
            default=DIRECTORY/f'comparison-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}.ptcgcompare.sqlite3'
            path,_=QFileDialog.getSaveFileName(self,'比較条件の保存',str(default),'比較 (*.ptcgcompare.sqlite3)')
            if path:
                value=create_comparison(path,self.catalog,cfg);self.path=Path(path);self.update_status(value);self.set_running(False)
        except (ValueError,OSError,sqlite3.Error) as exc:self.failure(str(exc))

    def launch(self):
        if self.running or self.path is None:return
        self.worker=ComparisonWorker(self.path,self);self.worker.progress.connect(self.update_status);self.worker.failed.connect(self.failure)
        self.worker.finished.connect(self.finished_worker);self.set_running(True);self.worker.start()

    def request_stop(self):
        if self.running:self.worker.stop.set();self.pause_button.setEnabled(False);self.report.appendPlainText('停止中…保存済みの結果を保持します。未処理IDから再開できます。')

    def finished_worker(self):
        self.set_running(False)
        if self.close_after:self.close()

    def set_running(self,running):
        if hasattr(self,'analysis_button'):self.analysis_button.setEnabled(not running and self.path is not None)
        self.scroll.setVisible(self.path is None)
        self.form.setEnabled(not running and self.path is None)
        self.import_button.setEnabled(not running and self.path is None);self.preview_button.setEnabled(not running and self.path is None)
        self.open_button.setEnabled(not running);self.new_button.setEnabled(not running)
        self.pause_button.setEnabled(running)
        pending=self.last is None or self.last['physical_pending']>0
        self.run_button.setEnabled(not running and self.path is not None and pending)
        self.export_button.setEnabled(not running and self.path is not None)

    def update_status(self,value):
        self.last=value;total=value['physical_planned'];done=value['physical_recorded'];self.bar.setValue(round(100*done/total) if total else 0)
        self.bar.setFormat(f'{done:,} / {total:,} 戦 (%p%)')
        labels={'ready':'条件保存済み','running':'実行中','paused':'一時停止','finished':'全条件完走','finished_with_incomplete':'全条件記録済み（未完了あり）','error':'実行エラー'}
        cfg=value['manifest']['frozen']['config']
        first={'both':'先後均等','first':'比較側が先攻','second':'比較側が後攻'}[cfg['first']]
        placement={'both':'P1/P2両配置','p1':'比較側P1','p2':'比較側P2'}[cfg['placements']]
        lines=[labels.get(value['status'],value['status']),f"{cfg['before']} → {cfg['after']}",
               '比較AI：'+', '.join(cfg['ais']),'固定相手：'+', '.join(recipe+' / '+ai for recipe,ai in cfg['opponents']),
               f"seed {cfg['seed']}〜{cfg['seed']+cfg['seed_count']-1} / {first} / {placement}",
               f"{cfg['workers']}worker / 全体{cfg['max_seconds']:g}秒 / 1戦{cfg['step_limit']}step・{cfg['timeout_seconds']:g}秒 / {cfg['memory_mib']}MiB",
               f"完走 {value['physical_completed']} / 引分 {value['physical_draws']} / 未処理 {value['physical_pending']}",
               f"未完了：エラー{value['incomplete_reasons']['error']} / 時間上限{value['incomplete_reasons']['timeout']} / step上限{value['incomplete_reasons']['step_limit']}",
               f"累積実行 {value['elapsed_seconds']:.2f} 秒",f"比較ID：{value['manifest']['content_hash']}"]
        for g in value['groups'].values():lines.append(f"{g['recipe']} / {g['ai']}：{g['wins']}勝 {g['losses']}敗 {g['draws']}分 / 未完了{g['incomplete']} / 未処理{g['pending']}")
        if value['warning']:lines.append(value['warning'])
        if value['stop_reason']:lines.append('停止理由：'+{'user':'ユーザー操作','budget':'実行時間上限','cooling':'連続実行上限・10分休憩','invocation_limit':'今回の実行本数上限','progress_io':'進捗表示の保存エラー','worker_error':'実行プロセスのエラー','game_error':'対戦エラー'}.get(value['stop_reason'],value['stop_reason']))
        lines.extend(value['manifest']['frozen']['notices'])
        lines.append('条件は保存時に固定済みです。「保存結果を分析」で対応差・区間・欠測と戦術指標を確認できます。')
        self.report.setPlainText('\n'.join(lines))

    def open_saved(self):
        path,_=QFileDialog.getOpenFileName(self,'保存済み比較を開く',str(DIRECTORY),'比較 (*.ptcgcompare.sqlite3);;SQLite (*.sqlite3)')
        if path:
            try:self.last=comparison_status(path);self.path=Path(path);self.update_status(self.last);self.set_running(False)
            except (ValueError,OSError,sqlite3.Error) as exc:self.failure(str(exc))

    def new_plan(self):
        self.path=None;self.last=None;self.catalog=load_catalog(DEFAULT_CATALOG);self.fill_catalog();self.bar.setValue(0);self.report.clear();self.set_running(False)

    def export(self):
        output,_=QFileDialog.getSaveFileName(self,'Simulation専用JSONの保存',str(DIRECTORY/'comparison.json'),'JSON (*.json)')
        if output:
            try:export_comparison(self.path,output);self.report.appendPlainText('Simulation専用JSONを保存しました。実カード成績には取り込みません。')
            except (ValueError,OSError,sqlite3.Error) as exc:self.failure(str(exc))

    def failure(self,message):
        self.report.setPlainText(message)

    def open_analysis(self):
        if self.path is not None and not self.running:
            from poketcgsim.ui.comparison_analysis import AnalysisDialog
            AnalysisDialog(self.path,self).exec()

    def closeEvent(self,event):
        if self.running:self.close_after=True;self.request_stop();event.ignore()
        else:super().closeEvent(event)

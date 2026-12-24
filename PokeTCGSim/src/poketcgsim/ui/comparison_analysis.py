"""Background, read-only local S13-B analysis; no Dashboard integration."""
from pathlib import Path
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QDialog,QVBoxLayout,QGridLayout,QLabel,QComboBox,QPlainTextEdit,QPushButton,QFileDialog
from poketcgsim.simulation.comparison_analysis import analyze
from poketcgsim.storage.checkpoint import write_json

LABELS={'overall':'全体','opponent_recipe':'相手版','opponent_AI':'相手AI','opponent_condition':'相手版・AI',
        'start_order':'先後','placement':'配置','seed':'seed'}


def number(value):return '未確定' if value is None else f'{value:.2f}'
def span(values):return '算出不可' if values is None else '〜'.join(number(v) for v in values)


def render(document,ai,dimension='overall',key=None):
    comparison=next(c for c in document['comparisons'] if c['ai']==ai)
    part=comparison if dimension=='overall' else next(c for c in comparison['breakdowns'][dimension] if c['key']==key)
    p=document['physical']
    lines=[f"{comparison['before']} → {comparison['after']}",f"比較AI：{ai}",
           f"全体の実戦：完走{p['physical_completed']} / 記録{p['physical_recorded']} / 予定{p['physical_planned']}（評価視点{p['logical_views']}）",
           f"表示対象：{LABELS[dimension]}"+('' if key is None else ' / '+str(key))]
    for recipe in (comparison['before'],comparison['after']):
        version=next(v for v in document['versions'] if (v['recipe'],v['ai'])==(recipe,ai))
        s=version['overall'] if dimension=='overall' else next(c['summary'] for c in version['breakdowns'][dimension] if c['key']==key)
        lines.extend(['',recipe,f"{s['wins']}勝 {s['losses']}敗 {s['draws']}分 / 完走視点{s['completed_views']} / 予定視点{s['planned_views']}",
            f"未処理{s['pending']} / エラー{s['error']} / 時間上限{s['timeout']} / step上限{s['step_limit']}",
            f"勝率 {number(None if s['win_rate'] is None else 100*s['win_rate'])}% / 得点率 {number(None if s['score_rate'] is None else 100*s['score_rate'])}%"])
        for field,label in (('mulligans','マリガン'),('first_evolution','初進化'),('first_attack','初通常攻撃操作'),('first_direct_damage','初直接ダメージ攻撃')):
            m=s['tactical'][field]
            lines.append(f"{label}：観測{m['observed']} / 未収集{m['not_collected']} / 完走未成立{m['completed_without_event']} / 途中未成立{m['incomplete_without_event']} / 未処理{m['pending']}")
            if field=='mulligans':lines.append(f"  マリガン率{number(None if m['mulligan_rate'] is None else 100*m['mulligan_rate'])}% / 観測時平均回数{number(m['mean_when_observed'])}")
            else:lines.append(f"  観測時平均：全体turn {number(m['mean_when_observed'])} / 自分の番 {number(m['own_turn_when_observed']['mean_when_observed'])}")
    for name,label in (('score','得点率差'),('win','勝率差')):
        s=part[name]
        lines.extend(['',f"{label}（新−旧）：対応完走 {number(s['joint_complete_delta_pt'])}pt / {s['jointly_completed_pairs']}/{s['planned_pairs']}条件",
            f"全予定条件の未確定幅：{span(s['planned_delta_bounds_pt'])}pt",
            f"完全seed {s['complete_seed_blocks']}/{s['planned_seed_blocks']}：差 {number(s['complete_block_delta_pt'])}pt / 95%区間 {span(s['complete_block_95pct_pt'])}pt"])
        if s['CI_unavailable_reason']:lines.append(s['CI_unavailable_reason'])
    if dimension=='overall':
        for s in document['AI_interactions']:
            lines.append(f"AI感度差（{s['right_ai']} − {s['left_ai']}）：{number(s['joint_complete_delta_pt'])}pt / 完全seed95% {span(s['complete_block_95pct_pt'])}pt")
        if document['AI_tendency_reversal_requires_review']:lines.append('AI間で構築評価の方向が異なります。採否はユーザー確認が必要です。')
    lines.extend(['',*document['notices'],'直接ダメージは正のdamageイベントのみ。ダメカン配置は含みません。',
                  '効果のみ攻撃・色別エネルギー不足・後続準備・因果的事故率は未測定です。',f"比較指紋：{document['manifest_hash']}"])
    return '\n'.join(lines)


class AnalysisWorker(QThread):
    result=Signal(object)
    failed=Signal(str)
    def __init__(self,path,parent=None):super().__init__(parent);self.path=path
    def run(self):
        try:self.result.emit(analyze(self.path))
        except Exception as exc:self.failed.emit(str(exc))


class DashboardExportWorker(QThread):
    saved=Signal(str)
    failed=Signal(str)
    def __init__(self,path,output,parent=None):super().__init__(parent);self.path=path;self.output=output
    def run(self):
        try:
            from poketcgsim.simulation.dashboard_export import export_dashboard
            export_dashboard(self.path,self.output);self.saved.emit('Dashboard用JSONを保存しました。送信はしていません。')
        except Exception as exc:self.failed.emit(str(exc))


class AnalysisDialog(QDialog):
    def __init__(self,path,parent=None):
        super().__init__(parent);self.document=None;self.close_after=False;self.export_worker=None
        self.setWindowTitle('保存結果の比較分析');self.resize(800,850);self.setMinimumSize(340,480)
        layout=QVBoxLayout(self);notice=QLabel('追加対戦なしで保存結果を分析します。差・区間は探索的な参考値です。');notice.setWordWrap(True);layout.addWidget(notice)
        self.ai=QComboBox();self.dimension=QComboBox();self.group=QComboBox()
        for label,widget in (('比較AI',self.ai),('内訳',self.dimension),('対象',self.group)):
            layout.addWidget(QLabel(label));layout.addWidget(widget)
            widget.setMinimumContentsLength(10);widget.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.text=QPlainTextEdit('読取・分析中…');self.text.setReadOnly(True);layout.addWidget(self.text,1)
        buttons=QGridLayout();layout.addLayout(buttons);self.save=QPushButton('分析JSON出力');self.close_button=QPushButton('閉じる');self.dashboard_button=QPushButton('Dashboard用JSON')
        buttons.addWidget(self.save,0,0);buttons.addWidget(self.dashboard_button,0,1);buttons.addWidget(self.close_button,1,0);self.save.setEnabled(False);self.dashboard_button.setEnabled(False)
        self.save.clicked.connect(self.export);self.close_button.clicked.connect(self.close)
        self.dashboard_button.clicked.connect(self.export_dashboard)
        self.ai.currentIndexChanged.connect(self.fill_groups);self.dimension.currentIndexChanged.connect(self.fill_groups);self.group.currentIndexChanged.connect(self.refresh)
        self.worker=AnalysisWorker(path,self);self.worker.result.connect(self.loaded);self.worker.failed.connect(self.text.setPlainText);self.worker.finished.connect(self.analysis_finished)
        self.worker.start()

    def loaded(self,document):
        self.document=document;self.ai.blockSignals(True);self.dimension.blockSignals(True)
        for c in document['comparisons']:self.ai.addItem(c['ai'],c['ai'])
        for key,label in LABELS.items():self.dimension.addItem(label,key)
        self.ai.blockSignals(False);self.dimension.blockSignals(False);self.fill_groups();self.save.setEnabled(True);self.dashboard_button.setEnabled(True)

    def fill_groups(self):
        if self.document is None:return
        self.group.blockSignals(True);self.group.clear();dim=self.dimension.currentData()
        comparison=next(c for c in self.document['comparisons'] if c['ai']==self.ai.currentData())
        if dim=='overall':self.group.addItem('全体',None)
        else:
            for row in comparison['breakdowns'][dim]:self.group.addItem(str(row['key']),row['key'])
        self.group.blockSignals(False);self.refresh()

    def refresh(self):
        if self.document is not None:self.text.setPlainText(render(self.document,self.ai.currentData(),self.dimension.currentData(),self.group.currentData()))

    def analysis_finished(self):
        if self.document is not None:self.dashboard_button.setEnabled(self.export_worker is None or not self.export_worker.isRunning())
        if self.close_after:self.close()

    def export_dashboard(self):
        if self.export_worker is not None and self.export_worker.isRunning():return
        path,_=QFileDialog.getSaveFileName(self,'Dashboard用JSONの保存','simulation-dashboard.json','JSON (*.json)')
        if path:
            self.dashboard_button.setEnabled(False);self.export_worker=DashboardExportWorker(self.worker.path,path,self)
            self.export_worker.saved.connect(self.text.appendPlainText);self.export_worker.failed.connect(self.text.appendPlainText)
            self.export_worker.finished.connect(self.analysis_finished);self.export_worker.start()

    def export(self):
        path,_=QFileDialog.getSaveFileName(self,'分析専用JSONの保存','analysis.json','JSON (*.json)')
        if path:
            try:
                if Path(path).exists():raise ValueError('出力先の既存ファイルは上書きしません')
                write_json(path,self.document)
            except (ValueError,OSError) as exc:self.text.appendPlainText(str(exc))

    def closeEvent(self,event):
        if self.worker.isRunning() or self.export_worker is not None and self.export_worker.isRunning():self.close_after=True;event.ignore()
        else:super().closeEvent(event)

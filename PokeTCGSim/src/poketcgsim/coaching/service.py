"""Trusted preparation and local exposure tracking; evaluation stays observation-only."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile
import json
import os
import sqlite3

from poketcgsim.agents.observation import agent_observation
from poketcgsim.replay.snapshot import state_hash
from poketcgsim.teaching.records import TeachingStore, plain, digest, encoded, now
from poketcgsim.coaching.core import coach, CONDITIONAL_C

EXPOSURE_PATH=Path(__file__).resolve().parents[3]/'data/coaching/exposure.ptcgcoach.sqlite3'


def group_for_history(history):
    return digest({'initial':state_hash(history.nodes['initial'].state),'decks':history.decks})


def exposed(group):
    path=Path(EXPOSURE_PATH)
    if not path.exists():return False
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        if db.execute('PRAGMA user_version').fetchone()[0]!=1:
            raise ValueError('Coaching支援履歴の形式が一致しません')
        return db.execute('SELECT 1 FROM exposure WHERE split_group=?',(group,)).fetchone() is not None


def mark_exposed(group,actor,identifier):
    path=Path(EXPOSURE_PATH)
    path.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(path,timeout=2)) as db:
        version=db.execute('PRAGMA user_version').fetchone()[0]
        if version not in (0,1):raise ValueError('Coaching支援履歴の形式が一致しません')
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS exposure(split_group TEXT PRIMARY KEY, actor INTEGER NOT NULL, first_requested_at TEXT NOT NULL, decision_ref TEXT NOT NULL)')
            db.execute('PRAGMA user_version=1')
            db.execute('INSERT OR IGNORE INTO exposure VALUES(?,?,?,?)',(group,actor,now(),identifier))


def history_context(history,position,actor):
    if type(position) is not int or not 1<=position<=history.position or type(actor) is not int or actor not in (0,1):
        raise ValueError('完了済みの本人の操作を指定してください')
    if history.full_info_seen:raise ValueError('全情報を閲覧した履歴はCoachingの対象外です')
    path=history.path
    entry=path[position]
    if not entry.action or entry.action.actor!=actor or entry.operator!='human' or entry.intervention:
        raise ValueError('完了済みの本人の人間操作だけを振り返れます')
    before=path[position-1].state
    observation=plain(agent_observation(before,actor,path[:position]))
    return {'observation':observation,'selected_action':plain(entry.action),'deck_id':history.decks[actor]['deck_id'],
            'split_group':group_for_history(history),'decision_ref':entry.snapshot_id,
            'branch_id':history.branch_id,'actor':actor,'origin':'simulator-human-post-action'}


def evaluate_context(context,*,reference=CONDITIONAL_C):
    # Only this DTO's permitted observation and actual choice reach the evaluator.
    report=coach(deepcopy(context['observation']),deepcopy(context['selected_action']),context['deck_id'],reference=reference)
    report.update({key:context[key] for key in ('split_group','decision_ref','branch_id','origin')})
    return report


def prepare_teacher(path,identifier,actor,*,permitted=False):
    if permitted is not True:raise ValueError('本人許可観測を利用する明示許可が必要です')
    store=TeachingStore(path)
    metadata,consent=store.metadata()
    if not consent:raise ValueError('教師記録の収集同意は撤回されています')
    store.verify()
    row=next((r for r in store.rows() if r['decision_id']==identifier),None)
    if not row or row['source']!='simulator_human' or row['status']!='observed' or type(actor) is not int or actor!=row['actor']:
        raise ValueError('復元可能な本人の判断IDを指定してください（隔離/実カード欠測は対象外）')
    context={'observation':deepcopy(row['observation']),'selected_action':deepcopy(row['selected_action']),
             'deck_id':row['decks'][actor]['deck_id'],'split_group':metadata['split_group'],
             'decision_ref':identifier,'branch_id':row['branch_id'],'actor':actor,'origin':'teaching-read-only-post-action'}
    mark_exposed(context['split_group'],actor,identifier)
    return context


def export_report(path,report):
    path=Path(path)
    if not path.name.endswith('.ptcgcoach.json'):raise ValueError('専用拡張子 .ptcgcoach.json を指定してください')
    temporary=None
    try:
        with NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as stream:
            temporary=Path(stream.name);stream.write(encoded(report)+'\n');stream.flush();os.fsync(stream.fileno())
        if os.name=='nt':os.rename(temporary,path)
        else:os.link(temporary,path)
    finally:
        if temporary:temporary.unlink(missing_ok=True)

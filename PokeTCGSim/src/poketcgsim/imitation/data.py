"""Read-only teaching inventory, conservative eligibility and grouped temporal split."""
from collections import Counter,defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from poketcgsim.teaching.records import TeachingStore,digest,unique_pairs
from poketcgsim.coaching import service as coaching

SCHEMA='s14c-data-audit-1'
FAMILIES=('water','lucario','rayquaza','dragapult','slowking')
THRESHOLDS={'choices':1000,'groups':30,'train_groups':20,'validation_groups':5,'holdout_groups':5,
            'train_choices':600,'validation_choices':100,'holdout_choices':100,'groups_per_family':3}
EXCLUDED_DIRS={'.git','.wrangler','.venv','.python-deps','node_modules','test-results','__pycache__','.pytest_cache'}


def inventory(root):
    """Include gitignored archives, never follow symlinks/junctions or cache worktrees."""
    root=Path(root)
    if not root.is_dir():raise ValueError('教師記録を確認するフォルダーが見つかりません')
    def fail(error):raise error
    found=[]
    for current,dirs,files in os.walk(root,followlinks=False,onerror=fail):
        dirs[:]=[d for d in dirs if d not in EXCLUDED_DIRS and not (Path(current)/d).is_symlink()
                 and not getattr(Path(current)/d,'is_junction',lambda:False)()]
        found.extend(Path(current)/name for name in files if name.endswith('.ptcgteach.sqlite3'))
    return tuple(sorted({p.resolve() for p in found if not p.is_symlink()}))


def timestamp(value):
    if not isinstance(value,str):raise ValueError('時刻が欠測です')
    result=datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.tzinfo is None:raise ValueError('時刻のタイムゾーンが欠測です')
    return result.timestamp()


def read_grants(path):
    if path is None:return set(),None
    path=Path(path)
    if path.stat().st_size>1024*1024:raise ValueError('学習用途同意manifestが大きすぎます')
    document=json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_pairs)
    if not isinstance(document,dict) or set(document)!={'schema','grants'} or document['schema']!='s14c-training-consent-1' or not isinstance(document['grants'],list):
        raise ValueError('学習用途同意manifestの形式が不正です')
    grants=set();seen=set()
    for row in document['grants']:
        if not isinstance(row,dict) or set(row)!={'session_id','actor','source','scope','granted','at'} or not isinstance(row['session_id'],str) or not row['session_id'] or type(row['actor']) is not int or row['actor'] not in (0,1) or row['source']!='human_unassisted' or row['scope']!='imitation-research' or type(row['granted']) is not bool:
            raise ValueError('人間由来・本人の学習用途同意の項目が不正です')
        timestamp(row['at'])
        key=(row['session_id'],row['actor'])
        if key in seen:raise ValueError('同意対象が重複しています')
        seen.add(key)
        if row['granted']:grants.add(key)
    return grants,digest(document)


def exposure_time(group):
    path=Path(coaching.EXPOSURE_PATH)
    if not path.exists():return None
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        if db.execute('PRAGMA user_version').fetchone()[0]!=1:raise ValueError('支援履歴の形式が不正です')
        row=db.execute('SELECT first_requested_at FROM exposure WHERE split_group=?',(group,)).fetchone()
    return timestamp(row[0]) if row else None


def snapshot_rows(path):
    """Validate an isolated SQLite backup, without opening the source for writes."""
    before=sha256(path.read_bytes()).hexdigest()
    with TemporaryDirectory() as directory:
        copy=Path(directory)/'snapshot.ptcgteach.sqlite3'
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as source:
            with closing(sqlite3.connect(copy)) as target:source.backup(target)
        store=TeachingStore(copy)
        store.verify()
        metadata,consent=store.metadata();rows=store.rows();reviews=store.reviews()
    if sha256(path.read_bytes()).hexdigest()!=before:raise ValueError('監査中に入力が更新されました。学習対象に固定できません')
    return metadata,consent,rows,reviews,digest({'metadata':metadata,'consent':consent,'rows':rows,'reviews':reviews})


def temporal_split(groups):
    """All sessions/branches in a group stay together; later groups remain held out."""
    ordered=sorted(groups,key=lambda g:(groups[g],g))
    if len(ordered)<30:return {'train':[],'validation':[],'holdout':[]}
    tail=max(5,len(ordered)//6)
    return {'train':ordered[:-2*tail],'validation':ordered[-2*tail:-tail],'holdout':ordered[-tail:]}


def readiness(summary):
    failures=[]
    if summary['eligible_choices']<THRESHOLDS['choices']:failures.append('meaningful_human_choices_below_1000')
    if summary['eligible_groups']<THRESHOLDS['groups']:failures.append('independent_groups_below_30')
    for split in ('train','validation','holdout'):
        if summary['splits'][split]['groups']<THRESHOLDS[split+'_groups']:failures.append(split+'_groups_insufficient')
        if summary['splits'][split]['choices']<THRESHOLDS[split+'_choices']:failures.append(split+'_choices_insufficient')
        if any(summary['split_family_groups'][split][f]<1 for f in FAMILIES):failures.append(split+'_family_coverage_insufficient')
    if any(summary['family_groups'][f]<THRESHOLDS['groups_per_family'] for f in FAMILIES):failures.append('fixed_five_family_coverage_insufficient')
    if summary['invalid_files']:failures.append('invalid_inputs_must_be_resolved')
    if summary['temporal_overlap']:failures.append('collection_periods_overlap_between_splits')
    if not summary['read_permitted']:failures.append('private_read_permission_missing')
    return {'passed':not failures,'reasons':failures,'thresholds':dict(THRESHOLDS),
            'meaning':'Engineering minimum only; does not establish statistical adequacy or formal promotion.'}


@dataclass(frozen=True)
class Audit:
    summary:dict
    partitions:dict


def audit(paths,*,permitted=False,consent_manifest=None):
    paths=tuple(sorted({Path(p).resolve() for p in paths}))
    grants,grant_hash=read_grants(consent_manifest)
    excluded=Counter();inputs=[];rows_seen=verified=0;invalid=0;boundaries=defaultdict(list);collected=defaultdict(list)
    if paths and not permitted:excluded['private_read_permission_missing']=len(paths)
    for path in paths if permitted else ():
        try:
            metadata,consent,rows,reviews,signature=snapshot_rows(path)
            local_excluded=Counter();local_boundaries=defaultdict(list);local_collected=defaultdict(list);local_verified=0
            if not consent:
                rows_seen+=len(rows);inputs.append(signature);excluded['collection_consent_revoked']+=len(rows);continue
            by_review=defaultdict(list)
            for review in reviews:by_review[review['decision_id']].append(review)
            cutoff=exposure_time(metadata['split_group'])
            for row in rows:
                if row['source']!='simulator_human' or row['status']!='observed' or row['input_method']!='live_simulator':
                    local_excluded['not_reconstructed_unassisted_human']+=1;continue
                if row['observation']['phase']!='main' or len(row['legal_actions'])<2:
                    local_excluded['setup_forced_or_internal_choice']+=1;continue
                selected_at=timestamp(row['selected_at'])
                if cutoff is not None and selected_at>=cutoff:local_excluded['coaching_exposed']+=1;continue
                notes=by_review[row['decision_id']]
                if any(r['label'] in ('exclude','corrected') or r['reason'] in ('misclick','missing_context','uncertain','alternative_preferred') for r in notes):
                    local_excluded['excluded_uncertain_or_corrected_review']+=1;continue
                local_verified+=1
                family=row['decks'][row['actor']]['deck_id']
                boundary=(metadata['split_group'],row['actor'],digest(row['observation']))
                sample={'selected':digest(row['selected_action']),'at':selected_at,'family':family}
                if family in FAMILIES:local_collected[boundary].append(sample)
                if (metadata['session_id'],row['actor']) not in grants:
                    local_excluded['human_provenance_and_learning_consent_missing']+=1;continue
                if family not in FAMILIES:local_excluded['family_outside_current_scope']+=1;continue
                local_boundaries[boundary].append(sample)
            rows_seen+=len(rows);inputs.append(signature);verified+=local_verified;excluded.update(local_excluded)
            for key,values in local_boundaries.items():boundaries[key].extend(values)
            for key,values in local_collected.items():collected[key].extend(values)
        except (ValueError,OSError,sqlite3.Error,KeyError,TypeError,AttributeError,IndexError):
            invalid+=1
    # Resolve duplicates/conflicts across files before assigning any group to a split.
    samples=[]
    for boundary,values in boundaries.items():
        if len({v['selected'] for v in values})!=1:
            excluded['conflicting_repeated_choice']+=len(values);continue
        excluded['duplicate_repeated_choice']+=len(values)-1
        value=min(values,key=lambda v:v['at']);samples.append({'group':boundary[0],**value})
    collection=[]
    for boundary,values in collected.items():
        if len({v['selected'] for v in values})==1:
            collection.append({'group':boundary[0],**min(values,key=lambda v:v['at'])})
    group_times={}
    for row in samples:group_times[row['group']]=min(group_times.get(row['group'],row['at']),row['at'])
    partitions=temporal_split(group_times)
    split_counts={name:{'groups':len(groups),'choices':sum(r['group'] in groups for r in samples)} for name,groups in partitions.items()}
    periods={name:[r['at'] for r in samples if r['group'] in groups] for name,groups in partitions.items()}
    overlap=any(periods[a] and periods[b] and max(periods[a])>=min(periods[b]) for a,b in (('train','validation'),('validation','holdout')))
    summary={'schema':SCHEMA,'source':'imitation-data-audit','read_permitted':bool(permitted),
             'files_found':len(paths),'files_verified':len(inputs),'invalid_files':invalid,'observed_records':rows_seen,
             'verified_meaningful_human_choices':verified,'eligible_choices':len(samples),'eligible_groups':len(group_times),
             'collection':{'meaningful_choices':len(collection),'groups':len({r['group'] for r in collection}),
                           'family_groups':{f:len({r['group'] for r in collection if r['family']==f}) for f in FAMILIES}},
             'family_groups':{family:len({r['group'] for r in samples if r['family']==family}) for family in FAMILIES},
             'split_family_groups':{name:{family:len({r['group'] for r in samples if r['family']==family and r['group'] in groups}) for family in FAMILIES} for name,groups in partitions.items()},
             'splits':split_counts,'temporal_overlap':overlap,'excluded':dict(sorted(excluded.items())),'training_consent_manifest_hash':grant_hash,
             'dataset_signature':digest({'snapshots':sorted(inputs),'grants':grant_hash,'partitions':partitions,'samples':samples}),
             'learning_executed':False,'training_available':False,'trained_candidate_created':False}
    summary['data_gate']=readiness(summary)
    return Audit(summary,partitions)

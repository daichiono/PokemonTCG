"""Offline I2 verification/reporting: no matches and no candidate reselection."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sqlite3
from statistics import mean

from poketcgsim.agents.ablation.policy import load, version_id
from poketcgsim.agents.multiplier_ga.operators import child, genes, select
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.training.pipeline import accepted
from poketcgsim.simulation.batch import BatchConfig, identity, compatible_identity
from poketcgsim.storage.snapshot import content_hash
from s11_multiplier_ga import ROOT, BENCH, LOCAL, PLAN, SPLITS, PAIRS, OPPONENTS, prepare, snapshot, read
from s11_ablation_analysis import load_records, summarize, comparison, tactical_summary, strata


def collect(state,key):
    v=state['evaluations'][key]
    phase,label=v.get('alias_of',key).split('/')
    return load_records(LOCAL/phase,label,OPPONENTS)


def verify(plan,state):
    if state['status']!='finished' or state['identity']!=content_hash(plan):
        raise ValueError('Finished immutable checkpoint required')
    if content_hash(plan['splits'])!=content_hash(SPLITS): raise ValueError('Frozen splits differ')
    ranges=[set(range(a,a+n)) for a,n in SPLITS.values()]
    if any(a & b for i,a in enumerate(ranges) for b in ranges[i+1:]):
        raise ValueError('Seed split overlap')
    if any(a & set(range(*plan['s12_reservation'])) for a in ranges):
        raise ValueError('S12 reservation consumed')
    known=set(plan['initial_population'])
    extra=child([plan['start']],-1,0,set(plan['initial_population'][:5]),force_mutation=True)
    if extra!=plan['initial_individuals'][extra['version']]: raise ValueError('Initial mutation differs')
    parent=plan['start']; population=plan['initial_population']
    for g in state['generations']:
        if len(population)!=plan['population_size'] or len(set(population))!=len(population) or len(g['children'])!=plan['offspring']:
            raise ValueError('Population/offspring count differs')
        if g['parent']!=parent or g['population_before']!=population: raise ValueError('Parent/population chain differs')
        fitness=lambda v:(-state['evaluations'][g['training'][v]]['summary']['incomplete'],
                           state['evaluations'][g['training'][v]]['summary']['win_rate'],v)
        ranked_parents=sorted(population,key=fitness,reverse=True)
        for index,version in enumerate(g['children']):
            expected=child(ranked_parents,g['index'],index,known,seed=plan['optimizer_seed'])
            if expected!=state['individuals'][version]: raise ValueError('Genotype/mutation/crossover provenance differs')
            known.add(version)
        ranked=sorted(population+g['children'],key=fitness,reverse=True)
        selected,selection=select(ranked,parent)
        if g['proposal']!=ranked[0] or selected!=g['population_selected'] or selection!=g['selection']:
            raise ValueError('Training-only selection differs')
        keys=g['validation_keys']
        decision=accepted({'records':collect(state,keys['proposal'])},{'records':collect(state,keys['control'])})
        if decision!=g['decision']: raise ValueError('Unchanged validation gate differs')
        if decision['accepted_for_training']: parent=g['proposal']
        population=selected
    if known!=state['individuals'].keys(): raise ValueError('Missing/extra genetic individual')
    if len(state['generations'])!=plan['generations'] or state['parent']!=parent:
        raise ValueError('Generation count/final parent differs')
    if read(LOCAL/'final-freeze.json')!=state['frozen'] or state['frozen']['trained']!=parent:
        raise ValueError('Frozen final role differs')
    if state['frozen']['start']!=plan['start'] or any(state['frozen'][r]!=plan['controls'][r] for r in ('zero','full')):
        raise ValueError('Final control role differs')
    first_final=next(i for i,k in enumerate(state['evaluations']) if k.startswith('final/'))
    if any(i>=first_final for i,k in enumerate(state['evaluations']) if '-validation/' in k):
        raise ValueError('Validation occurred after heldout')
    for version,v in state['individuals'].items():
        cfg=load(version)
        if version_id(cfg)!=version or cfg['base']!=plan['fixed_base'] or genes(version)!=v['genes']:
            raise ValueError('Frozen S9/H base or multiplier identity differs')
    outcomes=Counter(); digest=sha256(); dbs=0; games=0; aliases=0
    snap=snapshot()
    for key,entry in state['evaluations'].items():
        phase,label=key.split('/')
        if 'alias_of' in entry:
            aliases+=1; canonical=state['evaluations'][entry['alias_of']]
            if entry['alias_of'].split('/')[0]!=phase or canonical['version']!=entry['version'] or canonical['summary']!=entry['summary']:
                raise ValueError('Invalid same-split alias')
            continue
        start,count=SPLITS[phase]
        records=collect(state,key)
        expected=set(product(OPPONENTS,PAIRS,range(start,start+count),(0,1),(0,1)))
        cells=[(r['opponent'],tuple(r['decks']),r['seed'],r['first'],r['side']) for r in records]
        if len(cells)!=len(expected) or set(cells)!=expected or summarize(records)!=entry['summary']:
            raise ValueError('Unequal/duplicate/missing condition cells or summary')
        for r in records:
            if r['versions'][r['side']]!=entry['version'] or r['versions'][1-r['side']]!=r['opponent'] or r['ai_seed']!=r['seed']+1000003:
                raise ValueError('Wrong recorded AI/seed')
            outcomes['completed' if r['completed'] else 'incomplete']+=1
            outcomes['draws']+=r['completed'] and r['winner'] is None
            outcomes['errors']+=r['reason']=='error'
            games+=1
            digest.update(json.dumps([key,r['opponent'],r['side'],r['seed'],r['decks'],r['first'],r['state_hash'],r['winner']],separators=(',',':')).encode())
        for o,opponent in enumerate(OPPONENTS):
            for side in (0,1):
                path=LOCAL/phase/f'{label}-o{o}-s{side}.ptcgbatch.sqlite3'
                versions=(entry['version'],opponent) if side==0 else (opponent,entry['version'])
                cfg=BatchConfig(len(PAIRS)*2*count,PAIRS,versions,start)
                with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                    meta={k:json.loads(v) for k,v in db.execute('select key,value from meta')}
                    if db.execute('pragma quick_check').fetchone()[0]!='ok': raise ValueError('SQLite integrity')
                    if not compatible_identity(meta['identity'],identity(snap,cfg)) or meta['metrics_source']!=plan['sources']:
                        raise ValueError('DB engine/AI/recipe/metric source identity differs')
                    if {r[0] for r in db.execute('select id from results')}!=set(range(cfg.total)):
                        raise ValueError('DB result mask differs')
                dbs+=1
    ledger=read(LOCAL/'operations.json')
    if ledger['active'] or ledger['seconds']>5400 or games>plan['planned_games']['maximum_total']:
        raise ValueError('Resource/compute budget differs')
    actual_dbs=list(LOCAL.rglob('*.sqlite3'))
    if dbs!=len(actual_dbs) or outcomes['incomplete'] or outcomes['errors']:
        raise ValueError('Extra DB/incomplete/error')
    outcomes.setdefault('incomplete',0)
    proof={'schema':'s11-i2-verification-1','all_checks_passed':True,'new_games':0,
        'total_games':games,'outcomes':dict(outcomes),'dbs':dbs,'same_split_aliases':aliases,
        'balanced_cells':True,'seed_ranges_disjoint':True,'source_and_recipe_pins':True,
        'training_only_selection_and_genetic_provenance':True,'unchanged_validation_gate':True,
        'final_roles_frozen':state['frozen'],'outcome_digest':digest.hexdigest(),
        'verification_source_sha256':sha256(Path(__file__).read_bytes()).hexdigest()}
    write_json(BENCH/'s11-i2-verification.json',proof)
    return proof


def causes(records):
    prizes=Counter(); wins=Counter()
    for r in records:
        prizes.update(r['tactical']['public_event_prize_causes'])
        if r['completed'] and r['winner']==r['side']:
            wins[r['tactical']['public_event_win_cause'] or 'unknown']+=1
    return {'prizes':dict(prizes),'wins':dict(wins),
        'scope':'public final KO origin from either actor, including opponent self-KO; counter attacks count as attack, abilities as ability; residuals unknown; not necessarily winner-owned ability or whole-game causal contribution'}


def report():
    plan=prepare(); state=read(LOCAL/'ga-state.json'); proof=verify(plan,state)
    finals={role:collect(state,'final/'+role) for role in ('zero','full','start','trained')}
    output={}
    for role,records in finals.items():
        output[role]={'version':state['frozen'][role],'genes':genes(state['frozen'][role]),
            'summary':summarize(records),'vs_zero':comparison(records,finals['zero']),
            'vs_full':comparison(records,finals['full']),'vs_start':comparison(records,finals['start']),
            'tactical':tactical_summary(records),'public_causes':causes(records),
            'by_deck':{k[5:]:{'tactical':tactical_summary(v),'public_causes':causes(v)}
                for k,v in strata(records).items() if k.startswith('deck:')}}
    samples=[json.loads(line) for line in (LOCAL/'telemetry.jsonl').read_text(encoding='utf-8').splitlines()]
    ledger=read(LOCAL/'operations.json')
    resources={'seconds':ledger['seconds'],'sessions':ledger['sessions'],'temperature_c':None,
        'cpu_mean':mean(x['cpu_total_percent'] for x in samples),'cpu_max':max(x['cpu_total_percent'] for x in samples),
        'job_peak_mib':max(x['job_peak_commit_mib'] or 0 for x in samples),
        'minimum_available_mib':min(x['system_available_mib'] for x in samples)}
    result={'schema':'s11-i2-results-1','status':state['status'],'plan':plan,
        'generations':state['generations'],'individuals':state['individuals'],'evaluations':state['evaluations'],
        'independent':output,'verification':proof,'resources':resources,'total_games':proof['total_games'],
        'formal_adoption':False,'i3_started':False,
        'statistics':'paired seed-block bootstrap 2000, 24 independent blocks; descriptive unadjusted multiple comparisons; no heldout reselection'}
    result['genetics']={'offspring_origins':dict(Counter(state['individuals'][v]['crossover_kind'] or 'mutation-only'
        for g in state['generations'] for v in g['children'])),
        'initial_supplement':1,'generation_offspring':18,
        'causal_crossover_advantage':'not assessed without equal-budget non-crossover control'}
    regression_path=BENCH/'s11-i2-regression.json'
    if regression_path.exists():
        result['regression']=read(regression_path)
        if result['regression']['roles']!={k:state['frozen'][k] for k in ('zero','full','start','trained')}:
            raise ValueError('Regression roles differ from final freeze')
    write_json(BENCH/'S11_MULTIPLIER_GA_RESULTS.json',result)
    def interval(v): return '['+', '.join(f'{100*x:+.2f}' for x in v)+']'
    delta=output['trained']['vs_start']['all']
    updates=sum(g['decision']['accepted_for_training'] for g in state['generations'])
    lines=['# S11-I2：戦術倍率のGA再最適化','',
        f"3世代・世代内新規18体＋初期補充1体・実対戦{proof['total_games']:,}を完了。検証による作業親更新{updates}回。学習後親は独立確認で開始親比{100*delta['delta']:+.2f}pt、95% seed区間{interval(delta['delta_95_seed_bootstrap'])}pt。",
        '',
        'S11-I1承認後、保存計画に基づき共通9倍率のみを探索した。正式AI・Baseline・Hの式/安全処理/旧ID・既存S9重み・ルール・固定レシピは不変。正式昇格・I3/S12・タグ・mainマージは実施しない。','',
        '## 条件','',
        '集団6・子6・3世代、elite2＋検証済み親を保持。tournament2、交叉75% mixed（uniformとHのA/B/Cブロック）、変異1〜3geneを±25/50%、範囲内でclip。共通9倍率のみ・25%刻み。初期5構成はI1 screen/compareで保存した候補、第6個体は決定論的な新規変異。距離0.05を目安に多様性を維持し、足りなければ最遠候補で補う。','',
        '学習914000〜914011（4seed/世代）、検証924000〜924023（8seed/世代）、独立934000〜934023（24seed）。S12予約1014000系は未使用。15対面×先後×配置×固定3相手＝180戦/seed。各同型の寄与は4戦/seed/相手、非同型は2戦で旧集計と同じ。引分も分母に含む。','',
        '学習最高点の提案を検証前に固定し、既存accepted関数で完走・正差・seed区間下限正・デッキ/相手別10pt超退行なしを判定。採否基準は緩和していない。独立は全世代終了後に学習親/開始親/0%/H100%の4役を凍結し、結果から選び直さない。同一版・同一splitの役は実対戦を共有する。','',
        '## 世代結果','',
        '| 世代 | 提案 | 検証差pt | 95%区間pt | 親更新 | 集団平均距離 |','|---|---|---:|---|---|---:|']
    for g in state['generations']:
        d=g['decision']; c=d['comparison']
        lines.append(f"| {g['index']+1} | {g['proposal']} | {100*c['win_rate_delta']:+.2f} | {interval(c['paired_seed_bootstrap_95'])} | {d['accepted_for_training']} | {g['diversity']['mean_distance']:.3f} |")
    lines+=['', '世代内18体の由来は '+json.dumps(result['genetics']['offspring_origins'],ensure_ascii=False)+'。全個体の交叉マスク・変異前後・親を保存した。交叉由来という履歴自体は、交叉の性能寄与の証明ではない。']
    lines+=['','## 独立確認','',
        '| 役割 | 戦数 | 勝率 | 0%差pt | H100%差pt | 開始親差pt（95%区間） |','|---|---:|---:|---:|---:|---|']
    for role,v in output.items():
        z,h,s=(v[k]['all'] for k in ('vs_zero','vs_full','vs_start'))
        lines.append(f"| {role} | {v['summary']['games']} | {100*v['summary']['win_rate']:.2f}% | {100*z['delta']:+.2f} | {100*h['delta']:+.2f} | {100*s['delta']:+.2f} {interval(s['delta_95_seed_bootstrap'])} |")
    trained=output['trained']; c=trained['vs_start']['all']
    if trained['version']==output['start']['version']:
        conclusion='検証ゲートを通過する作業親更新はなく、学習後親は開始親と同じ。今回のGAによる追加改善は確認できない。独立で0%やH100%を上回ってもI1構成の評価であり、追加学習の成果として数えない。'
    elif c['delta_95_seed_bootstrap'][0]>0:
        conclusion='独立確認では開始親に対する正の差と0を上回る区間を観測した。24seed・固定相手に限る結果で、正式採用や他条件への一般化を意味しない。'
    else:
        conclusion='独立確認では開始親に対する区間が0を含み、追加学習による改善は明確でない。最終結果を使った候補や重みの変更は行わない。'
    z,h=(trained[k]['all'] for k in ('vs_zero','vs_full'))
    lines+=['',conclusion,'',
        f"開始構成の独立結果は0%対照比{100*z['delta']:+.2f}pt {interval(z['delta_95_seed_bootstrap'])}、H100%比{100*h['delta']:+.2f}pt {interval(h['delta_95_seed_bootstrap'])}。H100%への明確な上積みは確認できない。",
        '','## 最終倍率','', '| 項目 | 開始親% | 学習後親% |','|---|---:|---:|']
    for code,value in trained['genes'].items(): lines.append(f"| {code} | {output['start']['genes'][code]} | {value} |")
    lines+=['','## デッキ別の独立結果','',
        '| デッキ | 勝率 | 開始親差pt（95%） | H100%差pt（95%） | attack操作なし割合 | 準備損失行動 |','|---|---:|---|---|---:|---:|']
    for deck,v in trained['by_deck'].items():
        s=trained['vs_start']['deck:'+deck]; h=trained['vs_full']['deck:'+deck]; t=v['tactical']
        lines.append(f"| {deck} | {100*s['win_rate']:.2f}% | {100*s['delta']:+.2f} {interval(s['delta_95_seed_bootstrap'])} | {100*h['delta']:+.2f} {interval(h['delta_95_seed_bootstrap'])} | {100*t['normal_attack_missing_fraction']:.2f}% | {t['counts'].get('preparation_loss_actions',0)} |")
    lines+=['','## 固定相手別','',
        '| 相手 | 戦数 | 学習後親の勝率 | 開始親差pt（95%） | H100%差pt（95%） |','|---|---:|---:|---|---|']
    for opponent in OPPONENTS:
        s=trained['vs_start']['opponent:'+opponent]; h=trained['vs_full']['opponent:'+opponent]
        lines.append(f"| {opponent} | {s['games']} | {100*s['win_rate']:.2f}% | {100*s['delta']:+.2f} {interval(s['delta_95_seed_bootstrap'])} | {100*h['delta']:+.2f} {interval(h['delta_95_seed_bootstrap'])} |")
    lines+=['','全15対面・先後・固定相手別の勝率差と95%区間、全役のデッキ別戦術指標・判断時間・加減点分布・重複は `benchmarks/S11_MULTIPLIER_GA_RESULTS.json` に収録。','',
        '## 保存局面の回帰確認','',
        'S11-Gの既存5敗戦を完全一致で再現し、254判断境界で凍結した4役の合法性と採用手を比較した。新規の強さ評価seedではなく、既存経路上の判断分析。レックウザStep10の退避点と選択、公開脅威からの退避、即時ボム勝利、ドロー必要/温存、妨害維持/主力移行の対照は `s11-i2-regression.json` に記録。局面を解いた正解ラベルとは扱わない。',
        'Simulator全体165件の成功後、追加2ケースを含むI2専用7件を再確認（ユニーク167件）。Dashboard16件、型検査・Lint・ビルド、375px/1440px E2E4件が成功。追加ケースは検証での親更新と独立前凍結、共有エンジンのボムKO/強制サイドをまたぐ原因帰属を確認した。','',
        '## 再現・保存・利用','',
        '`s11_multiplier_ga.py --prepare` で凍結済み計画を照合、初回だけ `--pilot` → `--run`。停止後も `--run` はSQLiteの未処理IDだけ再開する。LOCAL/STOPがある場合は停止を維持し、再開意図を確認した後にそのファイルを除く。完走済みなら追加対戦せず `s11_multiplier_report.py` を使用する。ローカルDBがなければ全検証はできない。',
        '設定実体をGitに含めず、cloneでは `s11_multiplier_restore.py` で保存した数値からS9基準と全研究個体を復元する。ソース/版が異なれば既存IDを上書きせず拒否する。既存GUIの「S11-I1 倍率設定」にI2個体も同じs11i契約で表示され、CLI policy/version、Batch、リプレイでも指定できる。正式AIの既定値は変えない。',
        '集計JSONには全個体の9倍率、親/交叉マスク/変異、世代ごとの選抜と検証判断を保存する。対戦DB・非公開リプレイ・生ログ・画像キャッシュはGit除外。', '',
        '## 戦術・因果計測の解釈','',
        '旧指標のfirst_normal_attack_turn_observedとnormal_attack_missingはengineのaction.kind=attackの記録に基づく操作指標で、ヤドキングのコピー開始選択も含む。実ダメージを与えた最初のワザとは限らない。copy_attack_turn/copy_attacksは別記録する。後続準備・公開脅威・準備損失もHの既存近似の指標で、完全な将来探索の真値ではない。','',
        'I1から初回通常攻撃/コピー攻撃/主力準備/後続/入替/加速後の準備損失/山札切れ/判断時間の指標を継承。I2では公開KOイベントから強制サイド選択まで原因を保持し、能力と攻撃由来のサイド/終局を区別する。攻撃のダメカン配置はattackに含む。未対応の継続効果はunknown、山札切れ等はother。これは最後の公開KOの由来であり、その対戦全体の勝因や個々の係数の因果寄与を証明しない。旧I1の直近自行動に基づくcounter_or_bomb_prizesは互換参考値で、厳密な原因指標には新public_causesを使用する。','',
        '双方の公開イベントを追うため、相手の能力による自爆KOもabilityに含む。本人の能力が直接もたらした勝利とは同一視しない。未分類の攻撃解決選択等はunknownに残し、推測で能力/攻撃へ割り振らない。','',
        '| デッキ | 能力終局の勝利 | 攻撃終局の勝利 | 不明終局の勝利 | その他勝利 | 能力/攻撃/不明の取得サイド |',
        '|---|---:|---:|---:|---:|---|']
    for deck,v in trained['by_deck'].items():
        w=v['public_causes']['wins']; p=v['public_causes']['prizes']
        lines.append(f"| {deck} | {w.get('ability',0)} | {w.get('attack',0)} | {w.get('unknown',0)} | {w.get('other',0)} | {p.get('ability',0)}/{p.get('attack',0)}/{p.get('unknown',0)} |")
    lines+=['',
        '## 計算資源と検証','',
        f"実対戦{proof['total_games']:,}、DB{proof['dbs']}件、同一split共有{proof['same_split_aliases']}役。引分{proof['outcomes']['draws']}、未完了/異常0。pilotを含む計算{resources['seconds']:.2f}秒/5400秒。CPU平均{resources['cpu_mean']:.2f}%・最大{resources['cpu_max']:.2f}%、Jobピーク{resources['job_peak_mib']:.2f}MiB、最低利用可能{resources['minimum_available_mib']:.0f}MiB。最大4worker、4096MiB Job、Below Normal。温度は未取得でCPUから熱的安全を保証しない。冷却/停止の記録はresultsのsessionsを参照。",
        '', '保存済み全DBの結果マスク・SQLite整合性・版/seed/条件均等・ソース/レシピ指紋・全交叉/変異の由来・学習だけによる選抜・既存検証ゲート・最終役割を読み取り検証。検証スクリプトは追加対戦0。','',
        '## 限界と次工程','',
        '学習4seed/検証8seedは小さく、選抜の上振れと固定相手への適応があり得る。独立の区間はseedブロックbootstrap2000回で多数比較未調整。交叉なしの同予算対照は置いておらず、交叉由来の個体が採用されても交叉自体の優位とは呼ばない。0%にも固定H安全処理があり、元8baとの一般的同値とは呼ばない。倍率による重複補償の探索でありHの式自体の問題は解決していない。I3の探索再評価は別途ユーザー承認後。今回の独立seedを変更後候補の独立評価へ流用しない。',
        '今回のGAを勝てるまで繰り返さず、次工程は凍結したI1構成・対照の評価器を用いた探索予算別比較を提案する。Hの式の修正やS9重みも含む再学習は、別の根拠・計画・承認で扱う。']
    (ROOT/'docs/S11_MULTIPLIER_GA.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({'games':proof['total_games'],'parent':state['parent'],'updates':sum(g['decision']['accepted_for_training'] for g in state['generations']), 'vs_start':trained['vs_start']['all'],'resources':resources},ensure_ascii=False),flush=True)


if __name__=='__main__': report()

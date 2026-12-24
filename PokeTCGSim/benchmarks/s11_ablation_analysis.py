"""Seed-block analysis and reporting for the predeclared S11-I1 study."""
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
from random import Random
import sqlite3
from statistics import mean

from poketcgsim.agents.ablation.policy import CODES
from poketcgsim.agents.optimize import write_json

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT/'data/training_runs/s11-i1-ablation'
BENCH = ROOT/'benchmarks'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))


def load_records(directory, label, opponents):
    records = []
    for o, opponent in enumerate(opponents):
        for side in (0, 1):
            p = directory/f'{label}-o{o}-s{side}.ptcgbatch.sqlite3'
            with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro', uri=True)) as db:
                for (raw,) in db.execute('select report from results order by id'):
                    r = json.loads(raw)
                    records.append({**r, 'side': side, 'opponent': opponent})
    return records


def won(r):
    return int(r['completed'] and r['winner'] == r['side'])


def strata(records):
    groups = defaultdict(list)
    for r in records:
        for group in ('all', 'deck:'+r['decks'][r['side']], 'matchup:'+' / '.join(r['decks']),
                      'opponent:'+r['opponent'], 'order:'+('first' if r['first'] == r['side'] else 'second')):
            groups[group].append(r)
    return groups


def summarize(records):
    counts = Counter()
    for r in records:
        counts['wins' if won(r) else 'draws' if r['completed'] and r['winner'] is None else 'losses' if r['completed'] else 'incomplete'] += 1
        counts['errors'] += r['reason'] == 'error'
    groups = strata(records)
    return {'games': len(records), **dict(counts), 'incomplete': counts['incomplete'],
        'win_rate': sum(won(r) for r in records)/len(records),
        'by_deck': {k[5:]: sum(won(r) for r in v)/len(v) for k, v in groups.items() if k.startswith('deck:')}}


@lru_cache(maxsize=8)
def bootstrap_indices(n):
    rng = Random(91217)
    return [rng.choices(range(n), k=n) for _ in range(2000)]


def ci(values):
    if len(values) < 2:
        return None
    samples = sorted(sum(values[i] for i in indices)/len(values) for indices in bootstrap_indices(len(values)))
    return [samples[49], samples[1949]]


def comparison(candidate, control):
    def key(r):
        return (r['opponent'], tuple(r['decks']), r['seed'], r['first'], r['side'])
    reference = {key(r): r for r in control}
    if len(reference) != len(control) or {key(r) for r in candidate} != reference.keys():
        raise ValueError('Unequal comparison cells')
    result = {}
    for group, records in strata(candidate).items():
        blocks, deltas = defaultdict(list), defaultdict(list)
        for r in records:
            blocks[r['seed']].append(won(r))
            deltas[r['seed']].append(won(r)-won(reference[key(r)]))
        rates = [mean(v) for _, v in sorted(blocks.items())]
        diff = [mean(v) for _, v in sorted(deltas.items())]
        result[group] = {'games': len(records), 'seed_blocks': len(blocks), 'win_rate': mean(rates),
            'win_rate_95_seed_bootstrap': ci(rates), 'delta': mean(diff), 'delta_95_seed_bootstrap': ci(diff),
            'seed_deltas': {str(k): mean(v) for k, v in sorted(deltas.items())}}
    return result


def tactical_summary(records):
    totals = Counter()
    first = defaultdict(list)
    distributions = {k: Counter() for k in CODES}
    candidates = {k: Counter() for k in CODES}
    overlap, candidate_overlap = Counter(), Counter()
    examples = {}
    attack_turns = []
    for r in records:
        t = r['tactical']
        totals.update(t['counts'])
        for k, v in t['first'].items():
            if k != 'last_bomb_turn': first[k].append(v)
        if r['first_attack'][r['side']] is not None:
            attack_turns.append(r['first_attack'][r['side']])
        for code in CODES:
            distributions[code].update({int(k): v for k, v in t['distributions'][code].items()})
            candidates[code].update({int(k): v for k, v in t['candidate_nonzero_distributions'][code].items()})
        overlap.update(t['overlap']); candidate_overlap.update(t['candidate_overlap'])
        for k, v in t['examples'].items(): examples.setdefault(k, v)
    def hist(h):
        total = sum(h.values())
        return {'observations': total, 'positive': sum(n for v, n in h.items() if v > 0),
            'negative': sum(n for v, n in h.items() if v < 0), 'sum': sum(v*n for v, n in h.items()),
            'mean': sum(v*n for v, n in h.items())/total if total else None,
            'histogram': dict(sorted(h.items()))}
    own_turns = totals['own_main_turns']
    decisions = totals['decisions']
    return {'counts': dict(totals), 'normal_attack_missing_fraction': totals['normal_attack_missing']/len(records),
        'first_normal_attack_turn_observed': mean(attack_turns) if attack_turns else None,
        'first_events': {k: {'observed': len(v), 'mean_turn': mean(v)} for k, v in first.items()},
        'attack_legal_turn_fraction': totals['attack_legal_turns']/own_turns if own_turns else None,
        'followup_ready_turn_fraction': totals['followup_ready_turns']/own_turns if own_turns else None,
        'base_action_disagreement': totals['base_disagreements']/decisions if decisions else None,
        'new_score_dominates_base_fraction': totals['new_score_dominates_base']/decisions if decisions else None,
        'selected_feature_points': {k: hist(v) for k, v in distributions.items()},
        'candidate_nonzero_feature_points': {k: hist(v) for k, v in candidates.items()},
        'selected_overlap': dict(overlap), 'candidate_overlap': dict(candidate_overlap), 'examples': examples,
        'wins_by_terminal_reason': dict(Counter(r['reason'] for r in records if won(r))),
        'no_normal_attack_losses': sum(not r['tactical']['counts'].get('normal_attacks', 0) and r['completed'] and r['winner'] == 1-r['side'] for r in records),
        'mean_decision_ms': 1000*sum(r['decision_seconds'][r['side']] for r in records)/sum(r['decisions'][r['side']] for r in records)}


def rank_candidates(state, split, maximum):
    prefix = split+'/'
    control = state['evaluations'][prefix+'zero']
    ranked = []
    for key, v in state['evaluations'].items():
        if not key.startswith(prefix) or key[len(prefix):] in ('zero', 'full') or v['incomplete']:
            continue
        worst = min(v['by_deck'][d]-control['by_deck'][d] for d in control['by_deck'])
        ranked.append({'label': key[len(prefix):], 'delta': v['win_rate']-control['win_rate'], 'worst_deck_delta': worst,
                       'eligible': worst >= -.10})
    ranked.sort(key=lambda r: (not r['eligible'], -r['delta'], -r['worst_deck_delta'], r['label']))
    selected = [r['label'] for r in ranked if r['eligible']][:maximum]
    return {'selected': selected, 'ranking': ranked, 'basis': split, 'maximum': maximum,
            'rule': 'complete, no deck worse than -10pt, overall delta then worst-deck delta then name; not significance'}


def report():
    plan = read(BENCH/'s11-i1-ablation-plan.json')
    state = read(LOCAL/'study-state.json')
    outputs = {}
    for split in ('screen', 'compare', 'confirm', 'formal'):
        if split+'/zero' not in state['evaluations']:
            continue
        opponents = (plan['base'],) if split == 'screen' else plan['opponents']
        control = load_records(LOCAL/split, 'zero', opponents)
        for key in state['evaluations']:
            if not key.startswith(split+'/'): continue
            label = key.split('/', 1)[1]
            records = load_records(LOCAL/split, label, opponents)
            outputs[key] = {'summary': summarize(records), 'comparison': comparison(records, control),
                'tactical': tactical_summary(records),
                'tactical_by_deck': {d: tactical_summary(v) for d, v in
                    ((k[5:], v) for k, v in strata(records).items() if k.startswith('deck:'))},
                'outcome_digest': __import__('hashlib').sha256(json.dumps([(r['state_hash'], r['winner']) for r in records], separators=(',', ':')).encode()).hexdigest()}
    ledger = read(LOCAL/'operations.json')
    samples = [json.loads(line) for line in (LOCAL/'telemetry.jsonl').read_text(encoding='utf-8').splitlines()]
    resources = {'cumulative_compute_seconds': ledger['seconds'], 'sessions': ledger['sessions'],
        'temperature_c': None, 'cpu_mean_percent': mean(s['cpu_total_percent'] for s in samples),
        'cpu_max_percent': max(s['cpu_total_percent'] for s in samples),
        'job_peak_mib': max(s['job_peak_commit_mib'] or 0 for s in samples),
        'minimum_available_mib': min(s['system_available_mib'] for s in samples)}
    result = {'schema': 's11-i1-results-1', 'status': state.get('status'), 'plan': plan,
        'settings': state['settings'], 'formal_settings': state.get('formal_settings', {}),
        'selections': state['selections'], 'evaluations': outputs, 'resources': resources,
        'total_games': sum(v['summary']['games'] for v in outputs.values()),
        'formal_adoption': False, 'ga_training': False}
    regression = BENCH/'s11-i1-regression.json'
    if regression.exists(): result['regression'] = read(regression)
    write_json(BENCH/'S11_ABLATION_RESULTS.json', result)
    def row(key):
        v = outputs[key]; c = v['comparison']['all']; interval = c['delta_95_seed_bootstrap']
        return f"| {key.split('/',1)[1]} | {v['summary']['games']} | {100*c['win_rate']:.2f}% | {100*c['delta']:+.2f} | [{100*interval[0]:+.2f}, {100*interval[1]:+.2f}] | {v['summary']['incomplete']} | {v['tactical']['mean_decision_ms']:.2f} |"
    lines = ['# S11-I1：戦術評価のアブレーション・感度分析', '',
        'S11-Hはユーザー承認済み。I1のみ実施。Hの式・ID、S9重み、正式AI、Baseline、ルール、固定レシピを維持し、GAは実行していない。', '',
        '## 実験条件と解釈', '',
        '同型込み15対面×先後2×候補配置2＝1seed・1相手あたり60戦。同型は各デッキ4戦/seed、非同型は各2戦の寄与で、S11-Fと同じ集計。各デッキは12戦/seed/相手。分母は予定対戦数で引分は勝利に加点しない。',
        'screen=814000〜814001、compare=824000〜824003、confirm=834000〜834007、formal=844000〜844003。screenの相手は8baのみ、後続はBaseline・正式・8ba。将来のI2/S12予約は計画JSON参照。',
        '区間は対戦を独立扱いせずseedブロックのペアbootstrap 2,000回。2/4/8ブロックでは尾部・モデル誤差を十分表せない。多数比較の未調整の記述的区間で、下限が正でも確定した改善・正式昇格の証拠とは呼ばない。',
        '## 段階別の結果', '']
    for split in ('screen', 'compare', 'confirm', 'formal'):
        lines += ['### '+split, '', '| 構成 | 戦数 | 勝率 | 基準差pt | 95% seed区間pt | 未完了 | 判断ms |', '|---|---:|---:|---:|---|---:|---:|']
        lines += [row(k) for k in outputs if k.startswith(split+'/')]
        lines += ['']
    lines += ['## デッキ別・対面別・先後・固定相手', '',
        '全構成のデッキ5種・対面15組・先後・相手別の勝率差と区間は `benchmarks/S11_ABLATION_RESULTS.json` の各comparisonに保持する。', '']
    for label in state['selections'].get('confirm', {}).get('selected', []):
        v = outputs['confirm/'+label]
        lines += ['### 独立確認：'+label, '', '| デッキ | 勝率 | 基準差pt | 95% seed区間pt |', '|---|---:|---:|---|']
        for k, c in v['comparison'].items():
            if k.startswith('deck:'):
                a, b = c['delta_95_seed_bootstrap']
                lines.append(f"| {k[5:]} | {100*c['win_rate']:.2f}% | {100*c['delta']:+.2f} | [{100*a:+.2f}, {100*b:+.2f}] |")
        lines += ['']
    lines += ['## 戦術指標・重複評価', '',
        '各構成とデッキ別に、初回通常攻撃・コピー/主力準備/進化/主力攻撃の観測時期、通常攻撃なし、合法攻撃が存在した自分番の割合、後続準備、退避回数、準備喪失の固定H素点による代理指標、山札切れ敗北、基準との同一観測行動不一致、項目別符号/点数分布を保存した。未観測の時期はnull/欠測であり、攻撃できた試合だけの平均と区別する。',
        'ギガインパクト制限後の次自分番攻撃、ボム後同一番の通常攻撃、妨害攻撃/主力攻撃、ダメカン/ボム後のサイド取得も計測。能力処理による終局はterminal reasonで示し、通常攻撃なしを失策とはしない。',
        '合法攻撃番の分母は少なくとも1回main判断を観測した自分番。準備喪失はraw route_preservation<=−70またはpost_energy<0であり真の最適性ラベルではない。後続は凍結Hのactual_followups定義。試合中の観測を足し合わせた比率で、ゲームごとの単純平均ではない。',
        '選択手と全候補の分布は別保存。全候補分布は非0だけを数え、0件数はcandidate_evaluationsとの差。co-occurrenceと符号・実例を示すが、相関だけで価値の重複や因果関係を断定しない。', '']
    for key in ['compare/zero','compare/full', *['confirm/'+x for x in state['selections'].get('confirm', {}).get('selected', [])]]:
        if key not in outputs: continue
        t = outputs[key]['tactical']
        lines.append(f"- {key}: 通常攻撃なし{100*t['normal_attack_missing_fraction']:.2f}%、合法攻撃番{100*(t['attack_legal_turn_fraction'] or 0):.2f}%、基準行動不一致{100*(t['base_action_disagreement'] or 0):.2f}%、新点優勢{100*(t['new_score_dominates_base_fraction'] or 0):.2f}%。")
    lines += ['', '## 計算資源', '', f"全{result['total_games']:,}戦、累積監視時間{ledger['seconds']/60:.2f}分/90分。CPU平均{resources['cpu_mean_percent']:.2f}%・最大{resources['cpu_max_percent']:.2f}%、Jobピーク{resources['job_peak_mib']:.2f}MiB。温度取得不能。CPU使用率で熱的安全を保証しない。4GiB Job制限、Below Normal、pilot2worker→最大4worker。OS/BIOS/ファン設定は不変。", '',
        '## 限界と次工程', '',
        '第3段階の候補は第2段階後に凍結し、確認結果で倍率を選び直していない。正式ベースへの移植も同じ凍結倍率。I1の独立確認はS12の正式最終と別であり、今回のseedは以後の変更後モデルの独立最終へ再利用しない。',
        'Hの評価式に見つかった構造上の問題は診断と修正案に留める。I2の初期集団・探索範囲は別文書に記録し、I2/I3・GA・正式採用・タグ・mainマージは開始しない。']
    (ROOT/'docs/S11_ABLATION.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    pool = {k: state['settings'][k] for k in ['zero', 'full', *state['selections'].get('compare', {}).get('selected', [])]}
    write_json(BENCH/'s11-i2-initial-population.json', {'schema': 's11-i2-proposed-pool-1',
        'research_only': True, 'selected_before_confirmation': True, 'profiles': pool})
    print('REPORTED', result['total_games'], 'games', flush=True)

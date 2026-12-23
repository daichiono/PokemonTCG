"""Generate J2 review documents from finished fixed results; no games."""
from pathlib import Path
from hashlib import sha256
import json
from s11_deck_study import ROOT,BENCH,read
from poketcgsim.agents.optimize import write_json
from poketcgsim.ui.session import ACTION_NAMES

NAMES={'water':'イルカマン','slowking':'ヤドキング','lucario':'メガルカリオZ','rayquaza':'メガレックウザ','dragapult':'ドラパルト'}
def pct(x):return '未計測' if x is None else f'{100*x:.2f}%'
def number(x):return '未計測' if x is None else f'{x:.2f}'
def interval(x):return '['+', '.join(f'{100*v:+.2f}' for v in x)+']'

def cases_document(result):
    lines=['# S11-J2：レビュー用のデッキ固有経路','',
        '固定レシピの実カードから作った5局面。ノード予算のみの機能確認と、200ms付きの強さ比較は分ける。各予定列は共有エンジンで全手を実行して勝者0を確認したが、B/D1より強いことの証明とはしない。サイド内容やシャッフル後の順番を経路に利用しない。','']
    fields=('win','loss','prizes_taken','prizes_given','attacked','damage','energy_delta','energy_spent','supporter_used','retreat_used','main_ready','followup_ready','public_lethal_risk')
    for i,c in enumerate(result['cases']['cases'],1):
        r=c['selective'];lines+=['## '+str(i)+'. '+NAMES[c['deck']]+' — '+c['label'],'',
            '観測phase：'+c['phase'],'前提：'+json.dumps(c['deckplan']['plans'],ensure_ascii=False),
            'Bの先頭手：'+ACTION_NAMES.get(r['baseline_action']['kind'],r['baseline_action']['kind']),
            'Eの実行先頭手：'+ACTION_NAMES.get(r['final_action']['kind'],r['final_action']['kind']),
            '判断：'+r['reason']+'／上書き '+str(r['overridden'])]
        for title,key in [('基準の完了経路','baseline_route'),('探索で確認した経路','alternative_route')]:
            route=r.get(key)
            if not route:
                lines.append(title+'：比較未完了。')
                continue
            lines+= [title+'：'+' → '.join('P'+str(a['actor']+1)+' '+ACTION_NAMES.get(a['kind'],a['kind']) for a in route['path']),
                '共通サンプル'+str(len(route['results']))+'件の終端評価：'+json.dumps({k:route['results'][0][k] for k in fields},ensure_ascii=False)]
        lines+=['基準の途中列・停止点：'+json.dumps(r.get('baseline_partial'),ensure_ascii=False),
            '未知境界で止めた前半列：'+json.dumps(r.get('conditional_prefixes',[]),ensure_ascii=False),
            '同じ先頭手ならBを維持する。公開のサイド枚数で終局を判定し、未知の取得カードは使わない。','']
    lines+=['## 反例と同値確認','',
        '同じfixtureの取得サイドの内容を変えた試験、チェンジ後の順番とRNGを変えた試験、未知のコピートップ、予算不足、Shadow、plugins無効を専用試験で確認。未知のコピーを都合のよいカードと仮定した成功例は作らない。',
        'plugins無効の5デッキ全ゲームは、同じノード予算のD1と終局hashが一致。機能用seed1644200〜1644207は独立評価へ使わない。','']
    for i,example in enumerate(result['phases']['comparison']['roles']['E']['selective']['examples'][:5],6):
        lines+=['## '+str(i)+'. 独立対戦の上書き例 — '+NAMES[example['deck']],'',
            f"seed {example['seed']}、step {example['step']}、番{example['turn']}。理由{example['reason']}。",
            'Bの先頭手：'+ACTION_NAMES.get(example['baseline_action']['kind'],example['baseline_action']['kind']),
            '実際の先頭手：'+ACTION_NAMES.get(example['final_action']['kind'],example['final_action']['kind']),
            '代替列：'+' → '.join(ACTION_NAMES.get(a['kind'],a['kind']) for a in example['alternative_route']['path']),
            '基準の比較：'+('終端を同条件で比較' if example['baseline_route'] else '未知/地平線等で未完了。代替の終局勝利のみを根拠とする限定例外。'),
            '対戦全体への因果的寄与は未確定。強さ改善の件数として機能例と合算しない。','']
    (ROOT/'docs/S11_DECK_TACTICAL_CASES.md').write_text('\n'.join(lines).rstrip()+'\n',encoding='utf-8')

def main():
    r=read(BENCH/'S11_DECK_TACTICAL_RESULTS.json');assert r['status']=='finished'
    c=r['phases']['comparison'];delta=c['common_A']['E']['all'];direct=c['direct_parent']['E'];e=c['roles']['E'];p=c['roles']['P'];s=e['selective'];resource=r['resources'];plan=r['plan'];checks=read(BENCH/'s11-j2-development-checks.json')
    low=delta['delta_95_seed_bootstrap'][0]
    verdict='改善を支持' if low>0 else '暫定−3pt基準の非劣性を支持、改善未確認' if low>=-.03 else '非劣性・改善とも未確認'
    lines=['# S11-J2：5デッキ固有の戦術・コンボ計画','',
        f"実装・検証を完了しユーザーレビュー待ち。Shadow120＋pilot360＋独立{180*r['scope']['count']:,}＝{r['total_games']:,}戦、引分{r['outcomes']['draws']}、未完了/異常0。",'',
        f"同じ正式AI相手のE−P差{100*delta['delta']:+.2f}pt、95% seed区間{interval(delta['delta_95_seed_bootstrap'])}pt。{verdict}。",'',
        f"Eは平均Headless {s['timing_ms']['all']['mean']:.2f}ms・P95 {s['timing_ms']['all']['p95']:.2f}ms、起動率{pct(s['trigger_rate'])}。平均10ms/P95 100ms/起動10%の参考目標は未達。大量対戦用の研究出発点はP（旧D1）を推奨し、Eを正式AIへ昇格しない。",'',
        '同じA相手で勝敗が変わったのは1844005のルカリオ同型（first0・配置1）1戦だけで、P引分→E勝利。他7seedの勝率差は0。区間下限は0を含み、少数の低頻度な変更に対するbootstrap区間を一般的な安全保証とはしない。','',
        '正式A、固定B、旧CとJ1B D1/D2のソース・式/重み・ID、ルール、固定レシピは保持。D1のB主導/厳格ゲートを出発点とし、攻撃成立だけの上書きには拡張しない。J1Bはユーザー承認済み。J3/J4/S12/S13・GA/I3・正式昇格・タグ・mainマージは行わない。','',
        '## 実装範囲','',
        '`agents/deck_planner/plans/` に5つの独立モジュールを追加。観測からの前提記述、合法候補の順位付け、途中の進捗を分離した。実行順序を固定するスクリプトではなく、S7再構成・S10予算・共有エンジンを使う合法Beamで順序を検証する。',
        'イルカマンはチェンジ/エネルギー/再配置、ヤドキングは本人の既知カードを置くトップ操作とコピー、ルカリオは進化とボム後の既知資源による攻撃、レックウザは色条件/既知加速/移動、ドラパルトは進化/攻撃/公開の残りHPとダメカン配分を記述する。',
        'Bの最上位合法手と汎用の種類多様性を残しつつ、デッキに関係する合法候補を優先する。部分育成や手札改善そのものを上書き利益にしない。同じ先頭手で勝つ継続が見つかってもBを変更せず、certified_same_first_actionとして別記録する。毎回先頭1手だけ実行し、観測後にBを再評価する。',
        'J1Bのゲート/経路終端評価はimportしてそのまま使う。旧パッケージは変更しない。J2用の経路探索は凍結J1Bを基礎に分離し、候補選択と次の2つの限定継続を追加した。共有のエンジン/予算/不確実性判定を再利用し、コピーされた境界処理の差分も試験する。','',
        '## 情報境界と限定的な継続','',
        '未知のドロー、コイン、未知カードの公開、相手の選択で止める。未知境界までの前半列は条件付きとして記録し、勝利と数えない。新たなサンプリング結果を都合のよい現実として確定しない。',
        'チェンジで合法的に見えているカードを選ぶ際のシャッフルでは、未知の順番に触れない既知の場/手札操作だけを継続できる。検索/ドローなどへ進む列は止める。アカデミーで本人の手札から置いた既知のカードの再公開は新しい未知情報ではない。印刷だけが分かる既知トップでも、粒子間で識別が一致しない場合は保守的に停止する。',
        '盲サイドは公開された取得枚数を解決する。仮想的な取得カードは手札・定義・候補・資源価値から除外し、取得前から既知の資源しか使わない。取得内容を変えた同じ盤面でも同じ勝利列が成立する試験を実施。Bの将来の手札内容を予測して継続したとは扱わず、B側は未知境界で比較不能として止める。',
        '両経路が比較不能なら原則B維持。既知資源の代替が全粒子で終局勝利するときだけ、勝利を上回る結果がないことに基づくD1の限定例外を使う。Bが後の未知情報から勝てなかったという証明ではない。相手の選択の先を確定した経路として使わない。','',
        '## 固定条件','', '| 役割 | ID |','|---|---|','| A 正式 | '+plan['versions']['A']+' |','| P 凍結J1B D1 | '+plan['versions']['P']+' |','| E J2 | '+plan['versions']['E']+' |','| S J2 Shadow | '+plan['versions']['S']+' |',
        '', '全候補の補助Bはs11i-2a1e18957f71dfaf（real_followup25%、他100%）。幅4・深度8・256エンジン遷移・2粒子・200ms、B継続にも同じ遷移予算を課す。時間停止時はBへ戻る。原子的処理による安全時間の超過があり得る。',
        f"Shadow1644000〜1644001、pilot1744000〜1744001、独立1844000〜{1844000+r['scope']['count']-1}。PA/EA/EPの3組×同型込み15対面×先後2×配置2＝180戦/seed。pilot速度だけで独立の8/4/2seedを比較前に固定し、結果から設定・seedを追加しない。旧J1/J1Bの独立やS12予約を再利用しない。",'',
        '## Shadow・デッキ記述の発生','']
    shadow=r['phases']['shadow']['roles']['S']['selective']
    lines +=[f"全{shadow['counts']['decisions']:,}判断、探索起動率{pct(shadow['trigger_rate'])}、仮想承認{shadow['counts'].get('approved',0)}、実上書き{shadow['counts'].get('overridden',0)}。ShadowはBの行動を維持し、仮想利益を実勝率へ合算しない。",'',
        'Eの生成プラン分布：'+json.dumps(e['deck_planner']['plan_kinds'],ensure_ascii=False),
        'Eの固有診断：'+json.dumps(e['deck_planner']['counts'],ensure_ascii=False),
        '前提記述の生成数は達成数ではない。条件付きの記述や前半列も別計上し、成功率を高く見せる指標にしない。','',
        '## 独立比較','', '| 組 | AI | 勝 | 敗 | 分 | 勝率 |','|---|---|---:|---:|---:|---:|']
    for duel,ds in c['duels'].items():
        for role,v in ds.items():lines.append(f"| {duel} | {role} | {v['wins']} | {v['losses']} | {v['draws']} | {pct(v['win_rate'])} |")
    lines +=['',f"同じA相手のE−P差：{100*delta['delta']:+.2f}pt {interval(delta['delta_95_seed_bootstrap'])}。直接EPの純勝敗差：(E勝−P勝)/戦数={100*direct['net_win_margin']:+.2f}pt、95% seed区間{interval(direct['net_win_margin_95'])}。",'',
        '勝率は引分を分母に含む。区間はseedブロックbootstrap2,000回の記述的区間、多数比較未調整。AI混合勝率を単純な順位に使わない。','',
        '| デッキ | 同じA相手のE−P差pt（95%） | E上書き率 |','|---|---|---:|']
    for deck,name in NAMES.items():
        v=c['common_A']['E']['deck:'+deck]
        lines.append(f"| {name} | {100*v['delta']:+.2f} {interval(v['delta_95_seed_bootstrap'])} | {pct(e['by_deck'][deck]['selective']['override_rate'])} |")
    lines +=['','全対面・先後・デッキ別の区間は機械結果に保持。戦術指標は同じA相手のP/Eだけを比較する。','', '| 戦術指標（同じA相手） | P | E |','|---|---:|---:|']
    tactical=c['common_A_tactical']
    for label,key in [('attack操作なし','normal_attack_missing_fraction'),('後続準備ターン割合','followup_ready_turn_fraction')]:lines.append('| '+label+' | '+' | '.join(pct(tactical[k][key]) for k in 'PE')+' |')
    lines.append('| 初回attack操作の平均番 | '+' | '.join(number(tactical[k]['first_normal_attack_turn_observed']) for k in 'PE')+' |')
    for label,key in [('準備損失行動','preparation_loss_actions'),('にげる','retreats')]:lines.append('| '+label+' | '+' | '.join(str(tactical[k]['counts'].get(key,0)) for k in 'PE')+' |')
    lines +=['','## 探索・上書き・時間','', '| 指標 | P | E |','|---|---:|---:|']
    values=[p['selective'],s]
    for label,key in [('起動率','trigger_rate'),('上書き率','override_rate'),('代替発見/起動','alternative_rate_per_trigger'),('比較不能/起動','incomparable_rate_per_trigger'),('未知情報却下/起動','uncertainty_rejection_rate_per_trigger'),('実行後達成/上書き開始','actual_goal_rate'),('失効/上書き開始','expired_episode_rate'),('B復帰/上書き','return_B_rate')]:lines.append('| '+label+' | '+' | '.join(pct(v[key]) for v in values)+' |')
    for label,key in [('全判断','decisions'),('起動','triggered'),('承認','approved'),('実上書き','overridden'),('予算停止','budget_stops'),('再計画置換エピソード','episode_replanned'),('達成のうちB関与','actual_goal_B_assisted')]:lines.append('| '+label+' | '+' | '.join(str(v['counts'].get(key,0)) for v in values)+' |')
    lines +=['', 'E起動理由：'+json.dumps(s['triggers'],ensure_ascii=False),'E承認/却下理由：'+json.dumps(s['reasons'],ensure_ascii=False),
        '', '| 時間分類 | P平均/中央値/P95 ms | E平均/中央値/P95 ms |','|---|---|---|']
    for label,key in [('全判断','all'),('探索起動','triggered_True'),('非起動','triggered_False'),('強制/初期配置','forced_True'),('非強制','forced_False')]:lines.append('| '+label+' | '+' | '.join('/'.join(number(v['timing_ms'][key][f]) for f in ('mean','median','p95')) for v in values)+' |')
    lines +=['', f"E最大{s['max_nodes_per_decision']}遷移/判断。Headlessの観測・dispatchを含む時間。参考目標は起動10%、全判断平均10ms/P95 100ms。未達でも勝つまで設定を調整しない。",'',
        '## 検証と資源','',
        f"Simulator全体{checks['full_suite']['passed']}/{checks['full_suite']['total']}＋後追加を含むJ2専用{checks['targeted_tests']}件（ユニーク{checks['unique_tests']}件）、Dashboard16/16、型検査/Lint/ビルド、375px/1440px E2E4/4成功。5代表局面の全列合法性と実fixture勝利、盲サイド内容/RNG/相手未知情報の不変性、plugins無効のD1同一判断・5デッキ同一hash、公開抑制、GUI・リプレイ・保存・バッチを確認。",
        f"旧ソース48ファイルを内容照合、旧J1/J1Bの34DBを追加対戦0で照合。J2の全{r['verification']['dbs']}DBもSQLite/マスク/先後/配置/AI/設定/レシピ/ソース/256遷移を検証した。旧データ互換は列挙したdispatch/履歴接続の2指紋だけを正規化し、任意改変は拒否する。",'',
        f"J1B継承999.624秒とJ2機能確認予約60秒を含む累積{resource['seconds']:.2f}秒（{resource['seconds']/60:.2f}分）/3600秒。CPU平均{resource['cpu_mean']:.2f}%/最大{resource['cpu_max']:.2f}%、Jobピーク{resource['job_peak_mib']:.2f}MiB、最低利用可能{resource['minimum_available_mib']:.0f}MiB。最大4worker・4096MiB・Below Normal、温度未取得。OS/BIOS/ファン不変。CPUから熱的安全性を保証しない。",'',
        '## 再現と限界','',
        '`s11_deck_restore.py`で保存BとE/S/Oを復元し、生成ID一致を確認する。Pは凍結D1。追加対戦せずs11_deck_report.py→s11_deck_document.pyで再集計する。正本data/batch_runs/s11-j2-deck-plansはfinished、operations.active=false。完走--runは再実行しない。STOPとSQLite未処理IDで停止/再開でき、予算を延長しない。',
        '設定実体・DB・生ログ・非公開リプレイ・画像はGit除外。事前計画/結果/派生レビュー例/コード/試験だけを保存。J1Bの再集計は元commit121a8aaの環境を使い、保存候補を新ソースで上書きしない。',
        '幅4/深度8/256遷移と対象の候補順位により見落としがある。カード識別が異なる同じ印刷の既知トップも保守的に止める。未知取得カードを使わないため、本当の観測後なら可能なコンボを計画前には採用しない。相手の任意選択と複数ターンは扱わない。',
        '条件付きの前半列と基準の部分列はGUI/リプレイに記録できる。集計DBの代表例は終端比較中心で、全判断の完全履歴ではない。モデル内勝利/Shadow/実行後の達成を区別し、上書きから対戦勝利への因果関係を断定しない。',
        '上書き開始エピソードの再上書きはreplanned、番終了はexpiredへ移す。B関与達成を別記録し、自己完結した全列の自動実行と混同しない。',
        '小標本・固定5デッキ・同じ計算環境での結果に限る。デッキ別退行、攻撃準備、速度を全体勝率とともにレビューする。正式AI/昇格基準は維持し、J3へ進まずユーザーレビューを待つ。']
    lines +=['', '次に検討するなら、J3へ範囲を広げる前にJ2の費用対効果をレビューする。B継続が既に確定勝利する場合の代替探索省略、条件付き前半列だけで終わる起動の分離、同じ先頭手の継続証明のキャッシュ等が候補。今回の結果を見た実装変更・重み調整・追加seedは行わない。']
    (ROOT/'docs/S11_DECK_TACTICAL_PLANNER.md').write_text('\n'.join(lines).rstrip()+'\n',encoding='utf-8')
    cases_document(r);r['development_checks']=checks;r['document_source_sha256']=sha256(Path(__file__).read_bytes()).hexdigest();write_json(BENCH/'S11_DECK_TACTICAL_RESULTS.json',r)
    print(verdict,100*delta['delta'],interval(delta['delta_95_seed_bootstrap']))

if __name__=='__main__':main()

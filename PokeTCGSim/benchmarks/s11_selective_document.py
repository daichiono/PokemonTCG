"""Human-facing report from completed frozen data; no new matches."""
import json
from pathlib import Path
from hashlib import sha256
from s11_selective_study import ROOT,BENCH,read
from poketcgsim.agents.optimize import write_json
from poketcgsim.ui.session import ACTION_NAMES
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS

DECK_NAMES={'water':'イルカマン','slowking':'ヤドキング','lucario':'メガルカリオZ','rayquaza':'メガレックウザ','dragapult':'ドラパルト'}
def pct(x):return '未計測' if x is None else f'{100*x:.2f}%'
def num(x):return '未計測' if x is None else f'{x:.2f}'
def interval(x):return f'[{100*x[0]:+.2f}, {100*x[1]:+.2f}]'

def case_document(r):
    metadata={f"official:{c['official_id']}":c['name'] for c in read(DEFAULT_SCHEMAS.parent/'rules/official-card-metadata.json')['cards']}
    cases=r['cases']['cases'];lines=['# S11-J1B：判断のレビュー例','',
        '合成の実カード局面、旧Gの再現、明示した比較器の反例、実対戦の例を分ける。仮想経路の利益を実際の勝率改善とは扱わない。実行は毎回先頭1手のみ。相手手札・非公開サイドの内容は表示しない。','']
    def action(a):return ACTION_NAMES.get((a or {}).get('kind'),(a or {}).get('kind','なし'))
    def route(title,v):
        if not v:return [title+'：比較未完了/対象なし。']
        sample=v['results'][0]
        return [title+'：'+' → '.join(action(a) for a in v['path']),
            '終端：'+json.dumps({k:sample[k] for k in ('win','loss','prizes_taken','prizes_given','attacked','damage','energy_delta','energy_spent','supporter_used','retreat_used','main_ready','followup_ready','lost_main','known_hand_value_spent','public_lethal_risk')},ensure_ascii=False),
            f"共通サンプル{len(v['results'])}件で確認。終端の本人の場："+'／'.join(metadata.get(p['card'],p['card'])+('（バトル場）' if p['active'] else '（ベンチ）')+f" 被ダメージ{p['damage']}・エネルギー{len(p['energy'])}枚" for p in sample['own_field'].values())]
    for i,case in enumerate(cases,1):
        lines+=['## '+str(i)+'. '+case['label'],'','例の種類：'+case['type'],'解釈：'+case.get('meaning','旧経路の同一観測で比較。最適戦術の証明ではない。')]
        if case.get('own_active'):lines.append('本人バトル場：'+metadata.get(case['own_active'],case['own_active'])+'／既知の本人手札：'+', '.join(metadata.get(x,x) for x in case.get('own_hand',[])))
        if case.get('public_opponent_active'):lines.append('相手の公開バトル場：'+metadata.get(case['public_opponent_active'],case['public_opponent_active']))
        p=case.get('report')
        if p:
            lines+=['Bの選択：'+action(p['baseline_action']),'起動理由：'+(', '.join(p['triggers']) or '探索不要'),
                '最終選択：'+action(p['final_action'])+'／上書き：'+str(p['overridden'])+'／理由：'+p['reason']]
            lines+=route('基準経路',p.get('baseline_route'))+route('代替経路',p.get('alternative_route'))
            lines.append(f"探索{p['nodes']}遷移。利益が比較できなければB維持。")
        else:
            lines+=['比較器だけの人工的な特徴量対照。自然なBのミス/強さ向上として数えない。',
                '基準：'+json.dumps(case['B_result'],ensure_ascii=False),'代替：'+json.dumps(case['alternative_result'],ensure_ascii=False),
                '承認・理由：'+str(case['decision'])]
        lines+=['']
    natural=[]
    natural +=r['phases']['shadow']['roles']['S']['selective']['examples'][:2]
    for role in 'XY':natural +=r['phases']['comparison']['roles'][role]['selective']['examples'][:1]
    for index,example in enumerate(natural,len(cases)+1):
        lines+=['## '+str(index)+'. '+('Shadowの仮想承認' if example['shadow_only'] else '独立対戦で実際に上書き'),'',
            f"デッキ：{DECK_NAMES[example['deck']]}、seed {example['seed']}、step {example['step']}、番{example['turn']}。",
            'Bの選択：'+action(example['baseline_action'])+'／実際の先頭手：'+action(example['final_action']),
            '理由：'+example['reason']+'。ShadowならBの経路を変更していない。']
        lines+=route('基準経路',example['baseline_route'])+route('代替経路',example['alternative_route'])
        lines+=['基準が比較不能で代替が全サンプル終局勝利の場合は、終局勝利を上回る結果がないことを用いる限定例外。Bが後の未知情報から勝てなかったという証明ではない。',
            '上書き後の対戦勝利を、この1手の因果的な勝因とは断定しない。','']
    (ROOT/'docs/S11_SELECTIVE_TACTICAL_CASES.md').write_text('\n'.join(lines).rstrip()+'\n',encoding='utf-8')

def main():
    r=read(BENCH/'S11_SELECTIVE_TACTICAL_RESULTS.json');assert r['status']=='finished'
    c=r['phases']['comparison'];resources=r['resources'];plan=r['plan'];checks=read(BENCH/'s11-j1b-development-checks.json')
    conclusions=[]
    for role in 'XY':
        delta=c['common_A'][role]['all'];low=delta['delta_95_seed_bootstrap'][0]
        verdict='改善を支持' if low>0 else '暫定−3pt基準の非劣性を支持' if low>=-.03 else '非劣性・改善とも未確認'
        regressions=[DECK_NAMES[k[5:]] for k,v in c['common_A'][role].items() if k.startswith('deck:') and v['delta']<=-.10]
        conclusions.append(f"{'D1' if role=='X' else 'D2'}：同じA相手の差{100*delta['delta']:+.2f}pt、95% seed区間{interval(delta['delta_95_seed_bootstrap'])}pt。{verdict}。デッキ別−10pt以下の観測：{'、'.join(regressions) or 'なし'}。")
    timing_conclusions=[]
    for role,label in [('X','D1'),('Y','D2')]:
        d=c['roles'][role]['selective'];q=d['timing_ms']['all'];performance=r['performance'][role]
        timing_conclusions.append(f"{label}の平均Headless判断{q['mean']:.2f}ms・P95 {q['p95']:.2f}ms。平均10ms/P95 100msの目標は"+('達成。' if performance['mean_10ms_target_met'] and performance['p95_100ms_target_met'] else '未達。'))
    lines=['# S11-J1B：既存AI主導の選択的戦術探索','',
        f"実装・検証を完了しユーザーレビュー待ち。修正後はShadow120＋pilot600＋独立{300*r['scope']['count']:,}＝{r['total_games']:,}戦、引分{r['outcomes']['draws']}、未完了/異常0。",'',*conclusions,'',*timing_conclusions,'',
        '同じA相手の差はD1が1勝、D2が2勝分で、いずれも1545004の1seedだけに生じた。他7seedの勝率差は0。区間下限は0を含むため改善を確認したとは言わず、少数の低頻度な変更に対するbootstrap区間を一般的な安全保証としない。','',
        '正式AIはs6-heuristic-2を維持。Bの式/重み/安全処理・CのJ1パッケージ・ルール・固定レシピは不変。GA停止・I3/J2以降保留。mainマージ・タグ・正式昇格は実施しない。','',
        '## J1レビューと事前分析','',
        'J1は基盤のみユーザー承認、対戦性能は不合格。C−Bの同じA相手の差−22.50pt、通常攻撃操作なし5.83→13.33%、準備損失191→432という旧結果を再利用した。J1のDBは全判断を保存する形式ではなく集計中心なので、固定した勝利/敗北の2対戦を元Cで限定再現し、同じ観測でB/Cを比較した。1戦はhash一致、1戦は500ms時計による経路差を明記。旧データの正確な再生と再現差のある診断を混ぜない。','',
        '| 分類 | 根拠・確認範囲 |','|---|---|',
        '| 目標価値 | 再現の1勝で手札改善9判断。J1全体では計画判断の48.63%。目標の反復と弱体化の因果関係は未確定。 |',
        '| 達成条件 | 部分育成は再現2戦で計3判断。進化・不足エネルギー改善が攻撃や勝利を意味しない機構を確認。 |',
        '| 経路評価 | J1のutilityは目標価値と末端1手の補助評価も利用。経路全体の位置・消費を十分捉えない可能性がある。 |',
        '| 探索候補の不足 | 幅8・深度8・対象数制限がある。今回の2戦から具体的な最適経路の見落としは確定できない。 |',
        '| 探索打切り | 再現勝利側で4判断。時計差もあり、元の独立結果の原因としては断定しない。 |',
        '| 目標維持・変更 | 合法なattackがある観測から別の目標へ進んだ例を5判断で確認。悪手と同義ではない。 |',
        '| 未知情報 | 再現勝利側で条件付き15判断。未知ドローに対する推定と実際の観測を区別する。 |',
        '| その他 | 退避・準備損失の旧集計悪化は確認したが、限定した2戦ではその全機構を直接抽出していない。 |','',
        'Bを維持すればその対戦で勝てた、Cの選択が勝因だった、とは結論しない。2再現ではBより有効だったCの判断を確定できず、J1の合法な複数行動勝利例も優越性の証明とは扱わない。`s11-j1b-diagnosis.json`に観測された例を保存した。','',
        '## アーキテクチャと起動条件','',
        '`agents/selective/` にBaseline Decision、trigger、search、comparator/gate、観測アダプター、diagnosticsを分離。毎判断Bが全合法手を評価し、選択/候補順/内訳を保存。起動しない場合も上書き却下時もBの選択をそのまま返す。J1のGoals/逆算、S7再構成、S10 Budget/観測キー/共有エンジン、J1の未知情報境界・合法Beamの構造を再利用した。Cのコードを変更しない。','',
        'T1は公開の勝利可能性（残りサイド、相手場の枚数、既知の準備手段）、T2は進化・手貼り・加速等の組合せによる既知の攻撃準備、T3はボムと攻撃等の追加取得、T4はBの移動/エネルギー操作が既存経路を壊す投影、T5は即時損失/公開の致死配置への移動。D1はT1/T5、D2はT1〜T5を扱う。公開脅威は可能性の指標で、未確認の相手手札を確定扱いしない。','',
        '初期配置・main以外の強制選択・単一合法手・Bが認識した即時勝利・探索無効・起動条件なしでは探索しない。通常の手札改善/検索/部分育成を独立した探索目標にしない。必要な準備行動は起動済みの合法経路内に含める。','',
        '## 経路比較とOverride Gate','',
        'B先頭手→以後もBの継続と、別の先頭手から始まる合法Beamを、同じS7初期粒子・同じ8行動地平線・同じ終端条件・同じroot-to-leaf評価で比較。基準経路の遷移も256回の共有上限へ課金する。末端1手の点と目標達成点を比較しない。',
        '終端は本人番終了または終局。未知ドロー/新しいカード情報/コイン/シャッフル/相手選択で止める。両粒子の結果が偶然一致しても未知を既知に変えない。サイドは内容を利用せず強制取得枚数のみ解決し、その後の未知カードを使わない。未達の部分経路だけでは上書きしない。',
        '通常は両経路の比較完了が必須。例外は、代替が既知の経路で全粒子終局勝利を確認でき、Bが未知境界で止まる場合だけ。確定勝利より上の結果はないという根拠で採用し、B側の未観測の結果を敗北とは扱わない。この例外もログに残す。','',
        '終端評価は勝敗、取得/供与サイド、実ダメージとattack成立、エネルギー純増減/既知消費、手貼り/サポート/にげる使用、進化/場の配置、主力/後続の準備、既知手札価値の消費、山札/トラッシュ枚数、失った主力、公開脅威を記録する。利益は勝利→敗北回避→サイド改善→攻撃成立/準備維持の辞書順で判定し、手札増加や部分育成を攻撃と同点にしない。',
        'D1は確定勝利/即時敗北回避のみ。D2は追加サイド、攻撃、準備維持も許可するが、確定勝利するBを変更せず、既に得られるサイドや主力/後続準備を悪化させない。追加のエネルギー消費、既知手札消費、主力喪失、新たな公開致死脅威にも保守的なガードを置く。閾値は固定の設計値で、勝率から最適化していない。',
        '先頭1手だけ実行し、次の観測からBを改めて評価する。前計画のためだけに行動を強制せず、利益がなくなればBへ戻る。旧経路の次手の合法性も失効指標として記録する。','',
        '## 独立評価の停止と修正','',
        f"旧D候補の独立評価は比較器の反例で停止し、保存済み{r['invalidated_attempt']['saved_independent_game_count']:,}戦を無効化した。勝率を見て修正したのではなく、確定勝利を非勝利攻撃へ替え得ること、取得サイドを減らして攻撃へ替え得ることを機能反例で検出した。旧ソース/設定/DB/時計/seedを保持し、結果に合算しない。",
        'ユーザーが新ID・未使用seedによる再評価を明示承認した。修正は確定勝利保護、取得サイド保護、資源/主力ガードと診断の明確化。旧1244000系・無効化した1544000系・S12予約は再利用しない。新設定を再凍結した後は変更しない。','',
        '## 候補・計算条件','',
        '| 役割 | ID |','|---|---|',
        '| A 正式 | '+plan['versions']['A']+' |','| B 固定基準 | '+plan['versions']['B']+' |',
        '| C 旧J1（保存のみ） | s11j-cf6cd838ac571baa |','| D1 厳格 | '+plan['versions']['X']+' |','| D2 戦術拡張 | '+plan['versions']['Y']+' |',
        '', '基準はreal_followup25%・他100%。D1/D2は同じ評価/予算/サンプル数で、起動と許可範囲だけを切り替える。幅4・深度8・256エンジン遷移・粒子2・時間安全上限200ms。ノードが主予算で、時計停止時は比較の途中結果を採用しない。原子的処理を中断しないため200ms超過はあり得る。',
        '修正版Shadow1344300〜1344301（120戦）、pilot1444100〜1444101（600戦）、独立1545000〜'+str(1545000+r['scope']['count']-1)+f"（{r['scope']['count']}seed）。独立はBA/D1A/D2A/D1B/D2Bの5組、同型込み15対面×先後2×配置2＝300戦/seed。性能だけで8/4/2の範囲を事前固定。全体AI混合勝率で順位をつけず、同じA相手の条件ペア差と直接対戦を分ける。区間はseedブロックbootstrap2,000回、少数seed・多数比較未調整の記述的区間。",'',
        '## Shadow結果','']
    shadow=r['phases']['shadow']['roles']['S']['selective'];counts=shadow['counts']
    lines +=[f"探索{counts.get('triggered',0):,}/{counts.get('decisions',0):,}判断（{pct(shadow['trigger_rate'])}）、代替発見率{pct(shadow['alternative_rate_per_trigger'])}、仮想承認{counts.get('approved',0)}、実上書き{counts.get('overridden',0)}。起動理由："+json.dumps(shadow['triggers'],ensure_ascii=False),
        '理由別：'+json.dumps(shadow['reasons'],ensure_ascii=False),
        'Shadowは実際にBを選ぶ。確定勝利経路の発見も仮想的な比較結果であり、勝率改善に加算しない。','',
        '## 独立対戦結果','', '| 組 | AI | 勝 | 敗 | 分 | 勝率 |','|---|---|---:|---:|---:|---:|']
    labels={'A':'A','B':'B','X':'D1','Y':'D2'}
    for duel,ds in c['duels'].items():
        for role,s in ds.items():lines.append(f"| {duel} | {labels[role]} | {s['wins']} | {s['losses']} | {s['draws']} | {pct(s['win_rate'])} |")
    lines +=['',*conclusions,'']
    for role in 'XY':
        d=c['direct_B'][role];lines.append(f"{labels[role]}−B直接対戦の純勝敗差：{100*d['net_win_margin']:+.2f}pt、95% seed区間{interval(d['net_win_margin_95'])}pt。これは同じA相手の勝率差と別の量。")
    lines +=['','## デッキ別・戦術指標','', '| デッキ | D1−B対A差pt（95%） | D2−B対A差pt（95%） |','|---|---|---|']
    for deck,name in DECK_NAMES.items():
        x=c['common_A']['X']['deck:'+deck];y=c['common_A']['Y']['deck:'+deck]
        lines.append(f"| {name} | {100*x['delta']:+.2f} {interval(x['delta_95_seed_bootstrap'])} | {100*y['delta']:+.2f} {interval(y['delta_95_seed_bootstrap'])} |")
    lines +=['', '| 同じA相手の指標 | B | D1 | D2 |','|---|---:|---:|---:|']
    t=c['common_A_tactical']
    for label,key in [('通常attack操作なし','normal_attack_missing_fraction'),('後続準備ターン割合','followup_ready_turn_fraction')]:lines.append('| '+label+' | '+' | '.join(pct(t[k][key]) for k in 'BXY')+' |')
    lines.append('| 初回attack操作の平均番 | '+' | '.join(num(t[k]['first_normal_attack_turn_observed']) for k in 'BXY')+' |')
    for label,key in [('準備損失行動','preparation_loss_actions'),('にげる回数','retreats')]:lines.append('| '+label+' | '+' | '.join(str(t[k]['counts'].get(key,0)) for k in 'BXY')+' |')
    lines +=['','全15対面・先後・相手別/デッキ別区間はJSONに保存。attack操作はコピー開始を含み、実ダメージの最初の番とは限らない。準備/脅威/後続はH由来の近似も含む。','',
        '## 上書きと性能','', '| 指標 | D1 | D2 |','|---|---:|---:|']
    summaries=[c['roles'][k]['selective'] for k in 'XY']
    for label,key in [('探索起動率','trigger_rate'),('代替発見率/起動','alternative_rate_per_trigger'),('上書き率/全判断','override_rate'),('比較不能率/起動','incomparable_rate_per_trigger'),('未知情報による却下率/起動','uncertainty_rejection_rate_per_trigger'),('実行後の達成/上書き開始','actual_goal_rate'),('失効/上書き開始','expired_episode_rate'),('B復帰/上書き','return_B_rate')]:lines.append('| '+label+' | '+' | '.join(pct(s[key]) for s in summaries)+' |')
    for label,key in [('全判断数','decisions'),('起動数','triggered'),('代替発見数','alternative_found'),('上書き承認数','approved'),('実上書き数','overridden'),('比較不能数','incomparable'),('予算停止数','budget_stops'),('再計画で置換したエピソード','episode_replanned'),('実達成のうちB関与','actual_goal_B_assisted')]:lines.append('| '+label+' | '+' | '.join(str(s['counts'].get(key,0)) for s in summaries)+' |')
    for role,s in zip('XY',summaries):
        lines +=['',labels[role]+'起動理由：'+json.dumps(s['triggers'],ensure_ascii=False),labels[role]+'承認/却下理由：'+json.dumps(s['reasons'],ensure_ascii=False),
            f"{labels[role]}のB選択維持件数：{s['counts']['decisions']-s['counts'].get('overridden',0):,}。最大{s['max_nodes_per_decision']}遷移。"]
    lines +=['','全判断・起動/非起動・強制/非強制の時間を分離。Headlessの観測/dispatchを含み、計画内時計だけの値と混ぜない。','',
        '| 時間分類 | D1 平均/中央値/P95 ms | D2 平均/中央値/P95 ms |','|---|---|---|']
    for label,key in [('全判断','all'),('探索起動','triggered_True'),('非起動','triggered_False'),('強制・初期配置','forced_True'),('非強制','forced_False')]:
        lines.append('| '+label+' | '+' | '.join('/'.join(num(s['timing_ms'][key][v]) for v in ('mean','median','p95')) for s in summaries)+' |')
    lines +=['', '目標は起動率10%以下・平均10ms以下・P95 100ms以下。達成の可否は実測を上表とJSONに示す。原子的処理の最大時間もJSONに保持する。J1の97.36msは旧条件の参考値で、同一実行の速度比とは扱わない。','',
        f"累積予算消費{resources['seconds']:.2f}秒（{resources['seconds']/60:.2f}分）/3600秒。失敗・無効化した実行と機能確認用の保守的60秒枠も含む。CPU平均{resources['cpu_mean']:.2f}%/最大{resources['cpu_max']:.2f}%、Jobピーク{resources['job_peak_mib']:.2f}MiB、最低利用可能{resources['minimum_available_mib']:.0f}MiB。最大4worker・4096MiB Job・Below Normal。温度未取得。OS/BIOS/ファンは変更しない。CPUだけで熱的安全性を保証しない。",'',
        '## 回帰・保存・再現','',
        f"Simulator {checks['simulator']['passed']}/{checks['simulator']['total']}、専用{checks['selective_tests']}件、Dashboard16/16、型検査・Lint・ビルド成功、375px/1440px E2E4/4。探索無効の5デッキ完走とShadowの同一ゲームhash、判断/候補順の一致、元状態不変、非公開順/RNG同値、合法経路、即時勝利保護、サイド保護、資源過剰、時計/ノード復帰、計画失効、GUIの公開抑制、リプレイ/バッチ接続を確認。",
        '旧DB互換は列挙したdispatch/Headless計測追加の2ファイルだけを正規化し、任意のルール/評価/探索/設定改変は拒否する。旧CのpackageバイトとIDを保持した。リプレイは記録ノード上限で再計算し、時計打切りはB選択の再検証として扱う。時計以外の診断の改変も比較する。',
        f"修正版の全{r['verification']['dbs']}DBについてSQLite整合性、IDマスク、15対面/先後/配置、AI/設定/ソース/レシピ指紋、最大256遷移を照合した。旧無効データは別フォルダで保持し、修正版の勝率へ合算しない。",'',
        '`s11_selective_restore.py`は保存Bと現在の設定を復元しID一致を確認する。旧Cは元J1の保存設定を維持。`s11_selective_report.py`→`s11_selective_document.py`は完了済みDBの再集計のみで追加対戦0。完走した--runを再実行しない。STOPは正本ディレクトリ直下、再開はSQLiteの未処理IDだけ。源の異なるIDを上書きしない。',
        '正本はdata/batch_runs/s11-j1b-selective-v2。旧無効実行はs11-j1b-selective、再現ソースはそのreproduction_sources。元commit6cfd649の別checkoutへ保存ソースを重ねれば旧Dの指紋を再現できる。DB/設定実体/私的リプレイ/画像/生ログはGit除外。承認記録と計画/派生集計/合成例/コードだけを保存する。','',
        '## 限界と次工程','',
        '全体の区間だけで正式採用を決めない。8seedは小さく、固定5レシピ・対戦相手・安全時計/CPU環境の範囲に限る。デッキ別の大きな退行は個別レビューする。勝つまでseed/設定を追加せず、この結果で終了する。',
        '有限粒子だけを根拠に未知のドローを確定扱いしないが、カード効果の新種や境界検出漏れまで保証する形式証明ではない。公開脅威、主力/後続の準備、資源価値の閾値も近似であり、相手の将来応答や複数ターンの交換は探索しない。',
        '未知情報による却下率はBの未知境界で比較不能と判定した判断が分母起動数に占める割合。時計/ノードで診断完了前に戻った判断の不確実性は含まず、遭遇した未知境界総数と区別する。',
        '実行後達成は上書き開始エピソードに対する観測述語。再上書きは直前をreplannedへ移し、番終了はexpiredへ移す。Bの強制処理が関与した達成を別計上する。上書きから勝利へ至っても、その手の勝因としての効果は未確定。基準経路が比較不能な確定勝利例も、Bが後に勝てなかったことの証明ではない。',
        '次の研究の出発点としてはD1を推奨する。速度の暫定目標を満たし、D2の追加利益は同じA相手で1勝分に留まる一方、D2は平均/P95の目標を超えた。攻撃準備損失はB139→D1 145/D2 141と増え、後続準備もわずかに低下しており、戦術全般の改善とは扱わない。正式AIは維持し、J2へ進むかはユーザーレビューを待つ。',
        'J2に進むなら今回の起動/比較/ゲートを前提に、固有の攻撃経路だけを段階的に追加する。今回J2・GA・I3・S12/S13は実装しない。基準経路が未知で中断したときの部分列は現ログでは保存しておらず、比較不能の理由とBの先頭手、確定勝利の代替列を示す。将来の診断拡張候補とする。']
    (ROOT/'docs/S11_SELECTIVE_TACTICAL_PLANNER.md').write_text('\n'.join(lines).rstrip()+'\n',encoding='utf-8')
    case_document(r);r['development_checks']=checks;r['document_source_sha256']=sha256(Path(__file__).read_bytes()).hexdigest()
    write_json(BENCH/'S11_SELECTIVE_TACTICAL_RESULTS.json',r)
    print('\n'.join(conclusions))

if __name__=='__main__':main()

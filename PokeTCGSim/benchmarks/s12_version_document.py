"""Render the registered-version comparison; no adoption or policy changes."""
from s12_versions import ROOT, BENCH, read
from s12_atomic import write_json


def pct(v):return f'{100*v:.2f}%'


def ci(stat):
    low,high=stat['seed_95pct_pt']
    return f"{stat['delta_pt']:+.2f} [{low:+.2f}, {high:+.2f}]"


def prefix(path,text):
    marker='<!-- S12-VERSIONS-HISTORY -->'
    old=path.read_text(encoding='utf-8')
    if marker in old:old=old.split(marker,1)[1].lstrip('\n')
    path.write_bytes((text.rstrip()+'\n\n'+marker+'\n\n'+old).encode('utf-8'))


def main():
    r=read(BENCH/'S12_VERSION_RESULTS.json');v=read(BENCH/'S12_VERSION_VALIDATION.json')
    table=['|構築変更・本人AI|旧版 勝/敗/分|新版 勝/敗/分|旧→新 得点率|得点率差pt・95%区間|勝率差pt・95%区間|',
           '|---|---:|---:|---:|---|---|']
    matchups=['|変更・相手固定版|C 得点率差pt・95%区間|F 得点率差pt・95%区間|','|---|---|---|']
    tactics=['|版・本人AI|マリガン率|初進化未観測率 / 成立時turn|初攻撃操作未観測率 / 成立時turn|初直接ダメージ攻撃未観測率 / 成立時turn|',
             '|---|---:|---:|---:|---:|']
    usages=[];interpretations=[]
    for family,old,new in (('water','water-v1.0','water-v1.1'),('lucario','lucario-v2.1','lucario-v2.2')):
        for role in ('C','F'):
            x=r['groups'][old+'__'+role];y=r['groups'][new+'__'+role];d=r['version_comparisons'][family+'__'+role]
            a,b=x['overall'],y['overall']
            table.append(f"|{old}→{new} / {role}|{a['wins']}/{a['losses']}/{a['draws']}|{b['wins']}/{b['losses']}/{b['draws']}|{pct(a['score_rate'])}→{pct(b['score_rate'])}|{ci(d['score_difference'])}|{ci(d['win_difference'])}|")
            low,high=d['score_difference']['seed_95pct_pt']
            verdict='改善方向の区間' if low>0 else '低下方向の区間' if high<0 else '区間が0を含み方向は未確定'
            interpretations.append(f"- {family}/{role}：{ci(d['score_difference'])}pt、{verdict}。")
        for opponent in ('water-v1.0','slowking-v2.9','lucario-v2.1','rayquaza-v1.0','dragapult-v1.0'):
            matchups.append('|'+family+' / '+opponent+'|'+ '|'.join(ci(r['version_comparisons'][family+'__'+role]['by_opponent_recipe'][opponent]['score_difference']) for role in ('C','F'))+'|')
    for name,g in r['groups'].items():
        entries=[]
        for field in ('first_evolution','first_attack','first_direct_attack_damage'):
            x=g['tactical'][field];turn=x['global_turn_when_observed']['mean']
            entries.append(pct(x['not_observed_fraction'])+' / '+(f'{turn:.2f}' if turn is not None else '未観測'))
        tactics.append('|'+name+'|'+pct(g['mulligan_fraction'])+'|'+'|'.join(entries)+'|')
        if g['version'] in ('water-v1.1','lucario-v2.2'):
            usage=g['new_card_usage'];usages.append(f"- {name}（960視点）：ギリー使用{usage['gilly_casts']}回、取得{usage['gilly_cards_retrieved']}枚、0枚終了{usage['gilly_finished_empty']}回、汎用base評価のみのギリー行動{usage['gilly_generic_base_only_actions']}回。ベルト付属{usage['belt_attached']}回（バトル場{usage['belt_attached_active']}回）、ベルト付き攻撃{usage['attacks_with_belt']}回。")
    interactions=[]
    for family,x in r['AI_change_sensitivity_interactions'].items():
        low,high=x['seed_95pct_pt'];interactions.append(f"- {family}：ΔF−ΔC = {x['F_version_delta_minus_C_version_delta_pt']:+.2f}pt [{low:+.2f}, {high:+.2f}]。")
    resource=r['resource'];scope=r['scope']
    doc=f'''# S12：ルカリオ・水の実在レシピ版比較

承認された追加カードの実装・回帰後、24未使用seedで凍結した**6,912実戦を全件完走**した。未完了{r['physical_incomplete']}、対戦エラー{r['physical_errors']}、引分{r['physical_draws']}。C/Fの方策・評価式・重みと、登録レシピのID/枚数/hashを維持した。構築の自動採否は行っていない。正式AIはAのまま、承認済みのC条件付き推薦を維持してユーザーレビューを待つ。

## 比較条件

対象はルカリオ2.1/2.2と水1.0/1.1、本人AI C/F、共通相手AI C/F、固定旧5レシピ。各版×本人AIは960視点、先後/AI配置均等、各相手レシピ192視点。新旧同型でも相手側の旧版を維持した。完全一致条件のみ共有し、実6,912戦と延べ7,680視点を区別する。

独立比較seed1014100〜1014123。既存4,262DBの使用範囲を照合後、コード/ルールrevision5/参照/入力/相手/1000step・90秒上限/本数を凍結した。pilot3544000の288戦（2worker）は57.735秒、余裕込み比較予測{scope['predicted_comparison_seconds_safety_1_6']:.3f}秒に対し実測{resource['compare_session_seconds']:.3f}秒。比較開始後の追加seed・調整・再最適化はない。

[事前計画](S12_VERSION_COMPARE_PLAN.md)、[公式根拠・カード検証](S12_VERSION_CARD_SUPPORT.md)、`s12-version-plan.json` / `s12-version-scope.json` / `s12-version-analysis-freeze.json`を保存した。元のChampion独立評価はrevision4として保持し、今回の勝率へ合算していない。

## 新版−旧版

{chr(10).join(table)}

勝率は勝/完走、得点率は（勝+0.5×分）/完走。差は同じ相手AI/相手レシピ/先後/配置/seedを対応させ、24seedブロック平均のbootstrap2,000回・分析乱数91217で95%区間を計算した。4つの系統×AI比較と対面・戦術の細分は多重比較未調整。得点率差と勝率差を混同せず、区間が0を含む場合を同等性証明にしない。

{chr(10).join(interpretations)}

変更は複数カードの追加/削除/枚数差を含むため、ベルト/ギリー単体の因果効果ではない。対応seedでも、レシピ順序・カード枚数・行動に伴う乱数消費の差により同じカードの配置や判断経路は保証されない。結果は現AI・実装済み効果・固定相手に条件付けられる。

## AIによる構築評価傾向の差

「Fの新版−旧版」から「Cの新版−旧版」を引いた対応比較：

{chr(10).join(interactions)}

C/Fの系統は共通で、別AIであること自体が独立した評価観を保証しない。この区間は構築変化への感度の差で、F単体の強さや人間との一致を測るものではない。結果からカード枚数や採用を自動決定しない。

## 対面別

各相手192視点/版/本人AI。以下の区間も探索的・未調整。

{chr(10).join(matchups)}

## 既存戦術指標

global turnを使用し、成立時の平均と未観測率を併記する。初攻撃操作は通常attack、初直接ダメージ攻撃はattack/copy_attack時の正のdamageイベントという既存定義。効果のみの攻撃、後段対象選択のダメージ、色別不足、将来の準備、因果的事故率はこの表では測っていない。

{chr(10).join(tactics)}

ギリー/ベルトの使用観測（カード単体の効果量ではない）：

{chr(10).join(usages)}

新カードの効果はルールで解決するが、ギリーへ専用の検索優先順位は追加せず、共有評価器の打点予測へベルト50を加えてもいない。Fは既存の正規ルール遷移を使える範囲で追加効果を観測する。未知の行動を汎用評価する限界も含む今回の構築比較であり、プレイヤーが使いこなした場合の優劣とは区別する。

## 品質・互換性・資源

新カード9テストを含む全体291/291（213.828秒）、追加集計2/2（ユニーク293）、Dashboard18/18、型/Lint/build、375/1440px E2E4/4成功。初回全体回帰のrevision期待値1件の修正前178.352秒も機能枠に計上した。旧164DBの整合/byte不変/現版再開拒否、保持したrevision4コードで98DBの条件を照合。既存AI94 Pythonファイルのbyte不変を確認。共有Headlessは変更せず、研究用コピーの版キー→family対応を旧Cの勝敗/終局一致で確認した。

新8DB（pilot4＋比較4）は全条件/ID/マスク/指紋とSQLite整合を照合し、operations.active=false。公開マスクから6,912件と全ての得点/勝率差区間・AI感度差区間を追加0戦で再計算した。raw DB・隠れ状態・依存物・画像キャッシュはGitへ含めない。

S12累積 **{resource['cumulative_seconds']:.3f}/7,200秒（{resource['cumulative_seconds']/60:.2f}分）** ＝継承3564.689＋機能予約600＋今回session{resource['new_session_seconds']:.3f}。残り{(7200-resource['cumulative_seconds'])/60:.2f}分。最大4worker/4096MiB Windows Job/Below Normal、連続50分未満、温度未取得。Job peak{resource['sampled_job_peak_commit_mib']:.2f}MiB、worker peak RSS{resource['worker_peak_rss_mib']:.2f}MiB。CPUはシステム全体の観測で温度の代用にはしていない。

## 再集計と次段階

完了済み--run、旧凍結audit、旧Champion reportを現ルールで再実行しない。追加0戦は`s12_version_report.py`→`s12_version_verify.py`→`s12_version_document.py`。公開成果だけなら` s12_version_verify.py --archive`を使う。byte同一ソースは`S12_VERSION_SOURCE_ARCHIVE.json`と再現zipで保持し、実行用の復元は隔離checkoutに限定する。旧revision4の照合は保持した9a96abaで行う。

今回の1014100〜1014123、pilot3544000、機能3644200/3644201は変更後AIの新独立へ流用しない。評価式/重み/正式AI・レシピの変更、main/タグ・S13以降の実装はしていない。承認されたS12の2組比較は完了したが、任意の未対応構築や全人間プレイの妥当性を認証するものではない。S13の版選択/比較/Dashboard連携とS14教師データ/Coachingは要件のまま、次の指示を待つ。
'''
    (ROOT/'docs/S12_VERSION_COMPARISON.md').write_bytes(doc.replace('` s12_version_verify','`s12_version_verify').encode('utf-8'))
    latest=read(BENCH/'S12_CHAMPION_RESULTS.json')
    latest.update(status='approved_S12_version_comparison_completed_review_required',current_phase='registered_version_comparison_revision5',
                  current_rule_revision='5',current_card_effect_revision=r['card_effect_revision'],
                  rule_revision_scope='historical initial/Champion audit; current_rule_revision labels latest phase',
                  construction_version_comparison=r,version_comparison_validation=v,
                  resources=resource,approved_conditional_C_recommendation_maintained=True,
                  formal_AI_changed=False,AI_formula_weights_or_recipes_changed=False,
                  new_version_comparison_seeds_consumed=list(range(1014100,1014124)),
                  S12_approved_requested_comparison_scope_complete=True,
                  new_strength_matches=22620,
                  new_strength_match_count_scope='prior15420 + version pilot288 + version comparison6912; no win-rate pooling across rules; excludes speed1440 and functional tests')
    write_json(BENCH/'S12_CHAMPION_RESULTS.json',latest)
    info=f'''# 最新：S12登録版比較まで完了

承認済みのC条件付き推薦を維持し、ベルト/ギリーをrevision5で実装した。ルカリオ2.1/2.2・水1.0/1.1のC/F比較6,912戦は全件完走。正式AI・式・重み・登録レシピは不変。[版比較結果](S12_VERSION_COMPARISON.md)・[カード検証](S12_VERSION_CARD_SUPPORT.md)。前半の「未対応のため比較保留」は当時の履歴で、今回の2組については解除した。

{chr(10).join(interpretations)}

AI感度差は版比較報告のΔF−ΔCを参照。人間の最善手や単独カードの因果効果・任意構築の評価能力は未認証。S12旧独立の成績はrevision4として保持し、以下のChampion推薦は正式昇格ではない。今回の累積は{resource['cumulative_seconds']:.3f}/7200秒、レビュー待ち。

## 以下は承認済みの独立評価・推薦の履歴
'''
    prefix(ROOT/'docs/S12_CHAMPION.md',info)
    limits='''# 最新：実在2組の版比較後の限界

マキシマムベルト/ギリーの未対応ゲートはrevision5で解消し、登録済みルカリオ2.1/2.2・水1.0/1.1をC/Fで対応比較した。結果は [版比較報告](S12_VERSION_COMPARISON.md)。以前の「構築比較0戦」は履歴とする。

既存AIの式・重み・専用戦術は維持したため、ギリーの選択は汎用評価、ベルト付属先や打点見積もりにも既存の限界がある。効果が正しく解決されることと、AIが人間並みに使いこなすことは別。C/Fは同系統で、2組の評価傾向が一致しても任意構築での独立な妥当性を保証しない。

対応seedでも同じ手札・サイド・山札順・乱数消費の一致を保証しない。複数カードを同時変更した構築の差で、ベルト/ギリー単体の因果効果ではない。4つの系統×AI比較と対面・戦術細分は多重比較未調整。未観測指標の分母・条件付き平均を明記する。

水1.1は公式コードと60枚一致、ルカリオ2.2の新仮IDは検証済みの同効果公式例を用いた。所持印刷版・所持数は未確認のまま、版コードも不明はnull。自動統合や代替カードはしていない。

旧revision4のChampion評価はそのまま保持し、新版比較と勝率を合算しない。正式AI変更や既存Baseline非退行ゲートの緩和はない。S13以降は要件のみ、次の指示を待つ。

## 以下は独立評価時点の限界記録
'''
    prefix(ROOT/'docs/S12_AI_LIMITATIONS.md',limits)
    print('DOCUMENTED registered-version comparison; approved C conditional recommendation retained')


if __name__=='__main__':main()

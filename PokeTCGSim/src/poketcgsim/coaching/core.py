"""Only permitted observation crosses this evaluation boundary. No transitions."""
from copy import deepcopy
from dataclasses import fields
from functools import lru_cache
import json

from poketcgsim.agents.versions import CURRENT, choose_version
from poketcgsim.agents.policy import REASON_NAMES
from poketcgsim.agents.tactical.features import NAMES
from poketcgsim.domain.game import Action, Attack, Definition, Pokemon
from poketcgsim.teaching.records import plain, digest
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS

SCHEMA='s14-b-coaching-1'
CONDITIONAL_C='s11i-2a1e18957f71dfaf'
REFERENCES=(CONDITIONAL_C,CURRENT)
MAX_CANDIDATES=20000
LIMITATIONS=(
    '評価点は既存AIの優先度であり、勝率・正解確率・人間の意図ではありません。',
    '相手手札、未確認の山札順・サイド、選択後に判明した情報は評価していません。',
    '未知のドロー・コイン・相手応答を確定せず、将来の勝利を保証しません。',
    'Cの推薦は対応済みレシピに限る条件付きです。ベルトの打点やギリーの用途など未十分評価の要素が残ります。',
    '内訳は評価式に含まれた要素の説明であり、選択が悪手だったという証明ではありません。',
)


def action_from(raw):
    if not isinstance(raw,dict) or set(raw)!={f.name for f in fields(Action)}:
        raise ValueError('選択行動の形式が不正です')
    return Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']))


def restore_observation(raw):
    """Restore DTOs without accepting state/deck order/private zones."""
    keys={'players','current','turn','phase','winner','stadium','stadium_partner','visible_definitions','actions',
          'player','step','first','known_top','max_hp','retreat_cost','ability_enabled','damage_bonus','attached_energy',
          'supporter_used','search_selection','ability_source','protected_targets'}
    if not isinstance(raw,dict) or set(raw)!=keys:
        raise ValueError('本人許可観測の項目が一致しません')
    result=deepcopy(raw)
    actor=result['player']
    if type(actor) is not int or actor not in (0,1) or actor!=result['current'] or len(result['players'])!=2:
        raise ValueError('観測の手番が一致しません')
    if result['players'][1-actor]['hand'] is not None:
        raise ValueError('相手手札をCoachingへ渡せません')
    board_keys={'hand','hand_count','deck_count','prize_count','discard','lost','active','bench'}
    def pokemon(raw):
        return Pokemon(**{**raw,'stack':tuple(raw['stack']),'attached':tuple(raw['attached']),'conditions':tuple(raw['conditions'])}) if raw else None
    boards=[]
    for board in result['players']:
        if set(board)!=board_keys:
            raise ValueError('非公開領域を含む盤面は受け取れません')
        boards.append({**board,'hand':tuple(board['hand']) if board['hand'] is not None else None,
                       'discard':tuple(board['discard']),'lost':tuple(board['lost']),
                       'active':pokemon(board['active']),'bench':tuple(pokemon(p) for p in board['bench'])})
    def attack(raw):
        return Attack(**{**raw,'typed_cost':tuple(raw['typed_cost'])}) if raw else None
    definitions={key:Definition(**{**value,'alternate_predecessors':tuple(value['alternate_predecessors']),
                                  'attack':attack(value['attack']),'extra_attacks':tuple(attack(a) for a in value['extra_attacks'])})
                 for key,value in result['visible_definitions'].items()}
    result.update(players=tuple(boards),visible_definitions=definitions,actions=tuple(action_from(a) for a in result['actions']),
                  known_top=tuple(result['known_top']),search_selection=tuple(result['search_selection']),
                  protected_targets=tuple(tuple(pair) for pair in result['protected_targets']))
    if not result['actions'] or len(result['actions'])>MAX_CANDIDATES or any(a.actor!=actor for a in result['actions']):
        raise ValueError('記録時の合法候補が空、過大、または手番不一致です')
    return result


@lru_cache(maxsize=1)
def names():
    data=json.loads((DEFAULT_SCHEMAS.parent/'rules/official-card-metadata.json').read_text(encoding='utf-8'))
    return {f'official:{row["official_id"]}':row['name'] for row in data['cards']}


def action_text(action,observation):
    kind_names={'attack':'ワザ','attach':'エネルギー手貼り','evolve':'進化','rare_candy':'ふしぎなアメ',
                'bench':'ベンチに出す','end_turn':'番を終わる','retreat':'にげる','prize':'サイド選択',
                'setup_active':'最初のバトルポケモン','setup_done':'準備完了','promote':'バトル場へ出す',
                'ultra_ball':'ハイパーボール','ultra_search':'ポケモン検索','boss':'ボスの指令',
                'judge':'ジャッジマン','lillie':'リーリエの決心','cipher':'暗号マニアの解読',
                'cipher_search':'山札上に置くカード','golden_flame':'こんじきのほのお',
                'attach_tool':'ポケモンのどうぐ','gilly':'ギリー','gilly_search':'サポート/スタジアム検索',
                'switch':'ポケモンいれかえ','energy_switch':'エネルギーつけかえ','bomb':'カースドボム',
                'poffin':'なかよしポフィン','poffin_search':'ベンチに出すカード','bonus':'追加ドロー枚数'}
    def card_name(identifier):
        definition=observation['visible_definitions'].get(identifier)
        return names().get(definition.id,definition.id) if definition else '伏せた位置/公開対象'
    parts=[kind_names.get(action.kind,action.kind)]
    if action.kind in ('attack','copy_attack'):
        own=observation['players'][action.actor]
        source=observation.get('ability_source') if action.kind=='copy_attack' else (next((p for p in own['bench'] if action.payment and p.stack[0]==action.payment[0]),own['active']).stack[-1] if own['active'] else None)
        definition=observation['visible_definitions'].get(source)
        attacks=(definition.attack,)+definition.extra_attacks if definition else ()
        index=int(action.target or 0)
        if 0<=index<len(attacks) and attacks[index]:parts.append(attacks[index].name)
    if action.card:parts.append(card_name(action.card))
    if action.target and action.kind not in ('attack','copy_attack'):
        parts.append('位置 '+str(int(action.target)+1) if action.kind in ('prize','bomb_prize') and action.target.isdigit() else card_name(action.target) if action.target in observation['visible_definitions'] else '選択番号 '+action.target if action.target.isdigit() else '公開対象')
    if action.payment:parts.append(f'支払/選択 {len(action.payment)}件')
    return ' / '.join(parts)


def coach(observation,selected_action,deck_id,*,reference=CONDITIONAL_C):
    """Explain the existing priority scores. Never apply any candidate action."""
    if reference not in REFERENCES:
        raise ValueError('Coaching参照AIは既存A/Cだけです')
    snapshot=deepcopy(observation)
    obs=restore_observation(snapshot)
    selected=action_from(selected_action)
    if selected not in obs['actions']:
        raise ValueError('人間の選択が記録時の合法候補にありません')
    decision=choose_version(reference,obs,deck_id,'deck',0)
    actual=next((c for c in decision.candidates if c.action==selected),None)
    if actual is None or tuple(c.action for c in decision.candidates)!=obs['actions']:
        raise ValueError('参照AIの候補集合が記録時と一致しません')
    def describe(evaluation):
        return {'action':plain(evaluation.action),'text':action_text(evaluation.action,obs),'score':evaluation.score,
                'factors':[{'code':f.code,'name':(REASON_NAMES|NAMES).get(f.code,f.code),'value':f.value}
                           for f in evaluation.factors if f.value]}
    reference_choice=decision.selected
    ranked=sorted(enumerate(decision.candidates),key=lambda pair:(pair[1].action!=reference_choice.action,-pair[1].score,pair[0]))
    alternatives=[describe(c) for _,c in ranked if c.action!=selected][:3]
    ties=sum(c.score==reference_choice.score for c in decision.candidates)
    uncertainties=list(LIMITATIONS)
    if ties>1:uncertainties.append(f'参照手と同点の候補が{ties}件あります。同点順は最適性を示しません。')
    if len(obs['actions'])==1:uncertainties.append('合法候補は1件です。選択技能の優劣を比較できません。')
    if not actual.factors or all(f.code in ('base','mandatory','random') for f in actual.factors):
        uncertainties.append('この選択は基本優先度/必須選択が中心で、具体的な戦術理由は限定的です。')
    if reference_choice.score<max(c.score for c in decision.candidates):
        uncertainties.append('参照AIの固定安全処理が単純な点数順より優先されています。点差だけで優劣を断定できません。')
    return {'schema':SCHEMA,'source':'coaching-post-action','reference_ai':reference,'reference_seed':0,
            'actor':obs['player'],'step':obs['step'],'turn':obs['turn'],'phase':obs['phase'],
            'observation_hash':digest(snapshot),'selected':describe(actual),'reference':describe(reference_choice),
            'alternatives':alternatives,'candidate_count':len(decision.candidates),'reference_score_ties':ties,
            'score_gap':reference_choice.score-actual.score,
            'relation':'same_action' if selected==reference_choice.action else 'same_score' if actual.score==reference_choice.score else 'different_priority',
            'confidence':'uncalibrated','uncertainties':uncertainties,'action_applied':False,
            'interpretation':'既存AIによる評価上の要素。人間の意図・正解ラベル・勝率ではありません。'}


def report_text(report):
    def evaluation(title,item):
        lines=[f"{title}：{item['text']}（優先度 {item['score']}）"]
        lines.extend(f"  {f['name']} {f['value']:+d}" for f in item['factors'])
        if not item['factors']:lines.append('  個別の評価要素なし')
        return lines
    lines=[f"P{report['actor']+1} / Turn {report['turn']} / 判断前Step {report['step']}",
           f"参照AI {report['reference_ai']}（正式AIを変更しません）",report['interpretation'],'']
    lines+=evaluation('実際に選んだ手',report['selected'])+['']+evaluation('参照AIの選択',report['reference'])
    for index,item in enumerate(report['alternatives'],1):lines+=['']+evaluation(f'別の合法候補 {index}',item)
    lines+=['','不確実性・適用範囲']+['・'+text for text in report['uncertainties']]
    return '\n'.join(lines)

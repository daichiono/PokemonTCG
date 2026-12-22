"""Evidence-based candidate detection over retained replay decisions."""
from dataclasses import dataclass

from poketcgsim.agents.common_strategy import apparent_threat, attack_needed
from poketcgsim.agents.policy import Heuristic
from poketcgsim.agents.profiles import card_roles
from poketcgsim.agents.versions import observe_version


@dataclass(frozen=True)
class Problem:
    position: int
    turn: int
    actor: int
    category: str
    reason: str
    alternative: int | None


LABELS = {'win': '勝利機会', 'knockout': 'きぜつ機会', 'attack_delay': '攻撃開始・攻撃機会',
          'energy_delay': 'エネルギー準備', 'resource': 'リソース消費', 'evolution': '進化機会',
          'disruption': '妨害機会', 'followup': '後続育成', 'prize_trade': 'サイド交換',
          'collapse': '盤面崩壊', 'repetition': '反復行動', 'development_context': '展開状況（要確認）'}
LABELS.update(preparation_loss='行動後の攻撃準備（要確認）', deck_horizon='山札継続（要確認）')


def factors(candidate, *codes):
    return sum(f.value for f in candidate.factors if f.code in codes)


def remaining_prizes(state, owner):
    count = len(state.players[owner].prizes)
    return 6 if state.phase.startswith('setup') and not count else count


def inspect_decision(history, position):
    if not 0 < position < len(history.path):
        raise ValueError('AI判断ステップを選択してください')
    entry, before = history.path[position], history.path[position-1].state
    if entry.decision is None:
        raise ValueError('AI判断がありません')
    actor = entry.action.actor
    observation = observe_version(history.ai_version, before, actor, history.path[:position])
    evaluator = Heuristic(observation, history.decks[actor]['deck_id'], 'deck')
    plan = []
    for p in evaluator.field:
        definition = evaluator.definition(p.stack[-1])
        missing = attack_needed(evaluator, p)
        threat = apparent_threat(evaluator, p) if evaluator.enemy else None
        suggestion = ('入れ替え・進化による保護を検討' if p == evaluator.active and threat is not None and threat >= evaluator.remaining_hp(p)
                      else '目標ワザ候補を確認' if missing == 0 else '必要エネルギーを準備' if missing != 99 else '役割・後続を確認')
        plan.append({'printing': definition.id, 'slot': 'active' if p == evaluator.active else 'bench',
                     'hp': evaluator.remaining_hp(p), 'needed_energy': missing if missing != 99 else None,
                     'estimated_threat': threat, 'suggestion': suggestion})
    return {'observation': observation, 'decision': entry.decision, 'plan': plan, 'actor': actor,
            'position': position, 'turn': before.turn, 'phase': before.phase}


def detect_problems(history):
    """Mark opportunities/risk hypotheses; defeat alone is never a finding."""
    results = []
    recent = {}
    attacked = set()
    path = history.path
    for position, entry in enumerate(path[1:], 1):
        if not entry.decision:
            continue
        before = path[position-1].state
        selected = entry.decision.selected
        kind = entry.action.kind
        actor = entry.action.actor
        candidates = [(i, c) for i, c in enumerate(entry.decision.candidates) if i != entry.decision.selected_index]

        def best(predicate):
            return max(((i, c) for i, c in candidates if predicate(c)), key=lambda pair: pair[1].score, default=None)

        def mark(category, reason, alternative=None):
            results.append(Problem(position, before.turn, actor, category, reason, alternative[0] if alternative else None))

        if (history.ai_version or '').startswith('s11h-'):
            if factors(selected, 'route_preservation') <= -70:
                alternative = best(lambda c: factors(c, 'route_preservation') > factors(selected, 'route_preservation'))
                mark('preparation_loss', '行動後の主力準備を失う可能性。保護・交代目的と比較する仮説。', alternative)
            if factors(selected, 'deck_horizon') < 0:
                alternative = best(lambda c: factors(c, 'deck_horizon') == 0)
                mark('deck_horizon', '残り山札を使い切る候補。必要札の取得と次のドローを比較する仮説。', alternative)

        win = best(lambda c: factors(c, 'win') > 0 or factors(c, 'knockout') >= 500)
        if win and factors(selected, 'win') <= 0 and factors(selected, 'knockout') < 500:
            mark('win', '勝利条件の加点を含む別の合法手。確定勝利かは比較で確認。', win)
        ko = best(lambda c: c.action.kind in ('attack', 'copy_attack', 'bomb', 'boss', 'prime') and factors(c, 'knockout') >= 35)
        if ko and factors(selected, 'knockout', 'win') <= 0 and (kind == 'end_turn' or ko[1].score >= selected.score-35):
            mark('knockout', 'きぜつ評価のある候補が存在。準備行動との交換価値を確認。', ko)
        if kind in ('attack', 'end_turn'):
            attack = best(lambda c: c.action.kind == 'attack')
            attach = best(lambda c: c.action.kind == 'attach' and factors(c, 'energy', 'readiness') >= 100)
            evolve = best(lambda c: c.action.kind in ('evolve', 'rare_candy'))
            if kind == 'end_turn' and attack:
                mark('attack_delay', '攻撃可能な状態で番を終了。攻撃制限や副作用を確認。', attack)
            elif kind == 'end_turn' and actor not in attacked and before.turn >= 5 and not attack:
                preparation = best(lambda c: c.action.kind in ('attach', 'evolve', 'rare_candy', 'switch', 'retreat') and factors(c, 'readiness', 'energy', 'switch') > 75)
                mark('attack_delay', '初回攻撃がまだ実行できていない状況。手札事故や必要な育成時間も考慮する。', preparation)
            if attach:
                mark('energy_delay', '有用な手貼り候補が残る状態で攻撃または番終了。', attach)
            if evolve:
                mark('evolution', '進化可能な状態で攻撃または番終了。特性維持の価値も確認。', evolve)
            if kind == 'end_turn' and not (attack or attach or evolve) and before.turn <= 6 and not before.players[actor].attached_energy:
                mark('development_context', '序盤の手貼りなし。手札事故・色不足・合理的温存を含む状況。')
        if kind == 'attack':
            attacked.add(actor)
        if kind in ('ultra_ball', 'retreat', 'energy_switch'):
            cheaper = best(lambda c: c.action.kind == kind and c.action.target == entry.action.target and
                           factors(c, 'cost', 'resource') >= factors(selected, 'cost', 'resource')+30)
            if cheaper:
                mark('resource', '同種の合法手に消費評価の軽い候補がある。', cheaper)
        disruption = best(lambda c: factors(c, 'disruption') >= max(40, factors(selected, 'disruption')+45))
        if disruption and kind in ('end_turn', 'attack', 'copy_attack'):
            mark('disruption', '妨害評価の高い候補を残して番の終了に進んだ。', disruption)
        if kind in ('setup_active', 'poffin_search', 'bench') and entry.action.card and before.turn <= 4:
            role = card_roles(before.definition(entry.action.card))
            alternate_role = best(lambda c: c.action.kind == kind and c.action.card and 'disruption' in card_roles(before.definition(c.action.card)))
            if alternate_role and 'disruption' not in role:
                mark('disruption', '序盤に妨害役を展開する別候補が存在。先後・移動手段・主力育成との比較が必要。', alternate_role)
        follow = best(lambda c: factors(c, 'followup') >= 25 and c.action.kind in ('attach', 'bench', 'evolve'))
        if follow and kind in ('end_turn', 'attack'):
            mark('followup', '後続準備候補を残して攻撃・番終了。', follow)
        if kind in ('bomb', 'attack', 'copy_attack') and factors(selected, 'risk') < -100:
            alternative = best(lambda c: c.action.kind != 'bomb')
            mark('prize_trade', '自己きぜつによるサイド損失が大きく評価された。', alternative)
        if kind in ('academy', 'retreat', 'switch', 'end_turn'):
            # Compare actions only across consecutive own main turns, and flag
            # repetition as context rather than inferring a strategic mistake.
            key = (actor, kind, entry.action.card, entry.action.target)
            last = recent.get(key)
            if last is not None and ((before.turn-last == 2 and kind == 'academy') or (before.turn == last and kind in ('switch', 'retreat'))):
                mark('repetition', '同一の対象への行動が反復された。状況変化と使用目的を確認。')
            recent[key] = before.turn
        knocked = [e for e in entry.events if e.kind == 'knockout' and e.actor != actor]
        if knocked:
            victim = 1-actor
            previous = next((i for i in range(position-1, 0, -1) if path[i].decision and path[i].action.actor == victim and path[i-1].state.phase == 'main'), None)
            if previous is not None and before.turn-path[previous-1].state.turn <= 2:
                earlier = path[previous].decision
                alt = next((i for i, c in enumerate(earlier.candidates) if i != earlier.selected_index and c.action.kind in ('switch', 'retreat', 'evolve', 'rare_candy') and factors(c, 'threat') > 0), None)
                results.append(Problem(previous, path[previous-1].state.turn, victim, 'collapse',
                                       '次の相手番にきぜつが発生。公開盤面で防御候補を確認。', alt))
    return tuple(sorted(results, key=lambda problem: (problem.position, problem.category)))


def compare_branches(history, left_id, right_id):
    """Compare recorded public outcomes from the last shared decision boundary."""
    if left_id == right_id:
        raise ValueError('異なる分岐を選択してください')
    left, right = history.branches[left_id], history.branches[right_id]
    shared = next((i-1 for i, (a, b) in enumerate(zip(left.snapshots, right.snapshots)) if a != b), min(len(left.snapshots), len(right.snapshots))-1)
    initial = history.nodes[left.snapshots[shared]].state
    result = {'shared_step': initial.step, 'branches': []}
    for branch in (left, right):
        nodes = [history.nodes[key] for key in branch.snapshots[shared+1:]]
        end = history.nodes[branch.snapshots[-1]].state
        first_attack = [next((history.nodes[branch.snapshots[shared+i]].state.turn
                              for i, entry in enumerate(nodes) if entry.action.kind == 'attack' and entry.action.actor == actor), None)
                        for actor in (0, 1)]
        result['branches'].append({'label': branch.label, 'steps': len(nodes), 'finished': end.phase == 'finished', 'winner': end.winner,
                                   'reason': end.reason, 'prizes_taken': [remaining_prizes(initial, i)-remaining_prizes(end, i) for i in (0, 1)],
                                   'first_attack_turn': first_attack, 'intervention_actions': sum(entry.intervention for entry in nodes)})
    return result

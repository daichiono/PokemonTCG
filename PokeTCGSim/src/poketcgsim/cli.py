"""Command line entry point for Phase S1 and S2."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

from poketcgsim import __version__
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
from poketcgsim.simulation.probability import Model, compare, simulate

DEFAULT_SNAPSHOT = DEFAULT_SCHEMAS.parent / "seed" / "dashboard.json"
CATEGORIES = ("pokemon", "goods", "supporter", "stadium", "energy")


def analyze(snapshot, deck, selected, basic_ids, trials, seed):
    deck.require_confirmed_sixty()
    copies = deck.count(selected)
    basics = None
    overlap = 0
    if basic_ids is not None:
        basics = deck.count(basic_ids)
        if any(item.card.category != "pokemon" for item in deck.items
               if item.card.id in basic_ids):
            raise ValueError("たねポケモン指定にはポケモンのIDを使ってください")
        overlap = deck.count(selected & basic_ids)
    model = Model(copies, basics, overlap)
    return {
        "deck_id": deck.deck_id, "deck_name": deck.name, "version_id": deck.version_id,
        "version": deck.version, "ruleset_id": deck.ruleset_id, "recipe_hash": deck.recipe_hash,
        "snapshot_hash": snapshot.content_hash,
        "selected_cards": [{"id": item.card.id, "name": item.card.name,
                            "quantity": item.quantity, "verification": item.card.verification}
                           for item in deck.items if item.card.id in selected],
        "copies": copies, "basic_ids": sorted(basic_ids) if basic_ids is not None else None,
        "basic_count": basics, "basic_target_overlap": overlap,
        "model": "uniform" if basics is None else "conditioned-on-declared-basic",
        "trials": trials, "seed": seed,
        "metrics": compare(model, simulate(model, trials, seed)),
    }


def print_result(result):
    print(f"{result['deck_name']} Ver.{result['version']} / 対象 {result['copies']} 枚")
    for key, label in (("opening_at_least_one", "初手に1枚以上"),
                       ("prize_at_least_one", "サイドに1枚以上"),
                       ("all_copies_prized", "全対象がサイド落ち"),
                       ("mulligan_first_hand", "初回マリガン")):
        metric = result["metrics"][key]
        if metric is not None:
            print(f"  {label}: 解析 {metric['exact']:.4%} / MC {metric['monte_carlo']:.4%}"
                  f" / 差 {metric['absolute_difference']*100:.3f} pt")
    if result["basic_ids"] is None:
        print("  たね指定なし（マリガン条件なし）")


def parser():
    result = argparse.ArgumentParser(description="Pokémon TCG Lab 確率分析・対戦シミュレーター")
    result.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    result.add_argument("--schemas", type=Path, default=DEFAULT_SCHEMAS)
    commands = result.add_subparsers(dest="command", required=True)
    for name in ('imitation-inventory','imitation-audit','imitation-plan'):
        imitation=commands.add_parser(name,help='S14-C 教師データ監査・未学習独立候補の基盤（学習しない）')
        imitation.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[3])
        if name!='imitation-inventory':
            imitation.add_argument('paths',type=Path,nargs='*')
            imitation.add_argument('--permit-private',action='store_true')
            imitation.add_argument('--consent-manifest',type=Path)
            imitation.add_argument('--output',type=Path)
    coaching=commands.add_parser('coaching-review',help='S14-B 同意済み教師記録の本人の選択を読取で振り返る')
    coaching.add_argument('path',type=Path);coaching.add_argument('decision_id')
    coaching.add_argument('--actor',type=int,choices=(0,1),required=True)
    coaching.add_argument('--permit-private',action='store_true')
    coaching.add_argument('--reference',choices=('s11i-2a1e18957f71dfaf','s6-heuristic-2'),default='s11i-2a1e18957f71dfaf')
    coaching.add_argument('--output',type=Path)
    for name in ('teaching-status', 'teaching-verify', 'teaching-revoke', 'teaching-delete'):
        teacher = commands.add_parser(name, help='S14-A ローカル教師記録の確認・管理')
        teacher.add_argument('path', type=Path)
        if name == 'teaching-delete':teacher.add_argument('--confirm-delete', action='store_true')
    teacher = commands.add_parser('teaching-export', help='S14-A 公開要約または明示許可観測の出力')
    teacher.add_argument('path', type=Path);teacher.add_argument('output', type=Path)
    teacher.add_argument('--teacher', action='store_true');teacher.add_argument('--permit-private', action='store_true')
    teacher = commands.add_parser('teaching-review', help='S14-A 元選択を保持してレビューを追記')
    teacher.add_argument('path', type=Path);teacher.add_argument('decision_id')
    teacher.add_argument('--label', required=True, choices=('observed_human_choice','self_review','third_party_review','corrected','exclude'))
    teacher.add_argument('--reason', required=True, choices=('unreviewed','uncertain','misclick','alternative_preferred','confirmed_choice','missing_context'))
    teacher.add_argument('--confidence', choices=('low','medium','high'));teacher.add_argument('--alternative', type=int)
    teacher = commands.add_parser('teaching-physical-missing', help='S14-A 復元不能な実カード判断を欠測として隔離記録')
    teacher.add_argument('path', type=Path);teacher.add_argument('--consent', action='store_true')
    teacher.add_argument('--actor', type=int, choices=(0,1), default=0);teacher.add_argument('--turn', type=int)
    teacher.add_argument('--first', type=int, choices=(0,1))
    teacher.add_argument('--action-kind', choices=('attack','attach','evolve','rare_candy','retreat','bench','end_turn','other'))
    catalog = commands.add_parser('comparison-list', help='S13-A 保存レシピ版と実行可否')
    catalog.add_argument('--catalog', type=Path)
    create = commands.add_parser('comparison-create', help='S13-A 2版比較の条件を凍結（対戦は開始しない）')
    create.add_argument('path', type=Path)
    create.add_argument('--catalog', type=Path)
    create.add_argument('--before', required=True)
    create.add_argument('--after', required=True)
    create.add_argument('--ai', action='append', help='比較AI（複数指定可）')
    create.add_argument('--opponent', action='append', required=True, help='相手レシピ版@相手AI（複数指定可）')
    create.add_argument('--seed', type=int, default=42)
    create.add_argument('--seeds', type=int, default=2)
    create.add_argument('--workers', type=int, default=2)
    create.add_argument('--first', choices=('both','first','second'), default='both')
    create.add_argument('--placements', choices=('both','p1','p2'), default='both')
    create.add_argument('--step-limit', type=int, default=1000)
    create.add_argument('--timeout', type=float, default=90.)
    create.add_argument('--budget-seconds', type=float, default=600.)
    create.add_argument('--memory-mib', type=int, default=4096)
    run = commands.add_parser('comparison-run', help='S13-A 凍結済み比較の未処理IDを実行・再開')
    run.add_argument('path', type=Path)
    run.add_argument('--run-limit', type=int)
    status = commands.add_parser('comparison-status', help='S13-A 保存結果を読取（追加対戦なし）')
    status.add_argument('path', type=Path)
    export = commands.add_parser('comparison-export', help='S13-A Simulation結果を専用JSONへ出力')
    export.add_argument('path', type=Path)
    export.add_argument('output', type=Path)
    analysis = commands.add_parser('comparison-analyze', help='S13-B 保存結果の対応差・95%区間・戦術指標（追加対戦なし）')
    analysis.add_argument('path', type=Path)
    analysis.add_argument('--output', type=Path)
    handoff = commands.add_parser('comparison-dashboard-export', help='S13-C Dashboard専用JSON（明示出力のみ）')
    handoff.add_argument('path', type=Path)
    handoff.add_argument('output', type=Path)
    listing = commands.add_parser("list", help="デッキとカードIDを表示")
    commands.add_parser("coverage", help="S3のカード効果対応状況をJSONで表示")
    commands.add_parser("matchup-readiness", help="公式参照済み5デッキ10対面の開始条件を検証")
    commands.add_parser("matchup-smoke", help="開始できる対面を先攻後攻各1回検証")
    replay = commands.add_parser("replay-check", help="S5 保存リプレイの全分岐を決定論的に再検証")
    replay.add_argument("path", type=Path)
    analysis = commands.add_parser('ai-analyze', help='S7 リプレイ問題候補検出・代替行動比較')
    analysis.add_argument('path', type=Path)
    analysis.add_argument('--position', type=int)
    analysis.add_argument('--alternative', type=int)
    analysis.add_argument('--samples', type=int, default=8)
    analysis.add_argument('--seed', type=int, default=7001)
    analysis.add_argument('--step-limit', type=int, default=400)
    analysis.add_argument('--scenario', type=Path)
    problem = commands.add_parser('scenario-check', help='S7 問題局面を再現・検証')
    problem.add_argument('path', type=Path)
    problem.add_argument('--recompare', action='store_true', help='保存された比較条件で仮想対戦を再実行')
    ai_match = commands.add_parser('ai-match', help='S6 AI対AIの1戦を実行')
    from poketcgsim.storage.official_decks import ROSTER
    from poketcgsim.agents.policy import POLICIES, AI_STEP_LIMIT
    from poketcgsim.agents.versions import VERSIONS, available_versions
    available = available_versions()
    search = commands.add_parser('ai-search-config', help='S10 探索予算を保存してAI版を発行')
    search.add_argument('--mode', choices=('beam', 'ismcts', 'hybrid'), default='beam')
    from poketcgsim.agents.search.config import SearchConfig
    from dataclasses import asdict
    for key, value in asdict(SearchConfig()).items():
        if key != 'mode':
            search.add_argument('--'+key, type=type(value), default=value)
    from poketcgsim.simulation.batch import DEFAULT_WORKERS
    ai_match.add_argument('--deck-a', choices=ROSTER, required=True)
    ai_match.add_argument('--deck-b', choices=ROSTER, required=True)
    ai_match.add_argument('--first', choices=(0, 1), type=int, default=0)
    ai_match.add_argument('--policy', choices=POLICIES+tuple(v for v in available if v not in VERSIONS), default='deck')
    ai_match.add_argument('--step-limit', type=int, default=AI_STEP_LIMIT)
    ai_match.add_argument('--replay', type=Path)
    ai_validation = commands.add_parser('ai-validation', help='S6 全10対面を先後各1戦検証')
    for command in (ai_match, ai_validation):
        command.add_argument('--seed', type=int, default=42)
        command.add_argument('--ai-seed', type=int)
    headless = commands.add_parser('headless-match', help='S8 GUIなしの1戦（AI版別・同型可）')
    headless.add_argument('--deck-a', choices=ROSTER, required=True)
    headless.add_argument('--deck-b', choices=ROSTER, required=True)
    headless.add_argument('--first', type=int, choices=(0, 1), default=0)
    headless.add_argument('--seed', type=int, default=42)
    headless.add_argument('--ai-seed', type=int)
    for key in ('a', 'b'):
        headless.add_argument(f'--version-{key}', choices=available, default=VERSIONS[0])
    headless.add_argument('--strategy', choices=('deck', 'common', 'random'), default='deck')
    headless.add_argument('--step-limit', type=int, default=AI_STEP_LIMIT)
    headless.add_argument('--timeout', type=float)
    headless.add_argument('--log-actions', action='store_true')
    batch_run = commands.add_parser('batch-run', help='S8 高速自動対戦・SQLiteチェックポイント')
    batch_run.add_argument('path', type=Path)
    batch_run.add_argument('--resume', action='store_true')
    batch_run.add_argument('--count', type=int)
    batch_run.add_argument('--deck-a', choices=ROSTER)
    batch_run.add_argument('--deck-b', choices=ROSTER)
    batch_run.add_argument('--all-matchups', action='store_true')
    batch_run.add_argument('--workers', type=int, default=DEFAULT_WORKERS)
    batch_run.add_argument('--seed', type=int)
    batch_run.add_argument('--version-a', choices=available)
    batch_run.add_argument('--version-b', choices=available)
    batch_run.add_argument('--strategy', choices=('deck', 'common', 'random'))
    batch_run.add_argument('--step-limit', type=int)
    batch_run.add_argument('--timeout', type=float)
    batch_run.add_argument('--log-actions', action='store_true')
    batch_run.add_argument('--run-limit', type=int, help='今回の実行分上限（残りは再開可能）')
    batch_export = commands.add_parser('batch-export', help='S8 保存結果をJSON出力')
    batch_export.add_argument('path', type=Path)
    batch_export.add_argument('output', type=Path)
    batch_status = commands.add_parser('batch-status', help='S8 チェックポイントの進捗確認')
    batch_status.add_argument('path', type=Path)
    optimize = commands.add_parser('ai-optimize', help='S9 評価パラメータ自動探索・独立比較')
    optimize.add_argument('directory', type=Path)
    optimize.add_argument('--resume', action='store_true')
    optimize.add_argument('--workers', type=int, default=8)
    optimize.add_argument('--trials', type=int)
    optimize.add_argument('--generation-size', type=int)
    optimize.add_argument('--optimizer-seed', type=int)
    for split in ('train', 'validation', 'final'):
        optimize.add_argument(f'--{split}-start', type=int)
        optimize.add_argument(f'--{split}-count', type=int)
    optimize.add_argument('--trial-limit', type=int)
    training = commands.add_parser('self-play', help='S11 世代学習・League・資源制限・停止再開')
    training.add_argument('directory', type=Path)
    training.add_argument('--resume', action='store_true')
    training.add_argument('--config', type=Path, help='TrainingConfigのJSON（省略時は既定条件）')
    training.add_argument('--generation-limit', type=int, help='今回の世代数（保存して一時停止）')
    status = commands.add_parser('self-play-status', help='S11 保存済み学習・League・採否の確認')
    status.add_argument('directory', type=Path)
    evolution = commands.add_parser('evolve', help='S11-E A/B/Cの集団進化・交叉')
    evolution.add_argument('directory', type=Path)
    evolution.add_argument('--config', type=Path)
    evolution.add_argument('--resume', action='store_true')
    evolution.add_argument('--generation-limit', type=int)
    evolution_status = commands.add_parser('evolve-status', help='S11-E 集団・親子関係・多様性・採否')
    evolution_status.add_argument('directory', type=Path)
    compose = commands.add_parser('ai-compose', help='S9 学習結果からデッキ別設定を組み合わせ独立検証')
    compose.add_argument('source_directory', type=Path)
    compose.add_argument('directory', type=Path)
    compose.add_argument('--workers', type=int, default=8)
    compose.add_argument('--validation-start', type=int, default=25000)
    compose.add_argument('--validation-count', type=int, default=5)
    compose.add_argument('--final-start', type=int, default=35000)
    compose.add_argument('--final-count', type=int, default=8)
    gui = commands.add_parser("play", help="S6 手動・AI対戦・観戦・リプレイ画面")
    gui.add_argument("--image-dir", type=Path, help="利用可能なローカルカード画像のフォルダ")
    listing.add_argument("--deck")
    single = commands.add_parser("analyze", help="指定デッキのカード群を分析")
    single.add_argument("--deck", required=True)
    selection = single.add_mutually_exclusive_group(required=True)
    selection.add_argument("--card-id", action="append")
    selection.add_argument("--card-name", action="append")
    selection.add_argument("--category", choices=CATEGORIES)
    single.add_argument("--basic-id", action="append", help="確認済みの全たねポケモンIDを反復指定")
    batch = commands.add_parser("report", help="確定済み全デッキのカテゴリ分析")
    batch.add_argument("--category", choices=CATEGORIES, default="energy")
    scenario = commands.add_parser("demo", help="S2 テストカードの決定論的ルール検証")
    scenario.add_argument("--seed", type=int, default=42)
    scenario.add_argument("--steps", type=int, default=100)
    for command in (single, batch):
        command.add_argument("--trials", type=int, default=10000)
        command.add_argument("--seed", type=int, default=42)
        command.add_argument("--json", action="store_true", help="機械可読JSONを標準出力")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command.startswith('imitation-'):
            from poketcgsim.imitation.data import inventory,audit
            if args.command=='imitation-inventory':
                value={'source':'local-teaching-inventory','files_found':len(inventory(args.root)),
                       'private_records_read':False,'learning_executed':False}
            else:
                result=audit(args.paths or inventory(args.root),permitted=args.permit_private,consent_manifest=args.consent_manifest)
                value=result.summary
                if args.command=='imitation-plan':
                    from poketcgsim.imitation.candidate import candidate_plan
                    value=candidate_plan(result)
                if args.output:
                    from poketcgsim.imitation.artifacts import export
                    export(args.output,value)
            print(json.dumps(value,ensure_ascii=False,indent=2));return 0
        if args.command=='coaching-review':
            from poketcgsim.coaching.service import prepare_teacher,evaluate_context,export_report
            from poketcgsim.coaching.core import report_text
            context=prepare_teacher(args.path,args.decision_id,args.actor,permitted=args.permit_private)
            report=evaluate_context(context,reference=args.reference)
            if args.output:
                export_report(args.output,report)
                print(json.dumps({'saved':str(args.output),'source':'coaching-post-action'},ensure_ascii=False))
            else:print(report_text(report))
            return 0
        if args.command.startswith('teaching-'):
            from poketcgsim.teaching.records import TeachingStore, create_physical_missing
            if args.command == 'teaching-physical-missing':
                store = create_physical_missing(args.path, consent=args.consent, actor=args.actor, turn=args.turn, first=args.first, action_kind=args.action_kind)
                value = store.verify()
            else:
                store = TeachingStore(args.path)
                if args.command == 'teaching-export':value = store.export(args.output, teacher=args.teacher, permitted=args.permit_private)
                elif args.command == 'teaching-review':
                    store.review(args.decision_id,args.label,args.reason,args.confidence,args.alternative);value={'review_appended':True}
                elif args.command == 'teaching-revoke':store.revoke();value={'consent':False}
                elif args.command == 'teaching-delete':
                    if not args.confirm_delete:raise ValueError('--confirm-delete が必要です。別途出力したファイルは削除しません')
                    store.delete();value={'deleted':True}
                elif args.command == 'teaching-verify':value=store.verify()
                else:
                    metadata, consent=store.metadata()
                    value={'session_id':metadata['session_id'],'source':metadata['source'],'consent':consent,
                           'split_group':metadata['split_group'],'decisions':[{'id':r['decision_id'],'status':r['status'],'actor':r['actor'],'step':r['step']} for r in store.rows()]}
            print(json.dumps(value,ensure_ascii=False,indent=2));return 0
        if args.command.startswith('comparison-'):
            from poketcgsim.storage.recipe_catalog import load_catalog, DEFAULT_CATALOG
            from poketcgsim.simulation.version_compare import ComparisonConfig, create_comparison, run_comparison, comparison_status, export_comparison
            if args.command in ('comparison-list','comparison-create'):
                library=load_catalog(args.catalog or (args.snapshot if args.snapshot!=DEFAULT_SNAPSHOT else DEFAULT_CATALOG))
            if args.command=='comparison-list':
                value=[{'id':v.version_id,'deck_id':v.deck_id,'name':v.name,'version':v.version,'parent_version_id':next(r['parent_version_id'] for r in library.payload['versions'] if r['id']==v.version_id),'recipe_hash':v.recipe_hash,**library.support(v.version_id)} for v in library.versions.values()]
            elif args.command=='comparison-create':
                from poketcgsim.agents.versions import CURRENT
                opponents=[]
                for item in args.opponent:
                    if '@' not in item:raise ValueError('--opponent は相手レシピ版@相手AIで指定してください')
                    opponents.append(tuple(item.rsplit('@',1)))
                cfg=ComparisonConfig(args.before,args.after,tuple(args.ai or [CURRENT]),tuple(opponents),args.seed,args.seeds,args.workers,args.first,args.placements,args.step_limit,args.timeout,args.budget_seconds,args.memory_mib)
                value=create_comparison(args.path,library,cfg)
            elif args.command=='comparison-run':value=run_comparison(args.path,invocation_limit=args.run_limit)
            elif args.command=='comparison-status':value=comparison_status(args.path)
            elif args.command=='comparison-analyze':
                from poketcgsim.simulation.comparison_analysis import analyze as analyze_comparison, export_analysis
                value=export_analysis(args.path,args.output) if args.output else analyze_comparison(args.path)
            elif args.command=='comparison-dashboard-export':
                from poketcgsim.simulation.dashboard_export import export_dashboard
                doc=export_dashboard(args.path,args.output);value={'exported':str(args.output),'content_hash':doc['content_hash']}
            else:
                export_comparison(args.path,args.output);value={'exported':str(args.output),'source':'simulation-version-comparison'}
            if isinstance(value,dict) and 'manifest' in value:
                value={**value,'manifest':{'content_hash':value['manifest']['content_hash'],'config':value['manifest']['frozen']['config']}}
            print(json.dumps(value,ensure_ascii=False,indent=2))
            return 0
        if args.command == 'ai-search-config':
            from dataclasses import asdict
            from poketcgsim.agents.search.config import SearchConfig, register
            config = SearchConfig(**{key: getattr(args, key) for key in asdict(SearchConfig())})
            print(json.dumps({'version': register(config), 'config': asdict(config)}, ensure_ascii=False, indent=2))
            return 0
        if args.command == "demo":
            from poketcgsim.rules.demo import demo
            print(json.dumps(demo(args.seed, args.steps), ensure_ascii=False, indent=2))
            return 0
        if args.command == 'replay-check':
            from poketcgsim.replay.history import ReplayHistory
            history = ReplayHistory.load(args.path)
            branches = []
            for branch in history.branches.values():
                entry = history.nodes[branch.snapshots[-1]]
                branches.append({'branch_id': branch.branch_id, 'parent_branch_id': branch.parent_branch_id,
                                 'fork_step': branch.fork_step, 'steps': len(branch.snapshots)-1,
                                 'state_hash': entry.hash, 'winner': entry.state.winner, 'reason': entry.state.reason})
            print(json.dumps({'verified': True, 'snapshots': len(history.nodes), 'branches': branches}, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'ai-analyze':
            from dataclasses import asdict
            from poketcgsim.replay.history import ReplayHistory
            from poketcgsim.agents.analysis import detect_problems
            from poketcgsim.agents.counterfactual import compare_decision
            from poketcgsim.storage.problem_scenarios import save_problem
            history = ReplayHistory.load(args.path)
            problems = detect_problems(history)
            report = {'ai_version': history.ai_version, 'problems': [asdict(p) for p in problems]}
            if args.position is not None:
                if args.alternative is None:
                    raise ValueError('--position と --alternative を一緒に指定してください')
                report['comparison'] = compare_decision(history, args.position, args.alternative, samples=args.samples, seed=args.seed, step_limit=args.step_limit)
                if args.scenario:
                    finding = next((p for p in problems if p.position == args.position and p.alternative == args.alternative), None)
                    save_problem(args.scenario, history, args.position, finding.category if finding else 'manual', finding.reason if finding else '手動比較', report['comparison'])
            elif args.scenario or args.alternative is not None:
                raise ValueError('比較ステップを指定してください')
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'scenario-check':
            from poketcgsim.storage.problem_scenarios import load_problem
            document, history = load_problem(args.path)
            report = {'verified': True, 'position': history.position, 'category': document['category'], 'state_hash': document['state_hash']}
            if args.recompare:
                from poketcgsim.agents.counterfactual import compare_decision
                saved = document.get('comparison')
                if not saved:
                    raise ValueError('保存された比較結果がありません')
                result = compare_decision(history, document['position'], saved['alternative_index'], samples=saved['requested_samples'],
                                          seed=saved['sample_seed'], step_limit=saved['step_limit'])
                if result['pairs'] != saved['pairs'] or result['summary'] != saved['summary']:
                    raise ValueError('仮想対戦の再実行結果が保存結果と一致しません')
                report['comparison_reproduced'] = True
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'batch-export':
            from poketcgsim.simulation.batch import export_batch
            export_batch(args.path, args.output)
            print(json.dumps({'exported': str(args.output)}, ensure_ascii=False))
            return 0
        if args.command == 'batch-status':
            from poketcgsim.simulation.batch import read_batch_summary
            print(json.dumps(read_batch_summary(args.path), ensure_ascii=False, indent=2))
            return 0
        snapshot = load_snapshot(args.snapshot, args.schemas)
        if args.command in ('evolve', 'evolve-status'):
            from poketcgsim.agents.evolution.config import EvolutionConfig, from_dict
            from poketcgsim.agents.evolution.pipeline import STATE as EVO_STATE, read_state as evo_state, read_config as evo_config
            from poketcgsim.agents.evolution.resources import run_training as evolve
            if args.command == 'evolve-status':
                from poketcgsim.agents.training.pipeline import report
                print(json.dumps(report(evo_state(args.directory)), ensure_ascii=False, indent=2))
                return 0
            if (args.directory/'self-play-state.json').exists():
                raise ValueError('既存方式の保存フォルダには書き込めません。S11-E用の別フォルダを指定してください')
            if args.resume:
                if args.config:
                    raise ValueError('再開には保存条件を使用します')
                config = evo_config(args.directory)
            else:
                if (args.directory/EVO_STATE).exists():
                    raise ValueError('保存済み進化学習には --resume を指定してください')
                config = from_dict(json.loads(args.config.read_text(encoding='utf-8'))) if args.config else EvolutionConfig()
            value = evolve(snapshot, args.directory, config, generation_limit=args.generation_limit,
                progress=lambda v: print(v.get('stage', v.get('status', '')), file=sys.stderr, flush=True))
            print(json.dumps(value, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'self-play-status':
            from poketcgsim.agents.training.pipeline import read_state, report
            print(json.dumps(report(read_state(args.directory)), ensure_ascii=False, indent=2))
            return 0
        if args.command == 'self-play':
            from poketcgsim.agents.training.pipeline import TrainingConfig, read_config, STATE
            from poketcgsim.agents.training.resources import run_training
            if (args.directory/'evolution-state.json').exists():
                raise ValueError('S11-Eの保存フォルダです。evolve --resume を使用してください')
            if args.resume:
                if args.config:
                    raise ValueError('再開には保存済み設定を使用します')
                config = read_config(args.directory)
            else:
                if (args.directory/STATE).exists():
                    raise ValueError('保存済み学習には --resume を指定してください')
                if args.config:
                    from poketcgsim.agents.training.pipeline import config_from_dict
                    config = config_from_dict(json.loads(args.config.read_text(encoding='utf-8')))
                else:
                    config = TrainingConfig()
            result = run_training(snapshot, args.directory, config, generation_limit=args.generation_limit,
                progress=lambda value: print(value.get('stage', value.get('status', '')), file=sys.stderr, flush=True))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'ai-compose':
            from poketcgsim.agents.optimize import SeedRange, run_composition
            report = run_composition(snapshot, args.source_directory, args.directory,
                                     SeedRange(args.validation_start, args.validation_count), SeedRange(args.final_start, args.final_count),
                                     workers=args.workers, progress=lambda message: print(message, file=sys.stderr, flush=True))
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'ai-optimize':
            from dataclasses import replace
            from poketcgsim.agents.optimize import OptimizationConfig, SeedRange, read_config, run_optimization
            if args.resume:
                if any(getattr(args, key) is not None for key in ('trials', 'generation_size', 'optimizer_seed', 'train_start', 'train_count', 'validation_start', 'validation_count', 'final_start', 'final_count')):
                    raise ValueError('再開時は保存済み探索条件を使用します')
                config = read_config(args.directory)
            else:
                default = OptimizationConfig()
                def split(name):
                    prior = getattr(default, name)
                    start, count = getattr(args, name+'_start'), getattr(args, name+'_count')
                    return SeedRange(prior.start if start is None else start, prior.count if count is None else count)
                trials = default.trials if args.trials is None else args.trials
                config = replace(default, train=split('train'), validation=split('validation'), final=split('final'), trials=trials,
                                 generation_size=min(default.generation_size, trials) if args.generation_size is None else args.generation_size,
                                 optimizer_seed=default.optimizer_seed if args.optimizer_seed is None else args.optimizer_seed)
            report = run_optimization(snapshot, args.directory, config, workers=args.workers, trial_limit=args.trial_limit,
                                      progress=lambda message: print(message, file=sys.stderr, flush=True))
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'headless-match':
            from poketcgsim.simulation.headless import PreparedDecks, run_headless
            decks = (args.deck_a, args.deck_b)
            result = run_headless(PreparedDecks(snapshot, decks), decks, (args.version_a, args.version_b), args.seed, args.first,
                                  strategy=args.strategy, ai_seed=args.ai_seed, step_limit=args.step_limit,
                                  timeout_seconds=args.timeout, log_actions=args.log_actions)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result['completed'] else 2
        if args.command == 'batch-run':
            from itertools import combinations
            from poketcgsim.agents.versions import CURRENT
            from poketcgsim.storage.official_decks import ROSTER
            from poketcgsim.agents.policy import AI_STEP_LIMIT
            from poketcgsim.simulation.batch import BatchConfig, read_batch_config, run_batch
            if args.resume:
                if any(value is not None for value in (args.count, args.deck_a, args.deck_b, args.seed, args.version_a, args.version_b, args.strategy, args.step_limit, args.timeout)) or args.all_matchups or args.log_actions:
                    raise ValueError('再開時は保存済み条件を使用します。プロセス数と今回の上限のみ変更できます')
                config = read_batch_config(args.path)
            else:
                if args.all_matchups and (args.deck_a or args.deck_b):
                    raise ValueError('全対面と個別対面のどちらかを指定してください')
                if not args.all_matchups and not (args.deck_a and args.deck_b):
                    raise ValueError('--all-matchups または --deck-a/--deck-b を指定してください')
                pairs = tuple(combinations(ROSTER, 2)) if args.all_matchups else ((args.deck_a, args.deck_b),)
                config = BatchConfig(args.count if args.count is not None else 100, pairs, (args.version_a or CURRENT, args.version_b or CURRENT),
                                     args.seed if args.seed is not None else 42, args.strategy or 'deck', args.step_limit if args.step_limit is not None else AI_STEP_LIMIT, args.timeout, args.log_actions)
            def progress(summary):
                print(f"{summary['status']} {summary['processed']}/{summary['requested']}  {summary['matches_per_second']:.2f} 戦/秒", file=sys.stderr, flush=True)
            result = run_batch(snapshot, config, args.path, workers=args.workers, progress=progress, invocation_limit=args.run_limit)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if not result['outcomes']['error'] else 2
        if args.command == 'ai-match':
            from poketcgsim.simulation.ai_match import run_ai_match
            match, result = run_ai_match(snapshot, (args.deck_a, args.deck_b), args.seed, args.first, args.policy, args.ai_seed, args.step_limit)
            if args.replay:
                match.save_replay(args.replay)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result['completed'] else 2
        if args.command == 'ai-validation':
            from poketcgsim.simulation.ai_match import run_ai_validation
            result = run_ai_validation(snapshot, args.seed, args.ai_seed)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if not result['incomplete'] else 2
        if args.command == "play":
            try:
                from poketcgsim.ui.desktop import main as play
            except ImportError as error:
                raise ValueError("GUI依存をインストールしてください: pip install -e ./PokeTCGSim[gui]") from error
            return play(snapshot, args.image_dir)
        if args.command == "coverage":
            from poketcgsim.effects.catalog import coverage
            print(json.dumps(coverage(snapshot), ensure_ascii=False, indent=2))
            return 0
        if args.command == "matchup-readiness":
            from poketcgsim.simulation.readiness import matchup_readiness
            result = matchup_readiness(snapshot)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 2 if result["successful_matchups"] != result["required_matchups"] else 0
        if args.command == "matchup-smoke":
            from poketcgsim.simulation.smoke import run_matchup_matrix
            result = run_matchup_matrix(snapshot)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 2 if result["successful_matchups"] != result["required_matchups"] else 0
        if args.command == "list":
            decks = (snapshot.deck(args.deck),) if args.deck else snapshot.decks
            for deck in decks:
                print(f"{deck.deck_id} / {deck.version_id} / {deck.name} / {deck.size}枚 / {deck.version_status}")
                if args.deck:
                    for item in deck.items:
                        print(f"  {item.quantity} x {item.card.name} [{item.card.id}] {item.card.category}")
            return 0
        if args.command == "analyze":
            deck = snapshot.deck(args.deck)
            if args.card_id:
                selected = set(args.card_id)
            elif args.card_name:
                names = set(args.card_name)
                found = {item.card.name for item in deck.items}
                if names - found:
                    raise ValueError("デッキにないカード名: " + ", ".join(sorted(names - found)))
                selected = {item.card.id for item in deck.items if item.card.name in names}
            else:
                selected = {item.card.id for item in deck.items if item.card.category == args.category}
            results = [analyze(snapshot, deck, selected,
                               set(args.basic_id) if args.basic_id else None, args.trials, args.seed)]
        else:
            results = [analyze(snapshot, deck,
                               {item.card.id for item in deck.items if item.card.category == args.category},
                               None, args.trials, args.seed)
                       for deck in snapshot.decks if deck.version_status == "confirmed"]
        output = {
            "schema_version": "s1-probability-1.0.0", "engine_version": __version__,
            "snapshot_hash": snapshot.content_hash, "source": snapshot.source,
            "assumptions": ["60 cards; opening 7; prizes 6; uniform shuffle without replacement",
                            "mulligan conditioning only on explicitly declared complete basic card IDs",
                            "no card effects, searches, turn draws or win-rate simulation"],
            "results": results,
        }
        if args.json:
            print(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))
        else:
            for result in results:
                print_result(result)
            print("初手・サイドの確率のみ。カード効果・サーチ・対戦勝率は対象外。")
        return 0
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    raise SystemExit(main())

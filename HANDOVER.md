# Pokémon TCG Lab — S11実装・レビュー待ち

## 再開手順

1. `C:\GAMEDEV\PokemonTCG` のAGENTS.md、正式v3/v4仕様、`PokeTCGSim/docs/AI_V4_IMPLEMENTATION_PLAN.md`、`PokeTCGSim/docs/S11_SELF_PLAY.md` を読む。
2. `git status -sb`、`git log -5 --oneline`、タグを確認する。S10承認境界は `a00d6c6` / `s10-complete`。S11作業ブランチは `codex/s11-self-play`。
3. S11は2026-12-21のユーザー指示で実装。レビュー承認待ち。S12以降は開始しない。正式AIは `s6-heuristic-2`、固定Baselineは `s6-heuristic-1`。
4. S11の承認後にタグと既存originへのpushを行う。今回はコミットまで。Cloudflareへは変更しない。

## フェーズと成果

- 0、D1〜D4、S1〜S10はレビュー承認済み。公開URLは https://poketcg-lab.ameotoko.workers.dev 。Access許可1名、既存D1・PWAを維持。
- S11-A: S7分析・問題仮説/反実仮想比較、S8バッチ、S9進化的重み更新、S10探索相手を統合。候補を学習勝率で選び、独立検証のゲートで採否判定し、採用候補を次世代の親にする。最後に親を凍結して独立最終評価する。
- S11-B: Baseline・正式AI・固定Hybrid・過去の全採用/棄却候補をLeagueに保持。世代開始時に相手を固定し、過去版を削除しない。
- S11-C: GUI「自己対戦学習」、CLI、対象デッキ・seed数/対戦数・世代・候補・CPU・探索予算・停止条件・累積時間/合計メモリ上限。停止/再開、候補保存直後の障害復元、旧S9版を親にした新規学習。
- S12の正式Champion採用、品質保証スイート、S13構築最適化は未実施。学習の親更新は正式採用ではない。

## 実装の入口

- `PokeTCGSim/src/poketcgsim/agents/training/pipeline.py`: 設定、split分離、世代更新、S7監査、採否、原子的チェックポイント。
- `agents/training/league.py`: AI版・設定・世代・採用/棄却を保持。
- `agents/training/resources.py`: Windows Job Objectと監視プロセスで学習コーディネーターと子プロセス全体を制限。GUIは上限の対象外。時計は累積、メモリはコミットメモリの合計。OS割当失敗・worker異常・未完了を勝敗と分離する。
- `ui/training_center.py`: 別プロセスの学習をQtワーカーから監視し、進捗・League・採否を表示する。終了時は停止要求。旧版を選んで別実験を作ることでロールバック/重み再利用を行う。
- 既存のルール、観測、探索、S9評価、固定Baselineは変更していない。AIに相手の非公開情報・実山札順・未来乱数を渡さない。

## 実行

`PokeTCGSim-Start.cmd` →「自己対戦学習」。CLIは既存Python環境を使用する。

```powershell
$simPython = Get-Content .wrangler/sim-python.local
$env:PYTHONPATH = 'PokeTCGSim/src;.python-deps'
$env:PYTHONIOENCODING = 'utf-8'
& $simPython -m poketcgsim.cli self-play PokeTCGSim/data/training_runs/my-run --config my-config.json
& $simPython -m poketcgsim.cli self-play PokeTCGSim/data/training_runs/my-run --resume
& $simPython -m poketcgsim.cli self-play-status PokeTCGSim/data/training_runs/my-run
& $simPython -m unittest discover -s PokeTCGSim/tests
```

設定JSONは `TrainingConfig` の部分指定も可能。詳細はS11_SELF_PLAY.md。再開は保存条件を使い、ルール・AI・レシピ・学習コード・予算の変更は拒否する。時間予算を使い切った実験は再開できない。途中分析は段階単位でやり直す場合があるが、S8で確定済みの対戦IDは再実行しない。

## ローカルデータとseed

- `data/training_runs/`、`data/batch_runs/`、`data/ai_versions/`、`data/problem_scenarios/`、リプレイ・SQLite・画像キャッシュ・依存実体はGit/公開対象外。既存S9/S10データも維持。新cloneには生データがない。
- Sharedは契約・seed・レシピの正本、Dashboard D1は実戦の正本。実戦40戦と学習結果を混ぜない。旧水と新水を分離。不明情報を推測しない。
- S9最終seed34000〜34007/35000〜35007、S10比較46100/46101など51000未満をS11では予約済みとして拒否する。
- S11既定: 学習51000〜、検証61000〜、最終71000〜。世代ごとに異なる連続範囲を事前確保する。
- S11回帰試験81000/82000/83000、動作確認91000/92000/93000、全5デッキ統合計測101000/102000/103000は、新規実験の独立最終評価へ流用しない。
- 統合計測の生データは `data/training_runs/s11-integration-final/`。初期の `s11-smoke/` と `s11-integration/` も残している。最終集計は `benchmarks/s11-self-play-results.json`。同じ条件の再現計測であり、途中の結果を見て重みや採否基準を調整していない。

## 検証とレビュー

Simulator131/131成功。S11追加8試験は複数世代の採用/棄却、停止/再開、独立split、候補保存後の障害復元、条件不一致拒否、旧版からの開始、実対戦、OSメモリ制限と累積時間制限を含む。型検査・Lint・Dashboard単体16件・ビルド成功。日本語UIの375px/1440px E2E4件成功。Simulatorの1280×720/1440×900と学習画面、Qtワーカーからの一時停止中もGUIが応答することを確認。GUI動作確認seed111000/112000/113000も開発用として使用済み。

全5デッキの統合計測は `python PokeTCGSim/benchmarks/s11_self_play.py`。2世代、世代境界で一時停止/再開、同型込み15組、先後・AI配置均等、固定探索相手と過去候補を使用。最小探索予算・小標本による機能検証であり、正式AIより強くなったという結論には使わない。集計値はCHANGELOGとbenchmark JSONを確認する。

3,240戦・230.35秒・未完了0。第1世代 s9-480bbafdf388c820 は棄却、第2世代 s9-b5337039ae3f268c は学習内の親に採用。独立最終評価は現行187/360勝、候補189/360勝、差+0.56pt、95%seed bootstrap区間0〜+1.11ptで下限正の条件不成立。正式採用はしない。S7の問題仮説は各世代2件を保存・比較した。

## 維持する既存条件

- 公式コード確認済み現行5デッキを使用し、既存レシピ・S6固定Baselineを変更しない。未知効果は開始前に拒否する。
- S9候補は正式採用基準未達。S10も明確な改善未確認。既存比較の詳細は `PokeTCGSim/docs/S10_SEARCH.md` とbenchmarks。
- 画像は公式URLだけを保持し、画像実体を同梱・恒久保存・公開しない。秘密情報・生ログをGitに含めない。
- 単一Gitリポジトリ、origin https://github.com/daichiono/PokemonTCG.git 。強制push・既存履歴書換・自動デプロイは禁止。

## 次の作業

ユーザーのS11継続指示に基づく追加実験を完了。交叉は結果を見て検討する方針で、現時点では未導入。事前固定した追加実験は `PokeTCGSim/docs/S11_EXTENDED.md`、計画は `benchmarks/s11-extended-plan.json`、実行は `benchmarks/s11_extended.py`。3世代・各3候補、学習4seed/検証8seed/最終24seed、51,840戦すべて完走、引分312、異常/時間/Step上限0。生データは `data/training_runs/s11-extended-mutation-1/`。使用した121000〜121011、131000〜131023、141000〜141023は新規実験の最終評価へ流用しない。

開始親は s9-b5337039ae3f268c。新世代の検証差+0.83/+0.77/+1.42ptはすべて95%区間の下限正を満たさず棄却、親更新0件。凍結した開始親の独立最終評価は正式AI2,930勝/5,760戦、候補2,985勝/5,760戦、差+0.95pt、95%区間−0.31〜+2.29ptで改善未確認。正式AIは維持。集計 `benchmarks/s11-extended-results.json`、30本の学習seed軌跡の行動診断 `benchmarks/s11-extended-diagnostics.json`。重み変更で非強制選択1.01〜6.91%、通常行動1.00〜11.74%が変化したが、その手の良否を示す診断ではない。

当初の1,800秒上限で50,771戦を保存して停止し、残る凍結最終評価1,069戦だけを最大300秒/4,096MiBの追加枠で完了した。追加使用23.33秒、実行合計1,823.51秒。`benchmarks/s11_finish_final.py` は学習や候補選定を延長せず、時間停止した最終評価に限定する一度限りの補助手順。停止状態を `self-play-time-budget-state.json` に保持し、元の計画/identityは変えず、結果の `resource_extensions` に別枠を記録。通常のCLIでの予算消費済み学習の再開は拒否する。完了後の `s11_extended.py` は結果の再読込のみで、チェックポイントと使用時間を変えないことを確認した。

追加実験でもSimulator131/131、Dashboard16/16、型検査・Lint・ビルド、375px/1440px E2E4/4成功。AI・ルール・学習の更新/採否本体を変更していない。

S11の追加実験と交叉検討用の基準データをユーザーレビューに提示する。交叉を導入する場合はユーザーの指示に従い、この方式との同予算比較と新しい独立seedを用意する。承認後にタグ/pushする。S12はユーザーの開始指示に従う。

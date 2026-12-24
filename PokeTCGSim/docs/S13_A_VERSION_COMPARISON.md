# 最新補足：S13-Aは承認済み

続くS13-Bで保存結果の分析と新規条件の指標収集を追加した。[S13-B報告](S13_B_ANALYSIS.md)。このページのS13-A結果は維持する。旧A結果は現行版で読取/分析/出力でき、旧A条件の再開は保持a30b417ソースを用いる。新旧の実行指紋は混在させない。

## 以下はS13-A完了時の記録

# S13-A：保存済みデッキ版の比較実行

ユーザー承認済みのS12とCの条件付き推薦を引き継ぎ、ローカルSimulatorへ版比較の選択・条件保存・実行・停止再開・JSON出力を追加した。正式AIは `s6-heuristic-2`、カード効果revision5、既存評価式・重み・カードID/枚数・登録版hashを維持する。構築やAIの自動採否は行わない。

## 操作

Simulatorの「デッキ版比較」から、同じデッキの変更前後2版、比較AI（複数可）、共通相手レシピ/AI、seed数、先後、P1/P2配置、worker、時間/step/メモリ上限を選ぶ。「条件を確認・保存」で実戦数と評価視点を確認してSQLiteへ凍結し、「実行 / 再開」を押す。一時停止後は同じファイルを開き、未処理IDだけ再開できる。

初期カタログはS12で承認・読取確認した実在8版の不変コピー `Shared/catalogs/registered-versions.json`。7版が実行可能で、旧水1.2は未対応。水1.0/1.1、ルカリオ2.1/2.2を選択できる。ルカリオ2.2の所持印刷版未確認と同効果公式例の利用範囲を表示する。任意の保存版は登録できても、60枚確定/公式参照/カード効果/既存AI系統を検証できなければ開始を拒否する。

「保存版を取り込む」は読取専用。Dashboardの全履歴バックアップ1.2、交換JSON1.0/1.1、従来Shared snapshot、専用カタログを受け付ける。現行版だけの交換JSONを複数選択して統合することも可能。同じIDの内容が異なれば拒否し、同名カードの統合や印刷版の推定はしない。バックアップからはカード・デッキ・版・レシピだけを投影し、実戦・所持・購入情報を比較ファイルへ保持しない。Dashboardへの接続・書込は今回追加していない。

利用可能な保存済みAIだけを選択できる。C/Fの設定がローカルにある場合はCを比較画面の初期選択とする。正式AIの既定値は変えない。C/Fの設定がない環境では正式AIを選択し、研究用AI設定を自動生成しない。

CLIでも同じ実行基盤を使う（プロジェクトルート、既存Python環境）。以下のseedは操作例であり、独立評価の予約ではない。

```powershell
python -m poketcgsim.cli comparison-list
python -m poketcgsim.cli comparison-create ./water.ptcgcompare.sqlite3 --before water-v1.0 --after water-v1.1 --ai s6-heuristic-2 --opponent water-v1.0@s6-heuristic-2 --seed 4242 --seeds 2 --workers 2 --budget-seconds 600
python -m poketcgsim.cli comparison-run ./water.ptcgcompare.sqlite3 --run-limit 4
python -m poketcgsim.cli comparison-status ./water.ptcgcompare.sqlite3
python -m poketcgsim.cli comparison-run ./water.ptcgcompare.sqlite3
python -m poketcgsim.cli comparison-export ./water.ptcgcompare.sqlite3 ./water-result.json
```

`--catalog` で上記入力を指定できる。`--ai` と `--opponent 保存版@AI` は反復可能。`--seeds` は各条件に対応する連続seedブロック数であり、全対戦数ではない。`--first both/first/second`、`--placements both/p1/p2` で比較側の先後/配置を指定する。保存先・JSON出力先の既存ファイルを上書きしない。

## 比較条件と互換性

選択版のカードID/数量/hash/親版、既存AIのfamily対応、公式参照、AI設定・ソース、実行/ルール/効果ソース、seed/先後/配置/上限と全条件IDをmanifestへ凍結する。元カタログが後で変わっても選択内容を保持する。再開時は凍結条件を現在のコード/公式参照/AIと再照合し、不一致なら読取・出力だけ許可する。

既存Headless・AIへは従来の系統名を渡し、初期デッキ生成だけを保存版IDへ対応させる。新版同型で相手まで新版へ置き換えない。共通相手は指定版のまま。物理対戦の一意キーは順序付き2レシピ/2AI/seed/先攻側で、完全一致した対戦だけ共有する。同型の両視点は別評価視点として保持し、実戦数へ重複加算しない。片側先攻/配置だけを選んだ条件は均等比較と表示しない。

専用SQLiteの `comparison_meta` / `comparison_results` を使い、旧Batch/学習/リプレイDBへ追加テーブルや列を作らない。結果IDはUNIQUEのINSERTのみ。記録済み未完了も保持し、自動再試行して勝敗に置き換えない。全条件記録後の再実行は拒否する。

SQLiteが正本、`*.progress.json` は表示用。同一ディレクトリでfsync後の原子的置換、アクセス拒否時は最大2秒の限定再試行。失敗時もSQLiteへ保存した結果を残して停止する。表示ファイルを直して再開すると未処理条件だけ進む。プロセス終了時はOSが実行ロックを解放し、Windows Jobの子孫も終了する。保存済みactive状態からの再開ではheartbeat間隔の不確実時間を10秒保守計上する。

最大4worker、全プロセス木4096MiB以下、Below Normal、1実行の連続上限50分・以降10分冷却。比較全体の上限は5〜7200秒、累積保存して再開でもリセットしない。停止猶予は2秒で、未commitの仕掛りIDを次回再計算し得る。完了済みIDは再計算しない。既存Fの時間停止を含む判断は実時間に依存するため、対応seedでも経路・勝敗のbit単位一致は保証しない。

## 受入結果

- Simulator全体312/312（201.549秒）。最終指紋補強後のS13専用19/19を別途確認。専用テストは版選択/未対応拒否、秘密表除外、配置・先後、同型相手固定、ID重複拒否、未完了保持、停止再開、実プロセス終了、累積予算/冷却、進捗保存拒否、既存Headlessとの判断一致、日本語375px/1440pxを含む。
- Dashboard18/18、型検査/Lint/build、既存E2E4/4（375px/1440px）成功。ビルドの既存chunk容量警告は継続。Simulatorの比較画面も既存日本語テーマで確認した。
- 旧172DB全てSQLite整合性・byte hash不変。旧revision164DBは現版再開を引き続き拒否し、revision5の8DBは従来Batch identity一致。AI94 Pythonファイル不変。旧S12公開マスク/ソースzipは `s12_version_verify.py --archive` で追加0戦の照合対象とする。
- 最終実行ソースの機能確認はC/F×水1.0/1.1・ルカリオ2.1/2.2、CLI条件保存→Qtバックグラウンド実行→専用JSON出力、2/4worker、28実戦/32視点全件完走。seed4044207/4044208。強さ・構築優劣の根拠にしない。指紋/出力整合の補強前の機能確認56戦（4044203〜4044206）は別ローカルDBへ保持し、最終成果へ合算しない。
- S12の追加評価0戦、累積4955.549/7200秒のまま。S13の単体/回帰・機能確認は独立評価ではない。4044200〜4044208は今回の機能専用で、新しい独立評価へ流用しない。

機械成果は [受入照合](../benchmarks/S13_A_ACCEPTANCE.json) と [機能確認の凍結条件・安全な結果](../benchmarks/S13_A_FUNCTIONAL.json)。ローカル正本は `data/comparison_runs/s13-acceptance-final`。非公開DB・手札/山札/サイド・画像・実カード記録をGitへ追加しない。

追加0戦の再照合：`python PokeTCGSim/benchmarks/s13_acceptance.py`。`--screenshots` でローカル画面確認、明示 `--functional` の場合だけ未作成の機能用DBを作成・実行する。記録済み条件は再実行しない。旧研究runnerの凍結ソース照合を緩和しない。

## 残る範囲

S13-Aは比較実行と勝/敗/分/未完了/未処理の分離まで。対応差・信頼区間・戦術指標の詳細分析はS13-B、Dashboardへの専用取り込み・表示はS13-Cとして実装指示を待つ。新カード専用評価・任意構築での人間技能・正式AI昇格を認証しない。Cの条件付き推薦を維持する。

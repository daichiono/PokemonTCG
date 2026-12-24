# S14-M1B 低コスト構成の実現性

確認日：2026-12-24。S14-M1合格後の追加調査・設計。既存Simulator/Dashboard/AI/式/重み/効果/レシピ/認証/DB/教師原本は変更しない。クラウド契約、アカウント/リソース作成、配備、学習は行っていない。Linux/Docker/WSLの導入・OS設定変更なし。

## 推薦

**費用対効果は案B：KAGOYA CLOUD VPS 2GBの日額/月額上限プラン＋既存Dashboard＋単一Pythonプロセスが最も高い。** 通常上限770円/月、200GBの掲載を確認した。1GBは550円/月だが、差額220円でAPI/検証/更新の余裕を得る。[公式料金](https://www.kagoya.jp/vps/function-plan/)。Linux/API実測と申込時総額の確認前に動作保証や契約確定とはしない。

| 案 | 位置づけ | 判定 |
|---|---|---|
| A：追加0円 | Python Durable Objects無料枠、またはOCI Always Free VM | 条件付き候補。前者はWasm/形式Adapterの検証が必要、後者は低稼働時の回収・在庫が問題。現時点で安定した恒久0円を保証できない |
| **B：1,000円以下** | 国内2GB VPS、1対戦・A/C・文字カード・手動同期 | 推薦。VPCベータ接続なら追加770円/月、公開Tunnel＋新規domainの更新費込み参考916円/月。外部backup無料枠等の条件は別表 |
| C：4GB | M1の構成を比較用に保持 | 並列/Coaching/大量対戦が不要な今回には過剰。必要量が測定で増えた時だけ再検討 |

利用者最大2名、原則同時1対戦、想定1〜5戦/日。対戦数は料金試算であり固定の利用制限ではない。学習/大量Simulationはローカル、Laptopの常時起動を要しない。[料金・保持量・条件](S14_M1B_COST_COMPARISON.md)、[改訂工程](S14_M1B_REVISED_IMPLEMENTATION_PLAN.md)。

## 必要資源：測定したもの

Windows/Python3.12.16、Qt import禁止、A/Cをそれぞれ新しい単一プロセスで測定。CPU子プロセス/追加スレッドなし、Below Normal。各120境界の最初の合法手を機械的に適用し、A/C判断は別途呼び出した。人間vsAI完走、強さ評価、実教師収集ではない。2実行のseedも異なるためA/C速度の優劣比較には使わない。

| メモリ（MiB、Windows working set） | A | C |
|---|---:|---:|
| Pythonのみ | 20.4 | 20.3 |
| core import後 | 28.9 | 28.7 |
| デッキ読取・対戦作成後 | 29.3 | 29.0 |
| 最初のAI判断後 | 30.7 | 30.5 |
| 120境界時点 | 54.6 | 54.5 |
| 対戦処理までの累積ピーク | 64.9 | 64.6 |
| 再実行検証までのピーク | 98.5 | 88.4 |
| 全ファイル圧縮/展開照合までのピーク | 130.1 | 116.2 |

private committed bytesや段階ごとの全値は[S14_M1B_RESOURCE_A.json](../benchmarks/S14_M1B_RESOURCE_A.json)・[C.json](../benchmarks/S14_M1B_RESOURCE_C.json)。working setはLinux RSSやコンテナー全体のRAMと同一ではない。API/FastAPI/Uvicorn/JWT/connector/OSは含まない。依存を追加インストールしていない。

| 合成操作 | A | C |
|---|---:|---:|
| 回数 | 120 | 120 |
| active処理wall秒 / process CPU秒 | 5.978 / 3.547 | 3.853 / 3.219 |
| 単一core換算CPU比（人間の待ち時間なし） | 59.34% | 83.54% |
| AI観測＋判断 平均/最大ms | 4.710 / 27.181 | 5.143 / 41.217 |
| 適用＋教師保存 平均/最大ms | 28.388 / 223.942 | 21.796 / 52.559 |

M1の24境界平均0.460/0.992msから、局面・prefixが増えると処理量も増えることを確認した。P95、全5デッキ、フルゲーム、API遅延、VPS速度の測定ではない。仮に20秒ごとに1操作なら、この標本のCPU3.2〜3.5秒/2,400秒≒0.13〜0.15%に相当するが、実利用のCPU保証ではない。CPUの平均より、単一要求の検証/JSON/保存/AIの最大待ちと再試行が重要になる。

## ストレージ・長期化

| 時点 | A：state / Replay / 教師原本（MB、10進） | C：同左 |
|---|---|---|
| 24境界 | 0.033 / 0.927 / 2.052 | 0.033 / 0.928 / 2.101 |
| 60境界 | 0.034 / 2.289 / 5.743 | 0.034 / 2.297 / 6.136 |
| 120境界 | 0.034 / 4.586 / 17.990 | 0.035 / 4.629 / 16.417 |

120境界でglobal turn66/69になったが、最初の合法手という偏った経路である。多候補/検索/長期戦全般を代表しない。stateは小さくても、Replayは履歴、教師原本はprefixを含むため増え方が異なる。M1の88.7KB/判断を全長へ固定外挿しない。

zlib level6で閉じた教師DBを圧縮するとA17.99→2.21MB、C16.42→2.13MB、展開byte一致。圧縮率12.3〜13.0%はこの合成標本だけで、容量設計には割引を使わない。元DB/同意/撤回/支援履歴/ID/指紋を損失なく包み、展開後のhash・SQLite整合・S14-A再実行を検証する方式なら互換性を保てる見込み。原本schemaの圧縮列化やprefix削除は採用しない。稼働中DBの生コピーはしない。

## 最低スペックの再評価（Linuxは推定）

| 構成 | 実現性 | 条件/判断 |
|---|---|---|
| 1vCPU/512MB | 動く可能性はあるが推奨しない | 軽量OSでもbackup/exportのピークとconnectorを含め余白が小さい。Windowsの130MiBだけを根拠に採用不可 |
| 1vCPU/1GB | 試験の最低候補 | Qt/学習/CPU poolなし、単一API worker、1要求1判断、圧縮はstream、常時メモリ保持は1対戦。Linux実機で受入が必要 |
| 1〜2vCPU/2GB | **初期運用の推薦** | 1GBとの差額が小さい候補では更新/検証/一時bufferに余裕を持たせる。CPU並列化はしない |
| 2〜4vCPU/4GB | M1比較基準 | 今回の追加価値は小さい。1/2GBでOOMや応答基準未達の場合だけ根拠を示して検討 |

暫定RAM内訳：OS150〜300MiB、connector30〜80、API/core100〜250、処理/SQLite/cache余裕100〜200、合計380〜830MiB程度。FastAPI等の増分は30〜100MiBを仮置きした設計予算で、実測値ではない。Python1プロセスは可能だがOS/connectorは別であり「VM内の全プロセスが1本」ではない。固定fixture/長期fixture、API、backup中も含むLinux cgroup/RSS/available memoryをM2で計測する。スワップ常用を成功条件にしない。

Cloudflareの[production推奨](https://developers.cloudflare.com/workers-vpc/configuration/tunnel/hardware-requirements/)はconnector2台・各4GB/4coreであり、今回の単一1/2GBはその基準を満たすとの主張ではない。低負荷の個人用試験案として実測/復旧を条件に推薦する。単一hostはHAなし。connector計測で収まらなければ再設計する。

## Cloudflareだけで動かせるか

| 候補 | 技術評価 | 採否 |
|---|---|---|
| Python Worker単体 | Pythonが動く。Free ingressの10ms CPU/128MB、ローカルFSは一時。既存SQLiteを永続volumeと扱えない | 単体案は不採用 |
| **Python Durable Object＋R2** | Python DO/SQL APIは公式対応。coreをPythonのまま実行し、DO transactionへstate/履歴/教師イベントを置く案は成立し得る | 0円候補として残すが移植実証前の本命にしない |
| D1/R2だけ追加 | D1はDB、R2はobject保管でPython計算機ではない。DO/D1とR2間を単一SQL transactionにはできない | 計算環境と原子性Adapterが別途必要 |
| Containers basic 1GiB | Linuxコンテナーでcore再利用が容易。$5 Paid必須、idle中の割当RAM/ディスクとDOも課金。一時diskが標準 | 低頻度なら候補、VPSより安いとは限らない |
| 既存Worker＋外部VM/Python | 認証を維持し、標準Python/SQLite/既存検証を使える | 案B推薦 |

根拠：[Python](https://developers.cloudflare.com/workers/languages/python/)・[Python DO対応](https://developers.cloudflare.com/changelog/post/2025-05-14-python-worker-durable-object/)・[DO制限](https://developers.cloudflare.com/durable-objects/platform/limits/)・[Worker制限](https://developers.cloudflare.com/workers/platform/limits/)・[Containers料金](https://developers.cloudflare.com/containers/platform/pricing/)。**DOは通常WorkerのFree10msと同一と決めつけない**。DOのCPU既定30秒を使う設計は可能だが、無料planでの適用/実行と128MB内のPyodide込みメモリは実証していない。

Python WorkersはPyodide/Wasm。純Pythonと対応Wasm wheelを使用できるが、jsonschema4.26.0→referencing/attrs/rpds-pyの固定版対応は未確認。threading/multiprocessingは機能しない。sqlite3は非対応と断定せず、temporary DB作成/serialize/ページ互換を別途検証する。`random.getstate/setstate`、JSON整数/float/tuple復元、同一seedの行動/終局hash、ソース生byteの指紋が一致することが必要。[packages](https://developers.cloudflare.com/workers/languages/python/packages/)・[stdlib/FS](https://developers.cloudflare.com/workers/languages/python/stdlib/)。

DO永続SQLiteは `ctx.storage.sql` であり、既存 `sqlite3.connect(path)` の直接置換ではない。教師イベントをDOへ原子的に保存し、終了後に互換SQLiteへmaterializeするAdapter、ファイル指紋用の生byte manifest、stream exportが必要。Python3.12の既存fixtureをWasm側で復元し、再びWindowsのS14-A/Cで監査できなければ不採用。SQLite file全体をR2へ毎操作転送する案、SQLiteをFUSEへ置けばローカル同等とする案も採らない。大規模JSエンジン移植は不要かつ禁止範囲のまま。

現行モジュール数の割合を「再利用率90%」等とは算出しない。判断/ルール/効果/recipeはVM/コンテナーでほぼそのまま、Web層/永続化/教師同期は新規。Wasm案ではcoreは再利用候補だがstorageと指紋の変更範囲が広く、工数/互換リスクはVMより高い。

## 接続費用を下げる選択

**Workers VPC Service→private Tunnel→VPS** は公式にIP:portへ接続でき、公開hostnameや新規domainを必要としない構成にできる。既存workers.dev/Accessを入口に保つ。[VPC手順](https://developers.cloudflare.com/workers-vpc/get-started/)・[VPC Service](https://developers.cloudflare.com/workers-vpc/configuration/vpc-services/)。ベータ中は全Workers planで追加VPC料金なしだが、GA料金/API変更のリスクがある。[料金](https://developers.cloudflare.com/workers-vpc/platform/pricing/)・[limits](https://developers.cloudflare.com/workers-vpc/platform/limits/)。今回接続実証/設定作成はしていない。

安定版経路を優先する代替はM1の公開Tunnel＋内部Access。こちらは所有active zoneが必要で、所有domain不明なら新規更新費を加算する。VPCだからowner認可が不要になるわけではない。既存WorkerでJWT/許可主体を検証し、下流APIでも元user JWTを確立済みライブラリで検証、loopback APIを公開せず他ユーザーgameを拒否する。`ctx.access` はservice binding等へ自動伝播しない点にも注意する。[公式binding注意](https://developers.cloudflare.com/workers/runtime-apis/bindings/service-bindings/)。

## 完了条件への回答

1. Cloudflareだけ：Python DO案なら可能性あり。既存コードの無変更配備・0円運用を確認済みとはしない。
2. 無料VM：OCIは互換性が高い候補だが、在庫/idle回収で安定性に条件。GCEは米国限定無料computeにIPv4/通信等の費用が加わる。
3. 1/2GB：Windows実測から試験対象として妥当。2GBを推奨、Linux最低動作は未確認。
4. 1,000円以下：案Bで可能な費用構成を確認。外部backup・現CF枠の余裕・新domain等の条件付き。
5. 容量：月1〜5戦/日、teacher10〜30MBなら0.3〜4.5GB/月。Replay/backup/OSを含む表は料金書。100/200GBは十分な初期余白、永久蓄積はしない。
6. 工数：VMの最小MVPを56〜84時間へ再見積もり。削るのは並列job/Coaching/自動同期等で、認証/冪等/永続化/故障試験は維持。
7. S14-A/C互換：原本schema/指紋を保持するAdapterで実現する計画。今回の一時DBは240境界の再実行と圧縮byte復元を確認、クラウド相互運用はM4待ち。
8. 費用対効果：2GB VPS案B。0円Wasmの追加工数が月770円の節約に見合うかは、最長8時間の別承認spikeで判断できる。

追加測定は合成機能検証のみ、新規強さ比較0/学習0。再現用[probe](../benchmarks/s14_m1b_resource_probe.py)。既存M1/S14-C成果は保持し、今回はM2以降の実装へ進まない。

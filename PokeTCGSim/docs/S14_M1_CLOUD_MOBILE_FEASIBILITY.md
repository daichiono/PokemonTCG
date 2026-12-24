# S14-M1 クラウド・スマホ対戦：実現性調査

確認日：2026-12-24（UTC/JSTとも同日）。M1は調査・設計のみ。別途承認されたローカル収集支援GUIの実装とは区別する。API/スマホ対戦/VPS配備は実装しておらず、契約・課金・本番Cloudflare変更も行っていない。

## 結論と確認範囲

既存PythonエンジンをVPSへ置き、現在のDashboardを同一オリジンの操作窓口にする構成は実現可能性が高い。全面移植やネイティブアプリは不要。FastAPI＋既存Python＋SQLiteを第一候補とする。ただし、永続セッション、所有者認可、二重送信、教師記録との一貫性、Linux/Windows間の指紋一致は追加実装・受入試験が必要であり、現状のQtセッションをHTTPへ直結して完成とは扱わない。

| 区分 | 今回の根拠 |
|---|---|
| 調査済み | 現行コード、依存宣言、公開設定、既存S12/S14報告、公式ネットワーク/料金/画像利用条件 |
| 実測済み | Windows/Python3.12.16、Qt importを禁止した24操作の合成検証。状態/リプレイ復元と教師24判断の再実行成功。2画面の未認証GETは既存Accessへ302 |
| 推定 | Linuxでの必要容量/同時2対戦の余裕、MVP工数、月間ディスク増加、モバイル遅延 |
| 未確認 | Linux実行/負荷/2ユーザー実機通信、VPSの実在庫、所有するCloudflare DNS zone、現本番の契約プラン/認証TTLの実値、画像のクラウド利用許諾 |

計測は `.wrangler/s14-m1/` の隔離コードと一時DBのみ。既存DB・教師データ・AI/式/重み/カード/レシピは変更していない。完走対戦0・学習0。機能専用seed6044242は独立性能評価に流用しない。集計根拠は [S14_M1_PROBE.json](../benchmarks/S14_M1_PROBE.json)、公開認証境界の匿名読取確認は[S14_M1_READONLY_CHECKS.json](../benchmarks/S14_M1_READONLY_CHECKS.json)。再現用に[隔離probe](../benchmarks/s14_m1_probe.py)を保存し、通常実行は一時DBと集計標準出力だけ、`--write`時のみ専用集計JSONを置換する。実ユーザーの教師データとして使わない。

## 現行コードと再利用区分

パスは `PokeTCGSim/src/poketcgsim/` 起点。

| ファイル・主要API | 判定 | 対応内容 |
|---|---|---|
| `domain/game.py`：`GameState`, `Action`, `Board`, `Pokemon` | そのまま | 不変dataclassの状態/行動。Qtを持たない |
| `rules/engine.py`：`start_game`, `legal_actions`, `apply_action`, `observe` | そのまま | ルール/合法性/適用のサーバー正本。フロントへ再実装しない |
| `effects/*` | そのまま | 既存カード効果revision5を固定 |
| `storage/snapshot.py`：`load_snapshot` | そのまま | Sharedの既存入力検証 |
| `storage/recipe_catalog.py`：`RecipeCatalog.snapshot/version/family/support` | 薄いAdapter | 登録8版/実行可7版の候補を凍結。版IDとfamilyを区別。レシピ変更禁止 |
| `simulation/official_match.py`：`start_official_match`, `compile_deck` | そのまま＋Adapter | 版選択をcompile、既存familyへAIを対応。版IDをfamilyへ黙って置換しない |
| `agents/versions.py`：`observe_version`, `choose_version` | そのまま | 当初は既存A/Cを固定許可リスト化。ユーザー任意ファイル/GA/探索設定を受け取らない |
| `agents/observation.py`：`agent_observation`, `KnownTopTracker` | そのまま | 本人の許可観測・それまでに知ったトップ情報だけ |
| `simulation/headless.py`：`PreparedDecks`, `run_headless` | 部分再利用 | compile/呼出規約/計測は参考。run_headlessは完走ループなので対話APIの1手操作には直接使わない |
| `ui/session.py`：`ManualMatch.view/submit/submit_batch/ai_step`, `_batch_plan` | 薄いAdapter＋永続化改修 | ファイル名はuiだがQt importはない。引継ぎ/コントローラー/複数選択の仕様を再利用。ただし共有mutableセッションを複数HTTP要求で無保護に操作しない |
| `replay/snapshot.py`：`save_state/load_state/state_hash` | そのまま | RNG込み状態を固定。DBトランザクション内のsnapshot正本へ利用 |
| `replay/history.py`：`ReplayHistory.record/document/from_document` | そのまま＋外側Adapter | 履歴・分岐・再実行検査。復旧には公開観測だけでなく私的snapshotが必要 |
| `teaching/records.py`：`HumanRecorder`, `TeachingStore` | 形式/検証を維持、外側Adapter | 局面/合法手/実選択と版を再利用。既存のゲーム成功→教師保存失敗時停止はGUI仕様であり、クラウドのexactly-once相当処理にはoutboxが必要 |
| `coaching/core.py`：`coach`, `report_text` | そのまま | 許可観測だけで行動後の説明。MVP後オプション推奨 |
| `coaching/service.py`：支援履歴/所有者に応じた準備 | Adapter | 現状はローカルファイル・ローカル閲覧権限。クラウドのowner/transaction/ledgerへ接続 |
| `imitation/data.py`：`audit`, `snapshot_rows`, `temporal_split` | ローカルに維持 | VPSへ学習を持ち込まない。M4で輸入後の監査へ接続 |
| `ui/desktop.py`, `ui/*dialog.py` | Web UIへ置換 | 描画/Qt signals/ファイル選択をAPI/Reactへ置換。盤面/ルールの二重実装をしない |

## Linux互換性と環境固定

pyprojectはPython>=3.12、必須 `jsonschema==4.26.0`、GUI任意 `PySide6-Essentials==6.10.1`。今回のcore検証ではPySide6/shiboken6のimportを明示禁止して成功した。Windows実環境の依存はjsonschema4.26.0 / referencing0.37.0 / attrs26.1.0 / rpds-py2026.9.1。サーバーはQtをインストールせず、M2でFastAPI/Uvicorn/JWT検証ライブラリと推移依存をLinux用にlockする。Windowsの `.python-deps` や`.pyd`をLinuxへコピーしない。

`agents/training/resources.py::Job` はWindows Job Objectに依存し非Windowsを拒否する。`simulation/version_compare.py` の研究用資源制限もクラウド対話経路へ持ち込まない。`simulation/metrics.py::peak_rss_bytes` はWindows/Unix分岐を持つ。クラウドではOS側のcgroup/systemd/Docker上限、CPUジョブ最大2、対話だけを対象とする。GUIのフォント `C:/Windows/Fonts/meiryo.ttc`、画像ローカルパス、既存data junctionはサーバー実装に不要。

**重要な指紋課題**：`ReplayHistory.effect_revision()` やAI設定・S14-Aのfingerprintはソースの生byteを読む。Linuxで通常checkoutして改行が変わると、効果/AI/教師の検証が拒否され得る。検証済みソース/Shared/設定のbyte保存アーカイブとmanifestを配備正本にし、Windowsで作った固定fixtureをLinuxで復元し、Linuxで収集したfixtureをWindowsで監査できることをM2/M4のゲートとする。ガードを緩めて互換扱いにしない。進行中対戦は作成時のrelease/AI/レシピを最後まで固定する。

この端末ではwsl.exeはあるがWSL環境が未導入、Docker/Podmanは見つからなかった。OS機能やLinux環境の新規導入はしていない。したがって「Linux動作確認済み」とは報告しない。Ubuntu24.04 LTS等の提供イメージを候補にし、コンテナー内Pythonを今回と同じ3.12.16から検証する（安全更新時は再受入）。[Ubuntuのサポート周期](https://ubuntu.com/about/release-cycle)も契約時に再確認する。

## 小規模実測と容量見積もり

| 項目 | Windowsの24合成操作での結果 |
|---|---|
| snapshot UTF-8 | 平均33,087 / 最大33,196 bytes |
| 許可観測JSON | 平均9,463 / 最大22,373 bytes |
| 25境界のリプレイJSON | 932,929 bytes |
| 教師SQLite | 2,150,400 bytes（空20,480、増分平均88,747 bytes/判断） |
| 正式Aの観測＋判断 | 平均0.460ms / 最大1.719ms |
| Cの観測＋判断 | 平均0.992ms / 最大8.238ms |

初期配置に偏る小標本でありP95/全対面/完走速度を示さない。既存S12独立評価のC平均1.034/P95 2.575ms、F平均6.102/P95 21.469msはWindows側の別条件参考値で、今回と混ぜない（[S12報告](S12_CHAMPION.md)）。

推定として150〜400人間判断/対戦なら教師原本は概ね十数〜数十MB、Replayも別途増える。prefix記録で長期戦は線形を超えて増えるため、固定88KBを1000手へ機械的に外挿して保証しない。仮に10〜30MB×20対戦/日なら6〜18GB/月で、長期戦・重複バックアップ・索引は別。50GBは保持期間管理を要し、100GB以上なら初期運用に余裕を取りやすい。実測したLinux RAM/遅延ではなく、4GB RAM・2vCPU以上・GPUなし・2対戦上限を暫定推奨する。

## 推奨方式・残課題

REST＋非同期AIジョブ、既存Workerによる同一オリジンproxy、VPSのFastAPI、外向きTunnelを第一候補。Pythonのルール/AIをWorkersへ移植しない。WorkersのCPU/メモリ枠はアカウントプラン次第なので、既存利用量をM2前に確認する。[Workers制約](https://developers.cloudflare.com/workers/platform/limits/)と[FastAPIのプロセス/メモリ](https://fastapi.tiangolo.com/deployment/concepts/)を踏まえ、API1プロセス＋CPUジョブ最大2から始める。

公開Dashboardは `wrangler.production.jsonc` のworkers.dev＋ASSETS/D1、Worker先行で認証。現コードは最大2件のAccess許可メールとJWT署名/issuer/audience/時刻を検証し、APIと資産はprivate/no-store。依頼の「許可2名・TTL延長済み」はユーザー申告として維持し、Secret値/本番TTLは読み取っていない。今回の未認証GET2経路はAccessへ転送されたが、ログイン後スマホUI/APIは未実装・未検証。

画像は大きな保留点。[公式サイトの利用条件](https://www.pokemon-card.com/policy.html)は個人的利用に範囲を置き、他の公衆ネットワーク利用にも制約を示す。Access2名だからクラウド再配信/直リンクが許可されたとは断定できない。許諾確認までは画像をVPS/Workerへ複製・配信せず、MVPはカード名/数値/状態と文字カードで成立させる。権利確認済み画像を採用する場合だけ別途配信・容量・キャッシュを設計する。

実装見積もりはM2 5〜8人日、M3 5〜8人日、M4 4〜6人日、合計14〜22人日（1人日6実装時間、84〜132時間、調達/レビュー待ち/画像許諾待ちは別）。現時点でスマホ対戦可能とはしない。詳細は[設計](S14_M1_ARCHITECTURE.md)、[料金比較](S14_M1_VPS_COMPARISON.md)、[工程・受入](S14_M1_IMPLEMENTATION_PLAN.md)。

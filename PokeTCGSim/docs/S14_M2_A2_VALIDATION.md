# S14-M2-A2 クラウド配備前検証

確認日2026-12-24、出発点`1328375`。S14-M2-A合格後のローカル追加実装・検証と配備設計。**実クラウド/Linuxの受入完了とはしない。S14-M2-Bは開始していない。** 正式AI A・条件付きC・評価式/重み/カード効果revision5・登録レシピ・既存Access/Worker/成績DBは変更していない。学習・強さ評価・大量Simulation・クラウド資源/課金/本番/OS変更は0。

## 結果

| 分類 | 確認した内容 | 結果・限界 |
|---|---|---|
| **実測：Windows** | 固定依存のLinux CPython3.12 amd64 wheel取得、ハッシュ付きoffline解決dry-run | **43配布/19,998,151bytes**。ネイティブLinuxコードのimport/動作は未確認 |
| **実測：Windows** | 205ファイルの配備contextをbyte保持tarで作り隔離展開 | ファイルhash、既存A/C設定、7対応版、Qt非依存を確認。Windows上の別directoryでありLinux実行ではない |
| **実測：Windows** | 5デッキ×8境界のReplay/観測/RNG指紋 | 元環境と隔離contextの**40境界が一致**。Linux再実行用contractを保存。強さ比較ではない |
| **実測：Windows** | 専用SQLiteの一貫backup API→別ファイル復元 | GET・integrity・event件数一致、教師19判断を既存verifyで再実行。すべて一時合成fixture |
| **実測：Windows** | 実loopback HTTP、ACK後process kill→再起動→再送 | 保存済み1手/教師eventの二重適用なし。実Access/Google IAMの接続ではない |
| **模擬：メモリーfake** | Firestore/GCS transaction、upload/commit/応答喪失、再送10回、競合 | head/receipt/event整合、失敗前非公開、commit後receipt復帰を確認。SDK transport/emulator/実サービスではない |
| **模擬：メモリーfake** | Cloud backupの全参照graph検査と新namespace復元plan | 欠落/改変/履歴gap/同一namespace/既存destinationを拒否。再取得・receipt・ownerが復元後も一致 |
| **設計確定** | Access本人JWTとGoogleサービス認証の分離 | Cloudflare専用bindingの`target_url`方式。既存検証コード/認証設定を維持、実接続はM2-B/M3で受入 |
| **未検証** | Linuxコンテナbuild/run、glibc/ネイティブwheel、実RNG/Replay、実IAM/東京latency・peak・費用・復旧時間 | ローカルにDocker/Podman/gcloudなし、WSL一覧はLinux未導入。インストール/有効化はしていない |

全体回帰は **425/425（217.703秒、skip0）**。内訳は前回415＋新規10件で、従来API12件を含む。Dashboard25/25、型検査/Lint成功。最初の専用起動ではimportしたTestCaseまで重複列挙されたためmodule経由へ直し、最終全体は重複なし。Dashboard build/E2Eは変更がなく再実行していない。旧180DB・AI94・既存教師/Replay形式・認証の不変照合は新[機械結果](../benchmarks/S14_M2_A2_VALIDATION.json)を正本とする。

## 変更した範囲

`server/cloud_store.py`に**決定的gzip保存**を追加した。GCSは圧縮bytesをSHA256照合し、`content_encoding`を設定しないため透過解凍による指紋不一致を避ける。保存metadataにencoding/bytesを記録する。旧encodingなしJSONは読取り互換を維持し、新gzipは展開上限32MiB＋1byteで検査する。AIの判断やReplay内部形式を変更していない。

`server/recovery.py`は、静止点metadataとGCS bytesを渡す**ローカル検証器**。backupのschema/manifest/各blob/hash/owner/revision、全revisionのevent/receipt/head対応を検査し、新namespaceへのcopy→publish planを返す。クラウドへの読書き・削除は行わない。現時点は小さいfixture向けのメモリー上の参照実装で、20GiBを一括メモリー展開する運用を認めない。実backupは承認後のstream/chunkコピーとFirestore PITR/backupを組み合わせ、実サービスのrestore drillを必須とする。

孤立候補は静止点inventoryから`unreferenced_hold`へ分類するだけで、**自動削除しない**。graphが参照する候補は、ファイル名が`candidates`でも必ず保持する。全候補へのage lifecycle削除は不可。M2-Bでupload成功ACK喪失/transaction打切り/プロセス終了後の孤立を実サービスで確認し、backup検証済み・十分な猶予・再inventory・generation一致・個別承認後だけ削除する。

追加serverソースのためM2-Aからserver release指紋は変わる。既存engine/AI/effect/collector指紋は同一。旧releaseの保存物は従来どおり不一致で拒否し、自動変換/再実行しない。前回は合成fixtureだけで実ユーザーserver DBは0件。旧JSON保存オブジェクトの読取り互換と、ゲームのrelease指紋ゲートは別の確認事項。今後のrollbackは**対応image＋対応backup namespace**を組にし、gzip非対応のM2-Aへ新データをそのまま渡さない。

## Linuxと配備context

[Dockerfile](../infra/cloud-run/Dockerfile)はPython3.12.16-slim-bookwormの公開Linux amd64 manifest digestで固定し、非root・Qtなし・1プロセス・`firestore-gcs`を既定とする。[依存lock](../infra/cloud-run/requirements-linux-amd64.lock)はLinux wheel43件をversion/SHA256で固定、`--only-binary --require-hashes`でinstallする。base imageはdigestメタデータの取得だけで、pull/build/起動をしていない。Linux wheelsのダウンロードと解決成功をLinux動作合格と数えない。

旧AI/効果/教師収集器は生byte指紋なので、Gitの改行変換だけでも不一致になり得る。既存ソースや指紋算法を正規化して緩和せず、[release作成器](../benchmarks/s14_m2a2_release.py)で**今の承認済み作業treeのbytesをそのままtarへ**入れる。manifestをbuild時に照合し、Cとその固定S9基準JSONも既存bytesで2ファイルだけ含める。これらAI設定は元々Git外なので、fresh cloneだけのbuildは不足として拒否する。学習/設定生成で補完しない。

許可するのはsrcのpy/json、Sharedのschema/catalog/rules JSON、固定AI JSON2件、必要infraだけ。`.git`/`.env`/鍵/JWT/既存DB/実カード成績/Simulation結果/教師記録/Coaching履歴/生Replayはcontextへ入らない。元repoをそのままDocker COPYしない。隔離contextのpreflightとcontractはWindowsで成功したが、Linuxでは同じファイルを再実行してhash/RNG/Replay/AI合法性が一致するまで配備を進めない。

## 費用モデルの訂正と安全上限

45境界の合成traceで、保存単位累積は**raw39,277,904bytes→gzip7,319,320bytes**、最大単位raw1,644,821/gzip305,795bytes。raw教師原本のサイズだけでは、毎revisionで全Replayを保存するGCS累積量を表せない。**旧「90戦・追加約157円/月」は現APIには適用しない。** 旧料金・成果物は履歴として変更していない。

新[再計算](../benchmarks/S14_M2_A2_COST.json)は300commit/600request/戦、累積gzipを`(300/45)^2×1.5`で外挿した仮定で、**約465MiB/戦**。backup1.35倍、soft-delete7日分、Firestore/PITR/7backup、registry/build/log/復元1回、PCへの増分downloadを加えた。長いゲーム/再送/多分岐の実量は未測定で、外挿は容量保証ではない。

平均3秒/request・1USD=150円＋税感度10%・既存Cloudflare追加なしの場合：

| 利用仮定 | 無料枠残量あり：追加 | 無料枠なし：追加 | 判断 |
|---|---:|---:|---|
| 10戦/月 | 約203円 | 約328円 | 初期試験の推薦。総1,000円には既存CF費用C0≤約672円が必要（枠なし側） |
| 30戦/月 | 約567円 | 約864円 | 設計上限候補。C0≤約136円、容量・速度の実証も必要 |
| 90戦/月 | 約1,659円 | 約2,472円 | 現設計上限外、目標を超えるため推薦しない |

3秒は未実測のクラウド平均。60秒の遅い要求が続くと30戦でも追加約4,432〜5,350円となり、max1だけで防げない。CF Paidを新たに要すると30戦・枠なし側は追加約1,689円。**C0と既存契約/枠残量が不明なので「総額1,000円達成」は未証明**。初期は10戦/6,000request/月を推薦し、30戦/20,000requestへの拡張は再レビュー。東京単価出典・金額の仮定と限界は[配備計画](S14_M2_B_DEPLOYMENT_PLAN.md)に記載した。

上限は**設計**で、現在のAPIに月間quota enforcementがあるとは報告しない。人間向け公開前に、Workerの強整合admission（GET/POST/再送/不正要求を数える）と、Firestore上のupload前byte予約（失敗・孤立分も解放しない）を実装・検証する必要がある。予算アラートは通知であり停止装置ではない。max instancesも金額上限ではなく、一時超過や既存保存料金を止めない。

## 残ゲートと再現

実クラウドなしで解消できた項目は上記。**Linux runtime、実WIF/IAM/直接アクセス403、実Firestore/GCSの競合/故障、backup復元時間、quota enforcement、既存CF費用確認**を残ゲートとする。S14-M2-Bの承認を一般公開/教師収集開始承認と読み替えない。M2-Bも隔離smokeから始め、未達なら保存物を保持して停止する。

ローカルPython3.12、既存基礎依存＋隔離server依存をPYTHONPATHへ設定して：

```powershell
python -m unittest discover -s PokeTCGSim/tests -p test_cloud_predeployment.py -v
python PokeTCGSim/benchmarks/s14_m2a2_probe.py
python PokeTCGSim/benchmarks/s14_m2a2_cost.py
python PokeTCGSim/benchmarks/s14_m2a2_release.py <存在しないローカルtarパス>
python PokeTCGSim/benchmarks/s14_m2a2_acceptance.py
```

新機能seed6044642、6044650〜6044654は機能専用で独立強さ比較へ流用しない。既存API回帰は6044542/6044543を機能再現として使用。probeの`--write`は新A2成果だけを保存する。LaptopはBelow Normal・単一probe/回帰最大4worker・4096MiB既存Job制約を維持し、長時間連続計算・新学習/研究は行わない。

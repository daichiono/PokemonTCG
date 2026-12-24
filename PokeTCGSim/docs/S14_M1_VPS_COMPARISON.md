# S14-M1 VPS比較・費用

確認日：**2026-12-24**。公式公開ページの表示を確認。すべて下表は税込、初期費用0円、GPUなし。価格/在庫/キャンペーンは変わるため契約直前に再確認する。今回は申込・契約・支払い・課金設定をしていない。

## 比較と推薦

短期試験の第一候補は **ConoHa VPS・4GB・時間課金・日本リージョン**。長期割引への先払いを避けてLinux/指紋/中断再開を実証し、継続を判断する。容量と月額が明確な代替はさくら4G石狩。XServerクラウドは本日12/24の受付再開告知を確認し、継続運用の有力な低価格候補とするが、個別在庫/契約条件は申込前に確認する。

| サービス/比較プラン | vCPU / RAM / SSD | 通常継続の本体料金 | 12ヶ月の本体費用 | 最短/割引/状態 | 公式根拠 |
|---|---|---|---|---|---|
| ConoHa VPS 時間課金4GB、日本 | 4 / 4GB / 100GB | 6.6円/時、月額上限3,608円 | 上限を12倍：43,296円 | 時間課金は最低利用期間なし。今回クーポン/期間限定値引きなし。申込画面の実在庫は未確認 | [料金](https://vps.conoha.jp/pricing/)、[仕様PDF](https://vps.conoha.jp/pdf/conoha_spec_ja.pdf) |
| さくらのVPS 4G、石狩 | 4 / 4GB / 200GB | 月払い3,520円 | 月払い12回42,240円。12ヶ月一括38,720円は別の支払条件 | 最低3ヶ月。期間限定値引きなし。クレジットカード選択時の試用は条件付きで、今回の料金には含めない | [料金/仕様](https://vps.sakura.ad.jp/specification/)、[契約前注意](https://vps.sakura.ad.jp/vps_resource/pdf/attention_vps.pdf) |
| XServer VPS 単体4GB | 4 / 4GB / 150GB NVMe | 1ヶ月契約欄2,640円 | 同条件12回31,680円（計算値） | **4GB以上の新規受付停止案内**。更新料金欄を確認し、初回の長期割引値と混ぜない。最短解約条件は契約前要確認 | [初回/更新料金](https://vps.xserver.ne.jp/price.php) |
| XServer VPSクラウド4GB・50GB型 | 4 / 4GB / 50GB NVMe | 1ヶ月契約2,480円 | 同条件12回29,760円。12ヶ月契約掲載2,068円/月は年額換算24,816円で前払額要確認 | **12/24 11時に全プラン受付再開**の公式告知を確認。個別在庫/最短解約は未照会。キャンペーンの無料期間を算入しない | [料金](https://vpscloud.xserver.ne.jp/price/)、[12/24再開告知](https://vpscloud.xserver.ne.jp/news/detail.php?view_id=20286) |

ConoHaには1ヶ月まとめトクの初回/更新2,189円掲載もあるが、時間課金と別契約で先払い・途中解約条件が異なる。初回だけの最安表示や長期換算を、いつでも解約できる通常月額として比較していない。年額は上表で明示した計算/契約条件を区別する。XServerクラウドは検索/一部表示に旧停止案内が残っていたため、[12/18告知への12/24追記](https://vpscloud.xserver.ne.jp/news/detail.php?view_id=20229)と新しい再開告知を優先した。単体VPS4GBの停止表示とは別サービスとして扱う。

さくらは国内の石狩/大阪/東京で料金が異なるため、上表は石狩に固定。地域と同スペックの取扱いは[公式region説明](https://manual.sakura.ad.jp/vps/support/service/region-guide.html)参照。ConoHaは仕様PDFの日本を確認したが具体的ゾーン/在庫は未確認。XServerクラウドは[国内データセンターの公式説明](https://vpscloud.xserver.ne.jp/support/faq/support_datacenter.php)まで確認し、都市を推測していない。

## バックアップ・通信・運用

| 項目 | ConoHa | さくら | XServer単体/クラウド |
|---|---|---|---|
| バックアップ | 100GB自動backup月363円の掲載あり。現行Webは日次/最大30世代、仕様PDFには最大3世代とあり、サービス版/既定世代/追加費用を契約時に再確認 | 標準server backup機能なし。アプリ側snapshot＋別保管を自分で用意 | 単体とクラウドを混同しない。クラウドは日次/最大7日を標準機能として掲載。全体復元であり個別SQLiteの整合backupの代わりにはしない |
| 転送量 | 本体は上限なし/追加転送料なしの公式案内。帯域/濫用制限は別 | 100Mbps共有、転送量無制限の仕様。速度保証ではない | クラウドは契約あたり最大100Mbps、転送量無制限。単体は別仕様を契約前確認 |
| Linux/Docker | Ubuntu等/Docker templateを掲載。採用版の実動はM2で検証 | Ubuntu等の提供OSとroot運用、Docker導入は運用側で行う | クラウドはOS/image・root・セットアップを提供。採用Ubuntu版は契約前確認 |
| Cloudflare接続 | いずれもTunnelの必要な外向き通信とDNS解決を許可する。標準連携済みとはしない | 同左 | 同左 |
| 管理/拡張 | 全案ともroot OS更新/ログ/監視/復旧は運用者責任。providerの管理パネル/スケールは使えるが、プラン移行条件・停止時間・IP維持は事前確認 | 同左、region変更は別移行 | 同左。クラウドの複数台機能はあるが初期には追加DB/NFS/LBを契約しない |
| 移行/解約 | 汎用Linux/SQLite/byte artifactなら他社へ搬出可能。データ退避後に時間課金server削除、まとめトク返金不可条件に注意 | 最低期間/満了手続きと支払い時期を確認、先に外部backup | 受付再開、最短解約、バックアップの搬出方法を確認してから比較を確定 |

根拠：[ConoHa料金](https://vps.conoha.jp/pricing/)、[ConoHa現行FAQ](https://vps.conoha.jp/)、[維持調整費を含む総額PDF](https://vps.conoha.jp/pdf/surcharge_price_ja.pdf)、[さくらbackup説明](https://manual.sakura.ad.jp/vps/support/service/backup-guide.html)、[さくら仕様PDF](https://vps.sakura.ad.jp/assets/pdf/spec.pdf)、[XServerクラウド機能](https://vpscloud.xserver.ne.jp/functions/)、[同backup復元](https://vpscloud.xserver.ne.jp/support/manual/man_server_vps_backup.php)。

資料に差がある項目は未確認を残す。ConoHaの363円は掲載総額を用いた参考予算で、追加世代等を含む確定見積もりではない。サービス維持調整費を別途もう一度加算していないが、申込画面の総額との一致を確認する。さくら最低期間は[公式契約説明](https://manual.sakura.ad.jp/vps/support/service/contract-guide.html)でも再確認する。

## 必要スペックの根拠

利用者2名・同時最大2対戦・API1プロセス＋CPU job最大2、A/C中心、学習/大量Simulation/独立評価なし。論理的な初期目標は2vCPU/4GB/SSD50〜80GBだが、比較対象の4GBプランは4vCPU/100〜200GB等になり、その余裕を利用する。

Windows合成24操作の実測：snapshot平均約33KB、許可観測平均9.5KB/最大22.4KB、教師増分約88.7KB/判断、Replay25境界約0.93MB。A/C判断平均0.460/0.992ms。これはLinux/全局面/2並列の速度ではない（[実測と限界](S14_M1_CLOUD_MOBILE_FEASIBILITY.md)）。

Linux RAMは未計測。暫定予算としてOS/connector/APIに約1GB、CPU子プロセス2本に各0.2〜0.5GB、状態/SQLite/cache/余裕を加えて4GBとする。swapを常用して性能を稼がず、cgroupと2対戦上限、長期戦/候補数/ディスク上限を設定する。実測した必要量とは区別する。

保持量は10〜30MB/対戦×20対戦/日という仮定なら6〜18GB/月。prefix増大・Replay・backupは別。50GB型では保持期間と外部保管が必須で、100GB型を試験第一候補にする理由の一つ。カード画像は許諾未確認で初期再配信しないため、この容量に大量画像を含めない。

## 月額/年額予算

- ConoHa時間課金4GBの上限3,608＋掲載backup363＝**参考3,971円/月、47,652円/年**。未使用時間の扱い、世代追加、実請求総額は契約前確認。
- 外部backup先の例としてConoHa object storageは[公式掲載545円/100GB・月](https://vps.conoha.jp/objectstorage/)。上記へ単純追加なら参考4,516円/月、54,192円/年。暗号化/容量/接続/保持設計と契約条件は別途確認する。
- さくら石狩は本体3,520円/月、42,240円/年、または12ヶ月一括38,720円に外部保管費を加算。最低期間中の費用とbackup運用工数を無視しない。
- XServerクラウドは本体2,480円/月の掲載でprovider日次backup込み、12/24受付再開を確認。50GBの保持量管理と在庫/解約条件、外部backupを含めて確認後に候補を確定する。

上記はVPS/明記したbackupだけ。既存Cloudflare契約料金、将来追加分、domain取得/更新、外部保管の超過分は含めない。現在はworkers.devのみを公開設定で確認し、所有DNS zone/既存Cloudflare課金プランは未確認なので**追加domain/Cloudflareを含む総費用は未確定**。この点を隠して月額総額を断定しない。[Workers制約](https://developers.cloudflare.com/workers/platform/limits/)を確認し、M2前に現プランと利用量を照合する。

契約前の確定項目：日本zone/実在庫、採用Ubuntu、通常更新総額と維持調整費、最低期間/満了/返金、backupの世代/整合性/外部保管、転送制限、Tunnel向け外向き通信、所有domain、稼働中gameを保持したupdate/rollback、データ搬出。ユーザーが具体的な費用・契約を承認するまで申し込まない。

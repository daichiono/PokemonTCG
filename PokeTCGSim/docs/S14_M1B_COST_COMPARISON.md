# S14-M1B 料金・容量比較

公式情報確認日：**2026-12-24**。新規契約/リソース作成/支払いなし、実在庫・本人審査・申込最終画面は未確認。日本円の国内料金は税込の掲載値。海外USD料金は税を含まない公表値として扱い、円換算は**仮定1USD=150円、税感度10%**で計算する。現在の為替レートや請求税額の断定ではない。期間限定creditは恒久無料に算入しない。

既存Cloudflareの実支払額を `C0`、追加費用を `Δ` とすると実際の総費用は `C0+Δ`。既存契約plan/Access席数/共有無料枠の残量は未確認。以下の「月額総額/年間」は追加分Δを示し、C0を0円と仮定しない。月額1,000円は追加費用の目標である。

## 推薦3案と必須費用の内訳

| 項目 | A：無料目標 | **B：低コスト推薦** | C：M1の余裕構成 |
|---|---|---|---|
| サービス/plan | Python DO Free＋R2、代替OCI Always Free | **KAGOYA CLOUD VPS NVMe 2コア/2GB・日額/月額上限** | M1 ConoHa時間課金4GBを補正した比較基準 |
| CPU/RAM/disk | DO128MB/Wasm、またはOCI下表 | 2vCPU / 2GB / 200GB | 4vCPU / 4GB / 100GB |
| 通常固定費 | 枠内$0 | 月上限770円 | PDF総額3,969円 |
| 従量/通信 | Free上限停止またはOCI枠内、保証なし | 本体は日額28円・月上限、停止中も課金。転送追加費用/制約は契約時確認 | 7.3円/時・月上限、停止中も資源確保費用あり |
| DB | DO SQL枠内、OCIなら同一VM SQLite | 同一VM SQLite、追加0円 | 同左 |
| backup必須 | 外部保管＋PC検証。枠内なら追加0 | 整合snapshot＋外部保管＋PC。R2 Standard余剰無料枠なら0円 | 同じアプリbackupなら0円条件。有料provider backup追加は任意 |
| domain | DO内部bindingなら不要。OCIもVPCなら不要 | VPCなら不要。公開Tunnelなら所有zone、未所有時は更新費例1,750円/年 | 同じ条件 |
| Cloudflare追加 | Free＋余剰枠、R2有効化要確認 | FreeのままVPC betaなら0円。Paid強制昇格はしない | 同左 |
| 月額追加総額 | 条件付き0円、未実証 | **770円、domain更新費込み月換算915.83円** | **3,969円、domain込み4,114.83円** |
| 年間追加総額 | 条件付き0円 | **9,240円、domain込み10,990円** | **47,628円、domain込み49,378円** |
| 初期費用 | $0条件、card認証があり得る | VPS0、domain取得料は適用資格/名前で別確認 | VPS0、domain同左 |
| 超過リスク | 無料停止、在庫/回収、Wasm互換、storage超過 | R2累積、追加instance/有料snapshot、VPC GA料金、domain更新 | 同左＋高い固定費 |
| コード再利用 | DOはcore候補/教師storage Adapterが大きい。OCIはVM同等 | engine/AI/効果/既存SQLite検証を維持、API等だけ新規 | 同左 |
| 工数/運用/保全 | DO80〜124h、OCI56〜84h＋調達不確定。保全条件が多い | **56〜84h、単一host更新/backup、故障試験で受入** | 56〜84h、余白は増えるがHAではない |
| 推奨度 | 無料を優先する場合の条件付き候補 | **第一推薦、Linuxで実証後に契約判断** | 今回は費用に見合う価値が小さい |

根拠：[KAGOYA新基盤価格](https://www.kagoya.jp/vps/function-plan/)・[日額/更新/オプション条件](https://support.kagoya.jp/vps/charge/index.html)・[ConoHa調整費総額PDF](https://vps.conoha.jp/pdf/surcharge_price_ja.pdf)・[domain更新料金](https://www.xdomain.ne.jp/domain/price.php)・[DO価格](https://developers.cloudflare.com/durable-objects/platform/pricing/)・[R2価格](https://developers.cloudflare.com/r2/pricing/)。KAGOYAは表示と請求の端数に約1円の差があり得る。上表は新domainの初年度割引0円を使わず通常更新の継続費を比較した。初年度取得の確定額は別承認時に示す。

**M1補足訂正**：M1はConoHa時間課金4GBのWeb表示3,608円を本体としていたが、調整費込みPDF総額は3,969円。今回はこちらを保守的な比較値とする。Web/PDFの表示範囲差を解消した確定見積もりではなく、申込総額と照合が必要。旧M1証跡を上書きしない。backup363円を加える場合は4,332円/月・51,984円/年（domain別）となり、M1の3,971円試算を継続費として使わない。

## 低価格VPS：短期と長期を分ける

本体以外のDBはローカルSQLiteで0円。backup/domain/CFは上記共通条件を各行へ加算する。新規在庫は全候補未確認。下表の年額は月払い12回、別欄の年払い割引と混ぜない。

| サービス/plan | vCPU/RAM/SSD | 通常短期費用/月 | 年額（月払い×12） | 長期別条件/備考 |
|---|---|---:|---:|---|
| KAGOYA NVMe 1GB | 1/1GB/100GB | 上限550円（日20円） | 6,600円 | 年払い6,072円。初月日額が別に発生する条件、返金/変更条件を確認 |
| **KAGOYA NVMe 2GB** | 2/2GB/200GB | **上限770円（日28円）** | **9,240円** | 年払い8,580円は別契約。初期試験は年払い不要 |
| KAGOYA NVMe 3GB | 3/3GB/400GB | 上限1,430円 | 17,160円 | 1,500円帯の上限候補、今回不要 |
| ConoHa 512MB | 1/512MB/30GB | 時間1.3円/上限751円 | 9,012円 | 1ヶ月まとめトク総額460円、更新同額のWeb掲載。512MB採用は保留 |
| ConoHa 1GB | 2/1GB/100GB | 時間1.9円/上限1,065円 | 12,780円 | **1ヶ月まとめトク総額763円**、更新同額掲載。年払い等と混ぜず前払/中途解約を確認 |
| ConoHa 2GB | 3/2GB/100GB | 時間3.7円/上限2,033円 | 24,396円 | 1ヶ月まとめトク総額1,259円、更新同額掲載 |
| さくら512 石狩 | 1/512MB/25GB | 643円 | 7,716円 | 年払い7,078円。最低3ヶ月、512MBは非推奨 |
| さくら1G 石狩 | 2/1GB/50GB | 880円 | 10,560円 | 年払い9,680円。domain追加だと月換算1,025.83円 |
| さくら2G 石狩 | 3/2GB/100GB | 1,738円 | 20,856円 | 年払い19,118円、1,000円目標外 |
| XServer VPS 2GB | 3/2GB/50GB | 1ヶ月1,980円 | 23,760円 | 更新も1ヶ月1,980円。36ヶ月換算1,265円は前払別条件 |
| XServer VPSクラウド | 最小4/4GB/50GB | 1ヶ月2,480円 | 29,760円 | **512MB〜2GBプランなし**。4GB以上受付再開はM1確認を保持 |
| DigitalOcean Basic Regular | 1/512MiB/10GiB | $4（感度660円） | $48（7,920円） | 短期秒課金、512MBと10GiBは不足リスク |
| DigitalOcean Basic Regular | 1/1GiB/25GiB | $6（感度990円） | $72（11,880円） | 週次backup20%なら$7.2/感度1,188円、domain別。東京を前提にせずSG等の在庫確認 |

公式：[ConoHa表示](https://vps.conoha.jp/pricing/)・[総額PDF](https://vps.conoha.jp/pdf/surcharge_price_ja.pdf)、[さくら地域別](https://vps.sakura.ad.jp/specification/)、[XServer初回/更新](https://vps.xserver.ne.jp/price.php)・[cloud](https://vpscloud.xserver.ne.jp/price/)、[DigitalOcean本体](https://www.digitalocean.com/pricing/droplets)・[backup](https://docs.digitalocean.com/products/backups/details/pricing/)。海外は税・為替・通信超過・VPS以外の固定資源を別途確認。日本からのRTTは全社未実測で、国内<SG<米欧の傾向を予想するに留める。

500円以下はConoHa512MBの前払候補にあるが、512MBの未検証リスクを負って220〜310円節約する価値は低い。1,000円以下の2GB国内候補があるため、海外の不確実な最安広告や長期キャンペーンを優先しない。Hetznerは公式HTMLで地域/通貨別の確定価格を取得できず、数値順位へ混ぜていない。[公式](https://www.hetzner.com/cloud/)。

## 無料VM・継続条件

| 項目 | Oracle Cloud Infrastructure Always Free | Google Compute Engine Free Tier |
|---|---|---|
| 新規契約 | 公式signup案内あり。本人審査/在庫は未確認 | 公式案内あり。billing accountが必要、審査/割当は未確認 |
| CPU/RAM | x86 E2.1.Micro最大2台、各1GB/1⁄8 OCPU burst。ARM A1は現在**合計2 OCPU/12GB**相当 | e2-micro 1GB、2vCPU表示・持続合計0.25vCPUのshared core |
| 無料disk | home region合計200GB boot/block、volume backup5個。初期bootは約50GBとして枠を予約 | standard persistent disk30GB-month。SSD/balancedを無料と扱わない |
| 地域/通信 | home region限定。日本を選べるか/当該shape実在庫は未確認 | Oregon/Iowa/S.Carolina限定、日本なし。無料egress1GB/月（対象外宛先あり） |
| 回収/停止 | 7日間のCPU P95<20%・network<20%、A1はRAM<20%も含むidle条件で回収され得る | 非preemptible枠だがSLA/在庫/maintenance/利用規約は別。無料枠の廃止/変更を永久保証しない |
| card/課金 | card本人確認。Free-only維持/明示PAYG移行なしなら制限がある。PAYGで枠外資源を作ると課金 | card等の支払手段を伴うbilling。超過分が従量課金、IPv4は別料金 |
| disk/backup保全 | block永続性とinstance回収後の再起動可能性は別。外部とPCの復元用copy必須、trial終了超過object削除条件も注意 | PDを独立保持する設定と削除事故防止。snapshot/別コピー費用はcompute無料枠外 |
| Python | Ubuntu/x86は標準CPython。A1ではARM用rpds等wheel/同一fixtureを確認 | Linux x86_64で再利用しやすい。1GB RAM/CPU burstを受入試験 |
| 月額総額 | 枠内＋VPC＋外部/PC枠内なら条件付き0。新domain経路ならD/12 | compute/disk0でもIPv4 `$0.005×730h=$3.65`＋egress/backup/ログ等。感度602.25円＋変動分 |
| 年額 | 条件付き0、継続保証なし | IPv4だけ参考$43.80/感度7,227円、その他別 |
| 判定 | 案AのVM候補、今回の低稼働は回収条件に合いやすく主運用にしない | 「完全無料VM」としては不採用。低料金候補だが国内770円の方が単純 |

根拠：[OCI資源/回収/在庫](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)・[card/アカウント条件](https://www.oracle.com/cloud/free/faq/)、[Google無料枠](https://docs.cloud.google.com/free/docs/free-cloud-features?hl=en)・[shared CPU](https://docs.cloud.google.com/docs/compute-area/vcpus)・[IPv4料金](https://cloud.google.com/vpc/network-pricing?hl=en)。古いOCI「4OCPU/24GB」の情報は今回の無料枠として使わない。無料形状の在庫を確認するためにアカウント/VMは作っていない。

Cloudflare Accessの再利用はどちらも既存Worker→private VPC/Tunnel→APIで可能な設計。外向き通信が必要であり、GCEのIPv4を外してもNATが有料なら節約にならない。IPv6だけの無料出口の可否は未検証。無料回収を避ける人工負荷は運用案にしない。AWS等の期間限定credit/無料期間は恒久0円VMとして採点しない。

## サーバーレスとCloudflareのみの費用

| 候補 | 計算/DB/保持・backup | 追加総費用・工数・採否 |
|---|---|---|
| Python DO Free＋R2 | ingress100k/日、DO100k/日・13,000GB-s/日、SQL5GB・5M read/100k write/日。R2下記 | 余剰枠内0円/年0、domain不要。全体80〜124h推定、Wasm/教師materialization互換が未確認 |
| Containers basic | 1⁄4vCPU/1GiB/4GB、Paid$5、RAM/CPU/disk/DO料金。永続層はDO/R2等が別途必要 | 下の利用量表、概ね825〜986円/月の感度（1〜5戦/日、無料枠未使用時）。新domain不要。全体72〜108h、余裕が小さくVPSより複雑 |
| Cloud Run request-based | 1vCPU/1GiB、min0/concurrency1/max1案。Firestoreのstate/履歴/outbox transaction＋object原本/backup。local FSは揮発 | compute枠内でもDB/通信/image/log別。下の試算、全体72〜108h。候補に残すが互換Adapterが増える |
| Azure Container Apps Consumption | 月180k vCPU-s/360k GiB-s無料、min0可。DB/Blob/registry/log/外部通信別 | 無料計算枠だけで総額0としない。価格ページの地域単価が動的で未確定、同等構成の総額未確定。今回は採用しない |
| Render Free | 750instance-hours/月、15分無通信でsleep、復帰約1分。永続diskなし、Free Postgres30日期限 | 外部DBなしでは教師保存不可。外部DB込みなら0円候補だが追加互換工数。総額未確定、対戦基盤の第一候補外 |

根拠：[Workers](https://developers.cloudflare.com/workers/platform/pricing/)・[DO](https://developers.cloudflare.com/durable-objects/platform/pricing/)・[Containers](https://developers.cloudflare.com/containers/platform/pricing/)・[Cloud Run](https://cloud.google.com/run/pricing)・[Firestore](https://cloud.google.com/firestore/pricing)・[Azure](https://azure.microsoft.com/en-us/pricing/details/container-apps/)・[Render制限](https://render.com/docs/free)。DO/Containersは認証済み内部bindingを使い、別domainを要求しない。Python coreをJSへ移植しない。各全体工数はAPI/UI/同期を含み、互換性の未解決で増える可能性がある。

### Containersの利用感度

basicを1対戦50分awake、月30日、CPU15秒/対戦と**仮定**。memory25GiB-h、CPU375vCPU-min、disk200GB-hのPaid込み枠を引く。CPU実使用以外に割当RAM/diskは待ち時間も対象。DOは128MB×awake時間でも月400kGB-s内、操作数/SQLは枠内、R2は10GB内を仮定。snapshot beta無料は永続無料に算入しない。

| 戦/日（月） | awake時間/月 | RAM＋disk追加USD | 本体$5込みUSD/月 | 円感度/月 | 年感度（同月×12） |
|---|---:|---:|---:|---:|---:|
| 1（30） | 25h | 0 | 5.0000 | 825 | 9,900 |
| 3（90） | 75h | 0.4752 | 5.4752 | 903 | 約10,841 |
| 5（150） | 125h | 0.9756 | 5.9756 | 986 | 約11,832 |
| 10（300） | 250h | 2.2266 | 7.2266 | 1,192 | 約14,309 |

5戦/日でも20%のawake増加や為替で1,000円を超える。sleepを短くすれば節約できるが、cold startと外部state復元が増える。24時間awakeならmemoryだけで約$6.35、disk約$0.69が$5へ加わる。既存がPaidなら$5はC0側に既計上でΔから除くが、契約状態は未確認。Container diskは標準でsleep後消える。[lifecycle](https://developers.cloudflare.com/containers/concepts/architecture/)。新snapshot機能もimmutable/30日TTLでmemoryを復元せず、毎操作のACK済みtransactionの代替にはしない。[snapshot](https://developers.cloudflare.com/containers/guides/snapshots/)。

### Cloud Runの計算以外も含める

us-central1のrequest-based表示を基準に、400要求/対戦・1秒/要求・1vCPU/1GiBと仮定。月30/90/150/300戦で12k/36k/60k/120k vCPU-s、同GiB-s、requestsも12k〜120k。180k vCPU-s/360kGiB-s/2M requestsの無料計算枠内。ただしcold start/復旧/検証を別計上する。3秒/要求・月300戦ならCPU360k秒となり、超過180k×$0.000024＝$4.32（感度713円）だけでも発生する。

| 内訳 | 必要費用/条件 |
|---|---|
| 計算 | 上の1秒仮定は0。実region/起動/処理時間/共有枠で変動 |
| 永続DB | Firestore Standardは1GiB/50k read・20k write/日無料。teacher全prefixをDBへ積まず、state/events/outboxをtransaction保存、1MiB document上限を考慮して分割。managed backup/PITRは無料ではない |
| 原本/backup | GCS US対象regionの無料5GB-month等を使える場合だけ枠内0。Tokyoに同じ無料条件を当てない。別copy/世代を含めて計算 |
| image/build | Artifact Registry0.5GiBまで無料、超過約$0.10/GiB-month。旧releaseも保持し、build/scan費用は設定依存。例1GiB保持なら$0.05/月程度（scan別） |
| ログ | 通常Logging月50GiB無料だがネットワークログ等は別。私的本文を出さず0.25GB/月以内の運用仮定 |
| 通信 | browser観測＋原本exportで例30MB/対戦なら月0.9/2.7/4.5/9GB。参考$0.12/GiBで全量を保守的に計上すると約$0.10/$0.30/$0.50/$1.01。Cloud Runの1GiB無料はNorth America内条件で、日本向けへ無条件適用しない。一方、対象US GCSから日本へ直接exportするならGCS側の100GB/月枠を使える場合があり、出口を分けて計算する |
| domain/CF | run.app→既存Worker経由なら新domain不要。Cloud Run入口でも元Access user JWTと専用service認証を検証、匿名direct APIは拒否。CF枠はC0/Δ分離 |

したがって例の小利用・US枠・image1GiB・追加DB枠内なら**月$0.05〜約$1.1（感度8〜182円）、年約99〜2,178円**程度に収まり得るが、これは構成/保持/出口を指定した条件付き推定で、Tokyo含む確定総額ではない。未同期蓄積・backup・別region・高いCPU時間を含む場合は上がる。Cloud SQL等の常設DBを必須にすると、この試算は成立しない。GCSの5GB保存枠と100GB通信枠、GCEの1GB通信枠、Cloud Runの1GiB域内枠を共用の同一枠としない。

根拠：[runtime一時FS/停止](https://docs.cloud.google.com/run/docs/container-contract)・[Firestore価格](https://cloud.google.com/firestore/pricing)・[document上限](https://docs.cloud.google.com/firestore/quotas)・[GCS storage/通信](https://cloud.google.com/storage/pricing)・[Google無料枠](https://docs.cloud.google.com/free/docs/free-cloud-features?hl=en)・[Registry](https://cloud.google.com/artifact-registry/pricing)・[Logging](https://cloud.google.com/products/observability/pricing)。cold start秒数は未実測。scale-to-zeroと原子的教師保存は両立可能な設計だが、ローカルSQLiteファイルを永続正本にする案は不可。1要求でbounded処理し、request-basedの応答後CPUへAI完了を任せない。

## 容量：30日保持の再計算

単位は10進GB/MB、**1戦10/20/30MBは教師原本だけ**と保守的に解釈。別Replayをteacherの30%と仮置き（120境界標本は約26〜28%）。state/索引0.25GB、WAL/一時領域0.25GB、ログ0.25GB、OS/Python/2release計6GB、更新/復旧空き4GBを予約しbase10.75GB。さらにDB/Replayのローカルbackup1コピーを加える。provider full-VM snapshot費用/容量とは別。

`T=N×S/1000`、本体＋Replay=`1.3T`、**VM必要容量=`10.75+2.6T`**、外部backup1コピー=`1.3T`。1ヶ月分だけ保持する前提で、圧縮効果を割り引かない。

| 戦/日（月） | teacher10MB：月GB / VM必要GB | teacher20MB：同左 | teacher30MB：同左 | 外部1コピーの範囲GB |
|---|---|---|---|---|
| 1（30） | 0.30 / 11.53 | 0.60 / 12.31 | 0.90 / 13.09 | 0.39〜1.17 |
| 3（90） | 0.90 / 13.09 | 1.80 / 15.43 | 2.70 / 17.77 | 1.17〜3.51 |
| 5（150） | 1.50 / 14.65 | 3.00 / 18.55 | 4.50 / 22.45 | 1.95〜5.85 |
| 10（300） | 3.00 / 18.55 | 6.00 / 26.35 | 9.00 / 34.15 | 3.90〜11.70 |

標準3戦/日20MBならVM約15.43GB、外部2.34GB/月。未同期3ヶ月ならbase+2.6×(1.8×3)=24.79GB。5戦/日30MBを12ヶ月残すと約151.15GBで100GBには収まらない。200GBにも永久蓄積しない。古いデータ削除が承認されなければ、容量/費用を再計算し、未同期を消す代わりに新規対戦を安全に一時停止する。

### backupと軽量化の条件

R2 Standardは月10GB-month/1M Class A/10M Class B無料、egress無料。**新規subscriptionは2027-01-01から$0.0185/GB-month**、既存は条件付き移行期間がある。今回未契約なので将来費用は新単価を使う。Standardのみの無料枠で、別プロジェクトとの共有残量確認が必要。[公式](https://developers.cloudflare.com/r2/pricing/)。

VMのraw一式を毎日全世代保存すると外部5.85GBで済まない。案Bの0円backup条件は、immutable終了済みgameを1つずつ保存し、現行game/小さいcontrol DBだけ整合snapshotを更新、旧release/設定はbyte archive保持、全体外部計10GB未満/操作枠内、PCにも検証copyがある場合。10戦/日30MBの外部11.7GBなら無料枠を超え、2GB分へ切上げで約$0.037/月（感度約6.11円）等が加わる。手動同期までの未送信gameも外部backup対象にする。

KAGOYA等のprovider snapshotは任意の追加策であり、0円とはしない。サポートの旧KVM欄とNVMe/機能表の仕様差、定期機能停止表示もあるため料金/可用性を申込時確認する。7世代を無条件で有効化しない。必須なのはサービス別の高額snapshotではなく、整合DB・原本・版/指紋・鍵を復旧できる独立copyと復元試験である。

保存運用：終了game export→PCでbyte hash/SQLite/再実行/ID重複/撤回/支援情報/版を検証→PCバックアップ確認→cloud側に検証receipt→**対象一覧とhashを示してユーザーが明示承認した旧データだけ整理**。未同期・未検証の自動削除は禁止。圧縮は完了原本のlossless wrapper、audit前に展開する。新形式の教師原本へ勝手に置換しない。

## 課金制御と契約前確認

Workersはrequest/CPUのspending limitがあり、account全Workerを止め得る。DOにも別limitがあるがstored data等が残る。Cloud Runにも現在spend cap連携の公式案内がある。**通知だけのbudgetと、実際に停止するcapを区別**し、対象外のR2/DB/registry/network/backupを含む総額上限とはしない。[Workers](https://developers.cloudflare.com/workers/platform/pricing/)・[DO](https://developers.cloudflare.com/durable-objects/platform/pricing/)・[Cloud Run cap](https://docs.cloud.google.com/run/docs/configuring/billing-settings)・[Billing](https://docs.cloud.google.com/billing/docs/how-to/budgets)。停止時も永続データを破壊しない。

案Bは本体1台/有料optionなしを契約正本とし、管理APIでinstanceを自動増殖させない。CF Freeの上限拒否時は保存済みstateへ復帰し、勝手にPaidへ変更しない。VPC beta終了、R2枠不足、domain値上げ、確定総額1,000円超はレビューに戻す。全候補の追加CF有料化を同意済みとは扱わない。

確認必須：本人申込資格/card、通常更新/調整費/税/解約、在庫/地域/帯域、Ubuntu/Python固定版、VPC beta受入または所有zone、R2 billing有効化と共有残量、backup先と復旧鍵、単一host停止の許容時間、1GB/2GB実測、追加総額。契約/設定の承認は未取得のまま、今回申し込まない。

計算根拠：[S14_M1B_COST_MODEL.json](../benchmarks/S14_M1B_COST_MODEL.json)。値は公式単価と明示した仮定の計算で、実利用課金や将来料金の保証ではない。

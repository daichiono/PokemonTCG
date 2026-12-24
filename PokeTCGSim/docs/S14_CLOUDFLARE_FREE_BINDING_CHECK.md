# Cloudflare FreeとCloud Run bindingの読取確認

2026-12-24。資源作成・プラン変更・配備は行っていない。現在のFree契約は確認できたが、federated credentials bindingのFree資格は確定できなかった。Paid必須という証拠もない。配備は保留。

## 実際に確認したこと

- 既存アカウントのWorkersプラン画面でFree/$0/Current planを確認。Upgradeは操作していない。
- 既存WorkerのAdd binding一覧にFederated credentials/Cloud Runは見当たらず、Cancelで閉じた。bindingを登録していない。beta機能のUI非対応の可能性があり、一覧にないことを利用不可の根拠としない。
- 既存認証によるGET entitlementsは66件を返したが、当該機能の資格項目はなかった。Access汎用OIDC項目はWorkerからの外向き連携とは異なる。GET account-settingsのdefault_usage_model=standardも課金契約の証拠として扱わない。
- 最初のGETは認証10000。既存Wranglerの通常OAuth期限更新を同じgrantで行って再読取した。新規ログイン・権限付与・APIキー発行やAccess/IAMポリシー変更はしていない。アカウント識別子・資格情報・全entitlementsは公開しない。

[公式機能説明](https://developers.cloudflare.com/workers/configuration/federated-credentials/)と[Google Cloud接続](https://developers.cloudflare.com/workers/configuration/federated-credentials/google-cloud/)には構成例があるが、今回確認範囲にFree/Paidの明示はない。[料金表](https://developers.cloudflare.com/workers/platform/pricing/)のPaid最低$5から当該機能がPaid専用とは推定しない。

## 条件付き代替設計（未実装）

Free利用可能と確認できない場合、既存Access認証と専用quota gateを維持し、専用private gateway Workerの通常fetch/WebCryptoで短命OIDCを発行、Google STS/WIFから専用Invoker SAのID tokenへ交換し、IAM非公開Cloud Run東京を呼ぶ案がある。元の本人Access JWTは別途APIで検証する。公開JWKはWIFへ直接登録でき、Accessの公開範囲を広げる必要はない。[Googleの外部IdP要件](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-other-providers)、[Cloud Runサービス間認証](https://docs.cloud.google.com/run/docs/authenticating/service-to-service)。

この案は専用bindingを使わないが、新たな長期issuer署名鍵をWorker Secretで管理・更新する必要がある。Google SAのJSON鍵とは異なるものの、native bindingの秘密非露出性は得られない。標準JWT実装、固定issuer/audience/sub、有効期限、鍵rotation、Free CPU10ms適合、実IAM/再送/障害時の検証が必要。鍵・Secret・WIF・gatewayは一切作成していない。自動採用しない。

[既存費用モデル](../benchmarks/S14_M2_B_COST.json)は10戦/月・6000要求、既存CF0円込み202.98〜333.81円/月。代替案には追加通信等の計画余裕50円を仮置きし、**252.98〜383.81円/月**を目安とする。為替150円/USD・税10%感度、平均要求3秒等の旧仮定を引き継ぐ。50円は公式料金ではない。[IAM APIは無料](https://cloud.google.com/iam/pricing)だが、実通信/CPU/Free適合/保存量/実請求は未確認で、1000円の請求保証ではない。Paidへ変更すると既存モデルの無料枠なしケースは1158.81円/月となり目標超過するため変更せず停止する。

Cloud Runを匿名公開して共有secretだけで守る案は採用しない。Google IAMを維持する。次回はCloudflareによるプラン明示または別途承認された隔離登録試験で資格を確定する。サポート宛メッセージは送っていない。

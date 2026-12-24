# main統合前の整理と回帰確認

2026-12-24。ユーザーの明示承認により、codex/s11-self-playの承認済み成果をmainへ統合する。クラウド実装は次回へ延期。

## 整理内容

README三冊、HANDOVER、AGENTSの重複した時系列記述を [history](history/) へ退避し、現在の操作・制約・次回開始位置へ置換した。履歴本文は保持し、相対Markdownリンクを移動先へ合わせた。正式仕様・フェーズ報告・機械結果・保持ソース/zip・研究再現コードは削除していない。

追跡済みの不要ログは見つからなかった。今回だけの読取スクリプト、entitlements結果、一時ログ、互換性結果の計4ファイル/12,548bytesを.wrangler直下から個別削除した。DB、backup、junction、依存環境、既存認証、旧成果は触っていない。今後の生成ログは.gitignoreの*.logで除外する。テスト起動に必要な隔離DB・一時設定・回帰ログはGit対象外のまま保持する。

研究コードは保存物の再実行・指紋照合に利用されるため、到達不能と立証できないコードを削除しない。production runtimeは変更せず、E2E三件の固定Origin/URLだけをbaseURLへ追従させた。これによりテスト専用ポートを変更してもCSRF検証を維持できる。

## 回帰結果

- Simulator：438/438、222.535秒。Qt offscreen、既存Python/依存を使用。
- Node：31/31。型チェック、Lint、Dashboardビルド成功。既存bundleサイズ警告あり。
- Edge PC1440px/スマホ375px：Dashboard4/4、管理2/2、認証/PWA/Simulation6/6、計12/12。
- 旧Batch172＋比較6＋承認B2＝180DB、AI94ファイルをs13c_acceptanceの追加0戦照合で確認。Python交換schema/round-trip/hash互換成功。
- 3ef1aa4からSim/src、Dashboard/src、Shared、infra、scripts、package/lockfile、Wrangler設定に差分なし。正式AI/評価式/重み/効果/レシピ/認証・成績分離は維持。

最初のE2Eはユーザーディレクトリへの書込制限と起動競合で未完。設定/registry/DBをworkspaceへ隔離し、18888〜18890で既存Edgeを使って完走した。別ポートで固定Originが403を返すことを確認し、テストの設定追従で解消した。本番認証の緩和ではない。再生成スクリーンショットは既存版へ戻し、検証のための画像差分をcommitしない。

旧collection_support_acceptanceの全Dashboardディレクトリ指紋ガードはREADME変更も検出するため、今回の整理後はそのままでは拒否する。旧guardを変更せず、DB/AI照合はs13c_acceptanceと今回のruntime差分照合で実施。旧フェーズ再現は保持版を使う。

## 次回

[引継ぎ](../HANDOVER.md)からクラウド実装を再開。Free契約は確認済みだがCloud Run用binding資格は未確定。Paid変更、クラウド資源、課金、OS、本番設定、学習は実行しない。main統合は正式AI昇格や本番deployを含まない。CI定義は検証のみでdeploy stepはない。

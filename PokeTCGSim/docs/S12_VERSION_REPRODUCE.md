# S12版比較：追加0戦の再現・照合

日常の確認は `s12_version_verify.py --archive`。公開勝敗マスク6,912件から版別成績・4つの得点率差/勝率差区間・2つのC/F感度差区間を再計算し、凍結入力/ソースを検査する。DB、非公開リプレイ、元のAI設定ファイルを持っていなくても、この公開集計照合は実行できる。

ローカル正本を保持する環境では `s12_version_report.py` → `s12_version_verify.py` → `s12_version_document.py` の順で追加0戦の再集計を行う。完了済みの `s12_versions.py --run` や旧凍結auditは実行しない。旧revision4のreportを現revision5で再実行もしない。

## 実行用ソース・AI設定を復元する場合

1. 既存開発ブランチの該当commitから、元の作業コピーとは別の隔離checkoutを用意する。
2. `S12_VERSION_SOURCE_ARCHIVE.json` のzip SHAと各ファイルSHAを照合する。zipはworkspace相対パスで、絶対パスや `..` を拒否し、復元先が隔離checkout内にあることを確認する。
3. `reproduction/s12-version-frozen-sources.zip` の173ファイルをその隔離先だけへ復元する。既存ソースの混在改行を保持するため、通常checkoutの改行正規化後のbyte列を無条件に同一と扱わない。元の作業コピーや既存DBへ上書きしない。
4. zip内の `PokeTCGSim/data/ai_versions/` は既存のB/C/F設定3件だけ。新しい学習結果ではなく、比較時のBatch identityと値を照合したもの。内容は `S12_VERSION_AI_PROFILES.json` でも確認できる。所持情報・DB・隠れた対戦状態は含まない。
5. 凍結ソースを復元した環境で、正式AIの既定がAのまま、C/Fの元IDが有効、ルール指紋が計画と一致し、旧5版＋新2版がコンパイルできることを追加0戦で確認済み。

保存済み対戦の読取照合が必要なら、元の正本DBを保持しているローカル環境で行う。DBはGitへ含めていない。既存のdata junctionを再帰削除しない。

Fの200msは協調的な実時間停止なので、ソース/入力/seedが同じでも任意の負荷で全行動経路が一致する保証はない。公開マスクからの集計・区間再現と、新しい実行での経路再現を区別する。今回の使用済みseedを変更後AIの新しい独立評価へ流用せず、新規対戦は別途条件/予算を凍結する。

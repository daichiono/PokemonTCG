# PokeTCGSim

Windowsの既存環境ではルートの `PokeTCGSim-Start.cmd` から起動します。既存Python環境からは `python -m poketcgsim.cli --help` でコマンドを確認できます。Python 3.12以上、`PokeTCGSim[gui]` の依存が必要です。依存環境・ローカル保存先は削除しないでください。

- [保存版比較](docs/S13_A_VERSION_COMPARISON.md)・[比較分析](docs/S13_B_ANALYSIS.md)・[Dashboard連携](docs/S13_C_DASHBOARD.md)。
- [人間判断記録](docs/S14_A_HUMAN_RECORDS.md)・[行動後Coaching](docs/S14_B_COACHING.md)・[収集状況と保存案内](docs/S14_COLLECTION_SUPPORT.md)。模倣学習はデータ不足のため未実行です。
- [クラウド最小API](docs/S14_M2_A_MINIMAL_API.md)・[配備前検証](docs/S14_M2_A2_VALIDATION.md)・[上限制御](docs/S14_M2_B_PREPARATION.md)。クラウド未配備、次回再開予定。

既存環境で `python -m unittest discover -s PokeTCGSim/tests -v` を実行します。正式AI・評価式・重み・レシピは維持します。完了済み研究や学習を再実行しないでください。

[旧フェーズ別操作・検証履歴](../docs/history/SIM_README_HISTORY.md) / [最新引継ぎ](../HANDOVER.md)。

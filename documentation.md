# 利用と検証

[最短の演習](README.md) · [開始](docs/start.md) · [再開](docs/resume.md) · [審査](docs/review.md) · [分担](docs/team.md) · [障害対応](docs/incidents.md) · [出典](docs/provenance.md)

## 実行環境

- Python 3.11 以降。コアは標準ライブラリで動く。UTF-8 のテキストを使う。コマンド例は `python3 -IB`。Windows の Python ランチャーでは `py -3 -IB` に読み替え、選択されるバージョンを確認する。テストでは `-O` を付けない。
- 作業先はキットと別の未使用フォルダーか `.work/` の中。既存の台帳や出力は置き換えない。スペースのあるパスは引用符で囲む。リンクを介したパスを避ける。
- Git の事前点検だけは Git、シェルフックは POSIX シェル、[専用の計画検査](docs/pstack.md) だけは信頼できる Node.js 24 以降を使う。MCP サーバーは標準ライブラリで動く。[設定](docs/integrations.md) は選択式。

## 構成とデータの流れ

| 入口 | 責務 |
|---|---|
| [kit.py](kit.py) | コマンド引数、出力先、終了値。アカウント接続、モデル起動、承認なし |
| [desk.py](autodev/desk.py) | 作業票の固定、照合値、提出、独立点検、観測票と要約 |
| [team.py](autodev/team.py) | Fleet の初期化、同時割当の上限、作業木と候補の照合、検査器の明示実行 |
| [common.py](autodev/common.py) | コアと検査器の固定値、JSON とファイル検査、子プロセスに渡す環境の制限 |
| [Workcycle](tools/workcycle/README.md) | 作業票、成果、所見、技術判断、権限者の判断を分離した台帳 |
| [Fleet](tools/fleet/README.md) | 独立した作業先、依存、個別審査、統合候補の再検査 |
| [observations](adapters/observations/check.py) と [fleet-result](adapters/fleet-result/check.py) | 外部ファイルを開かず、固定した入力と提出物を照合する純粋な検査 |
| [MCP](tools/mcp.py) と [図書](autodev/reader.py) | 固定一覧と明示された要約だけを読む。作業 CLI を実行しない |

```mermaid
flowchart LR
    A[作業票と原資料] --> W[Workcycle で固定]
    B[計画と基準] --> F[Fleet で分担]
    F --> G[個別審査と全体再試験]
    G -->|試験済み候補| W
    W --> T[機械検査]
    T -->|合格| R[独立審査]
    T -->|未達| C[修正]
    R -->|差戻し| C
    C -->|同じ受入条件| T
    R -->|受理| P[本人判断待ち]
    P -.-> H[適用と発行は別工程]
```

作業先には `ledger/`、必要に応じて `contract/`、`fleet/`、演習用の `simulation/` ができる。既存の業務データを自動で収集しない。入れたファイルや所見をそのまま保持するため、実行前に個人情報と秘密を取り除く。コミットや外部共有には含めない。

## コマンド早見表

`ROOT` は作業先。`HASH` は [別控え](docs/resume.md)。全オプションは `python3 -IB kit.py COMMAND --help` で確認できる。

| コマンド | 動作 |
|---|---|
| `doctor` | 中核3ファイル、分担演習用の入力とスクリプト、検査器4種を照合 |
| `demo ROOT [--example data]` | 空の場所から合成入力で審査待ちまで実行 |
| `start ROOT --example NAME` | 演習の最初の状態を作る |
| `start ROOT --ticket FILE` | 根拠付き実作業票を固定 |
| `start ROOT --plan FILE --base DIR [--max-active 2]` | 分担計画を固定し、着手可能な割当を作成 |
| `status ROOT` | 受領した現状態を確認。別控えの照合は行わない |
| `resume ROOT --expect HASH` | 受領した作業を照合。作業の実行や初期化は行わない |
| `worksheet ROOT --expect HASH --out FILE` | 実作業の観測票を未記入で作成 |
| `submit ROOT --expect HASH --artifact FILE` | 指定成果の検査。作成者は `maker` または `shift` |
| `dispatch ROOT --expect HASH` | 依存を満たす担当へ空き枠を割当 |
| `validate ROOT --expect HASH --job ID --trust SHA --out DIR` | 基準で確認した検査器を一時コピーで実行。統合試験では `--candidate ID` を使う |
| `submit ROOT --expect HASH --candidate ID` | 未適用で再試験済みの最新候補を全体票へ提出 |
| `form ROOT --expect HASH --out FILE` | 今回の根拠付き審査票を発行 |
| `review ROOT --expect HASH --actor audit --verdict return --note FILE` | 独立点検を記録。全件合格なら `accept` を指定 |
| `export ROOT --expect HASH --out FILE` | 外部向けに絞った要約と、そのバイト列の SHA-256 を出力 |

終了値0はコマンド成功で、承認や配布を意味しない。終了値1は差戻し、停止、検査不合格。JSON を読み、進んだ履歴を失わない。終了値2は入力、照合、実行の拒否。中断や競合の後は現在の状態を調べ、同じ更新を二重に行わない。

## 検査する

```sh
python3 -IB tools/check_sources.py
python3 -IB kit.py doctor
python3 -IB tests/run.py
python3 -IB tests/compat.py
```

`tests/run.py` は別の作業場所から実際の CLI を使う。単独作業、意味の誤りと差戻し、対象のすり替え、再開、統合後の失敗、MCP、Git フックの一時リポジトリ、設定、pstack を外した起動を確認する。`tests/compat.py` は元の7系統をそのまま実行する。リンク機能やファイル名の衝突検査には Linux の通常のローカルファイルシステムが適する。外部パッケージの導入はない。

別控えが古い場合、未提出の tree を変えた場合、他の担当が正しく進めた場合でも値は変わり得る。一つの書込主体と合意した保管先を使う。検査と書込みの間を含め、複数プロセスをまたぐ全操作を一つのトランザクションにはしていない。記録は署名機能を持たず、同じ権限で全ファイルと別控えを置き換えられる相手に対する防護は提供しない。

## 検証した範囲

2026年12月16日、Linux x86_64 上で確認。件数は同じ試験の別環境での実行を重ねて数えていない。

| 検査 | 結果 |
|---|---|
| Python 3.12.14 と 3.13.5 | それぞれ統合31件と互換7系統に合格。日本語と空白を含む場所、キット外からの実行、pstack を除いた起動も確認 |
| Workcycle 2.0.1 | 標準20シナリオ、根拠付き審査の拒否21件、2表の照合、採用と撤回の演習 |
| Fleet | 12条件の演習で CLI を72回呼出し。単独成功・合成失敗と対照、ローカル検査器50件、回帰99件、移送25件を確認 |
| 製品別の合成例 | 4系統50事例の観測欄150個を一つずつ変更し、各変更で動作条件が不合格になることを確認 |
| MCP | Python SDK 1.29.0 から標準入出力で接続。図書7件、有効な知見4件、既定の要約なし、範囲外の拒否。要約の交換と改変は別に検査 |
| Codex CLI 0.172.0-alpha.2 | 一時設定だけで厳格な設定検査、MCP の既定無効、7スキルと再開フックの検出を確認。5役は TOML と構成項目を検査 |
| Git 2.56.1 | 一時リポジトリでステージ済みの疑似秘密と禁止パスを拒否。ステージ内容と作業ファイルが異なる対照も確認 |
| pstack-for-codex | 固定版62点の一致、Node.js 24.22.3 による専用書式の正例と負例、改変と誤った信頼値の拒否 |

実案件の権限付与、5役の自動起動、常駐監視、実サービスへの書込みは試験していない。Windows、macOS、Python 3.11 は今回の実行環境外。例ごとの製品実機の制約は [事例](docs/examples.md) を参照する。

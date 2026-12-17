# 出典、版と統合判断

製品の履歴と検証用入力は各保管先に残した。ここでは共通の道具、再現可能な合成例、選択理由を管理する。[固定値一覧](../sources.lock.json) は出典アーカイブ6件と同梱原本65ファイルの SHA-256 を持つ。

## 元の課題と採用した方法

| 系統と確認版 | 実際に役立った点 | 統合先 | 分離したもの |
|---|---|---|---|
| [LoadLens の固定版](https://github.com/HirotakaOKA/LoadLens/tree/95c045dd56d533efa456c16de668221cce56eca3) | 影響する表示先を列挙し、対象・入力・候補・選択の時系列を照合。作業中の計画と確定知見を分離 | [選択と確定](../examples/loadlens/contract.json)、[影響表](../templates/plan.md)、[知見](../knowledge/catalog.json) | OS 観測、本番データ、製品固有の判定器と外部ロール集 |
| AZURE RELAY 第6版、発行元 Git `111e0b6c7a2f1c4dac120e5c4f5806cf0e04ce1a` | 同じ HTML を異なる画面、描画、保存条件で比較。読取専用照会、Git 事前点検、判定票の分離 | [表示の事例](../examples/azure-relay/contract.json)、[MCP](../tools/mcp.py)、[Hook](../hooks/pre-commit) | [ゲーム本体](https://github.com/HirotakaOKA/AzureRelay)、配信先、採取した画面、発行設定 |
| agent-acceptance 調査キット、Workcycle 2.0.1 単体 | 先に要件と比較を固定。引継ぎ時に根拠、不足、再調査の上限を確認 | [調査手順](research.md)、[調査票](../templates/research.md)、[共通 CLI](../tools/workcycle/README.md) | 個別研究の原票、審査履歴、局所的な回数設定 |
| AFTER BLUE 0.6-s3 PlaySource、Workshop、Fleet CLI | 担当を分離し、依存解除後に全体制約を再計測。ホスト側で測れる範囲と実機を区別 | [Fleet](../tools/fleet/README.md)、[結合時の負例](../tools/fleet/test/joint.py)、[再開票](../templates/handoff.md) | [ゲームと再開資料](https://github.com/HirotakaOKA/AfterBlue)、実機を要する判定、未取得の s4 |
| Prompt Shelf 1.2.0 配布資料、[製品版 Git 1.2.1](https://github.com/HirotakaOKA/PromptShelf/tree/63caf4dd2a5fe9e5e2d75f67ee93a61eb4d823f1) | フォーカス直前の対象と版の確認、送信を伴わない失敗、旧バックアップの再取込、分岐確認 | [下書きと復元](../examples/prompt-shelf/contract.json)、[実画面のスキル](../.agents/skills/adk-ui-check/SKILL.md) | 製品、素材、バックアップ、ユーザーの履歴 |
| [pstack-for-codex 0.5.0](https://github.com/Aqua-123/pstack-for-codex/tree/8d21ce03235e59f4cd3b7f3c5ea1bec11c16c96a) | 作業前の影響調査、失敗を先に観測する方法、利用者の入口からの検証 | [任意の参照・点検メモ・計画検査](pstack.md) | 上流のフック、設定、インストール、監視、外部処理 |

## 具体的に照合した箇所

- LoadLens は `codex/loadlens-workcycle-history-20261214` の [AGENTS](https://github.com/HirotakaOKA/LoadLens/blob/95c045dd56d533efa456c16de668221cce56eca3/AGENTS.md)、`memory/README.md`、`manage-long-running-work`、`manage-agent-memory`、`orchestrate-subagents` と [loadlens@2](https://github.com/HirotakaOKA/LoadLens/tree/95c045dd56d533efa456c16de668221cce56eca3/tools/loadlens-review) を照合した。[PRODUCT-02 の負例](https://github.com/HirotakaOKA/LoadLens/blob/95c045dd56d533efa456c16de668221cce56eca3/Test/reproduction/PRODUCT-02/controls.py) は同じ木の別コミット、欠けた画面条件、Enter 前の確定、違う UTC 値を区別する。
- AZURE RELAY は `bridge/adapter` の `relay@2`、`tools/mcp.mjs`、`.githooks/pre-commit`、`knowledge.md` と `plan/reflections.md` を比較した。固定の問い合わせ、失敗時の対照、版をまたぐ証跡の分離を採用。MCP と Git Hook は用途に合わせて新たに実装した。
- 調査キットは `START.md`、`AGENTS.md`、`research/` と `sustained-research` の手順を参照。調査終了と検収承認を分け、未解決の範囲を書き残す。
- AFTER BLUE は Workshop の `.agents/skills/parallel-work`、`Workflow/Workcycle`、`Fleet` と単体 Fleet を照合。既存の台帳を新しい書式へ変換せず、基準、計画、実行 ID、各審査と候補の最終証跡を関連付ける。
- Prompt Shelf は配布資料の `dev/spec-1.2.0`、`dev/adapter` の `chrome-mv3@1`、`dev/checkpoints/120-rework*.md`、`tests/boundaries.py`、`tests/portable.py`、`dev/handoff.md` が基準。114件合格後も添付と版の交換、118件合格後も表示・会話 ID・画像タイトル変更を独立点検が発見した。改訂後の121件と区別し、試験数だけで判断しない。Git の main は製品用の版なので、この記録をそこに帰属させない。

## 重複と互換

Workcycle の `cycle.py` は単体、LoadLens、Prompt Shelf 1.2.0、AFTER BLUE Workshop の4か所で同一。SHA-256 は `c23c7d992ea3b225566047df53b866bb6e8d7c19dece3023b71af0c1ce238ae2`。単体から50ファイルを保持した。Fleet は Workshop と単体の15ファイルが同一で、`flow.py` の SHA-256 は `7a641f37c071fa3f19d694875991d1342911a25ff253f94b1f7e1c4e63126dd3`。計画形式は `fleet/1`。両方とも原本のコマンドを残し、追加の検査と接続は外付けにした。

```sh
python3 -IB tools/check_sources.py
python3 -IB adapters/pstack.py verify
```

手元に原本がある場合、`tools/check_sources.py` に `--workcycle DIR`、`--fleet DIR`、`--pstack DIR`、`--archives DIR` を必要な範囲で指定できる。原本を実行しない。`--pstack` は選択した62点の内容と Git blob を比較する。取得元リポジトリの HEAD は別に `git rev-parse HEAD` で照合する。固定値は同じファイルを確認するためのもの。配布物の署名や権利の証明は行わない。

## 旧記録を読む試験

2026年12月16日、Linux の一時領域で元の記録を複製または指定の手順で復元し、同梱の `tools/workcycle/cycle.py` で照合した。結果は記録形式と整合性の確認に限る。製品の動作や権限者の受入を再認定しない。

| 対象 | 方法 | 確認できた範囲 |
|---|---|---|
| LoadLens | [元の復元手順](https://github.com/HirotakaOKA/LoadLens/blob/95c045dd56d533efa456c16de668221cce56eca3/Test/reproduction/PRODUCT-02/README.md) の `replay.py` と `controls.py`。同一ツリーの別コミットは一時リポジトリ内で作成 | 作業票2件、10イベント、10オブジェクト。16件を予定どおり拒否し、保存された対照結果と一致 |
| Prompt Shelf 1.2.0 | 配布資料の `dev/ledger` を複製し `check --expect` と各記録の `resume` | 3記録、20イベント。前後で全29ファイルの内容が一致 |
| AFTER BLUE s3 | Workshop の `Workflow/Ledger` を複製し同じ読取手順を適用 | 7記録、31イベント。前後で全52ファイルの内容が一致 |

Prompt Shelf と AFTER BLUE は保存元の履歴末尾を移送先で照合した。外部署名の検査はしていない。旧台帳や試行別の記録は本リポジトリには含めない。

## 取扱い

各私有プロジェクトの共通キット部分には公開再配布のための包括的な許諾を確認していない。公開設定はこのリポジトリの閲覧範囲を定めるもの。本体や元の製品に一括でオープンソースライセンスを設定するものではない。LoadLens の VoltAgent 由来の役割ファイルや外部デザイン資産は転記せず、5役の設定をこのキット向けに新規作成した。pstack 由来の部分は [MIT](../third_party/pstack/LICENSE) と [NOTICE](../third_party/pstack/NOTICE) を保持する。

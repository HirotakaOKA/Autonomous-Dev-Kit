# 新しく始める

このキットでは、一つの作業フォルダーに対象を一つ固定する。短い確認はコマンドを直接使い、再開や点検が必要な仕事だけを台帳に残す。コマンドはすべてキット直下から行う。

## 作業を決める

1. 利用者が実際に使う入口と、終わったと判断できる変化を一文で書く。編集対象、基準版、戻し先、使わない資料、期限と試行回数を決める。
2. [計画票](../templates/plan.md) に、受入条件、原資料、正例、誤判定を起こす負例、実機が必要な箇所を残す。共有項目は全利用先の影響を調べる。
3. 書き手、独立点検者、最終判断者を決める。一人なら検査と引継ぎまで進め、独立点検は未実施として残す。
4. `python3 -IB kit.py doctor` を実行する。機密のない必要最小限の UTF-8 ファイルを使う。元データと作業先を分け、リンクを含めない。

## 演習を手で進める

```sh
python3 -IB kit.py start ../weekly --example data
python3 -IB kit.py submit ../weekly --expect FIRST --artifact tools/workcycle/examples/table/initial.json
python3 -IB kit.py submit ../weekly --expect SECOND --actor shift --artifact tools/workcycle/examples/table/checked.json
python3 -IB kit.py form ../weekly --expect THIRD --out ../findings.json
```

`FIRST`、`SECOND`、`THIRD` は直前の結果を確認して別に保管した `checkpoint` 全64桁。1回目は意図的な差戻しで終了値1。`SECOND` では `stage=rework`、`THIRD` では `stage=review` になる。作成者は `maker`、交代作業者は `shift`。書換えのたびに控えを更新する。[審査手順](review.md) で成果と原資料を確認する。

## 実作業の入口

```sh
python3 -IB kit.py start ../desk --ticket ../case/ticket.json
python3 -IB kit.py submit ../desk --expect SAVED --artifact ../case/report.json
```

`--ticket` は `live`。機械判定中も外部には接続しない。原資料と作業票はロック時の内容を台帳が保管する。元ファイルの修正はその台帳に反映されない。条件や対象を変えるときは新しい票を起こす。

| 形式 | 出発点 | 提出する内容 |
|---|---|---|
| `totals@1` | [集計例](../tools/workcycle/examples/table/ticket.json) に `"review": "anchored/1"` を追加 | 区と利用者数の2列 CSV。空欄を欠測とし、`observed`、`missing`、`sum`、`mean` を JSON で報告。全欠測の平均は null |
| `brief@2` | [案内文](../tools/workcycle/examples/scope/ticket.json) | 原資料2件、番号付きの条文、出典記号で終わる箇条書き3件を含む UTF-8 文書 |
| `observations@1` | [画面検査の例](../examples/prompt-shelf/ticket.json) | [観測票と今回の控え](examples.md) を一つの JSON で提出 |
| `fleet-result@1` | [並列計画](team.md) | `--plan` と `--base` から自動作成。再試験済みの最新候補番号だけを指定 |

票の `id` は案件内で一意にする。`target.name` と `target.revision` に対象と実際の版、`inputs` に票からの相対ファイル名、`criteria` に検査項目ごとの条件を書く。`limit` は初回の後に許す差戻し回数で0〜2。元例を複製してから直す。実作業用の票はすべて `review=anchored/1` が必要。新しい検査器の試行は [独立した Workcycle](../tools/workcycle/ADAPTER.md) で行う。

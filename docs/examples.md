# 仕事に合わせた使い方

例はそれぞれ未使用の出力先で動かす。ゲームや拡張機能、本物のバックアップ、観測対象の PC は不要。`demo` は条件判定と引継ぎの演習で、実製品を起動しない。

## 四つの事例

```sh
python3 -IB kit.py demo ../chart --example loadlens
python3 -IB kit.py demo ../city --example azure-relay
python3 -IB kit.py demo ../crossing --example after-blue
python3 -IB kit.py demo ../draft --example prompt-shelf
```

| 例 | 確かめること | 失敗対照と実環境で残る確認 |
|---|---|---|
| [LoadLens](../examples/loadlens/contract.json) | 欠測と0、選択、画面の確認、Enter、確定。取消では確定0回 | Enter より先の確定、違う時刻を拒否。実画面ではチャートと詳細表示の時刻、確定通知の順、別画面への影響を照合 |
| [AZURE RELAY](../examples/azure-relay/contract.json) | 縦・横、操作領域、反射設定、保存失敗、描画の退避、外部要求0件 | 43 px、保存拒否後の誤った再読込を検出。実端末での指の届きやすさ、視認性、描画負荷を分けて確認 |
| [AFTER BLUE](../examples/after-blue/contract.json) | 往復、単独と合成の寸法、未実施の UE と RTX の区別 | 2,100 mm の合成を通してしまう例を検出。実際の合成試験は [Fleet の例](team.md)。UE、実機、ゲームの検収は別工程 |
| [Prompt Shelf](../examples/prompt-shelf/contract.json) | 下書きへ追記する直前の添付・タブ・版の再確認、送信0、壊れた取込、再取込、分岐保存 | 添付の入替後に書き込む例を検出。別の空プロファイルで旧データの互換、取消、添付、分岐、再取込後の件数を再確認 |

負例を手で試すには [観測例](../examples/prompt-shelf/observations.json) を別ファイルに複製して `attachmentSwap` の `appends` を1にする。`start ../wrong --example prompt-shelf` の後、`submit ../wrong --expect SAVED --artifact ../changed.json` で差戻しを確認する。元の例はそのまま残す。

## 観測結果を自分の仕事に合わせる

`observations@1` は測定済みの値を照合する。テストを実行した証明や、入力内容の真偽は別途確認する。期待値を観測結果に複写して提出しない。

1. [例のフォルダー](../examples/loadlens) を別の空の場所へ複製する。`ticket.json` で版と案件名を変える。`candidate.json` には候補識別子、成果物の SHA-256、必要な前提だけを書く。秘密や生のログを置かない。
2. `contract.json` を事例 ID → 観測欄 → 規則の順で定める。`["eq", 値]` は JSON の型、配列の並びも一致させる。`["min", 数]` と `["max", 数]` は境界を含む。各事例を一度ずつ記録し、空欄、余分な欄、重複を認めない。事例は1〜128件。コードや式は実行しない。
3. 下の手順で固定し、空の観測票を新しく作る。`SAVED` は `start` の結果を照合して保存した64桁の `checkpoint`。`target`、`candidate` と `contract` は固定済みの対象と各ファイルの改行を含む SHA-256。値の欄はすべて null で始まる。
4. 許可された環境で今回の候補を測り、各 `values` に実際の観測結果を記入する。[観測票の構造](../examples/loadlens/observations.json) と採取時の版を確認し、最上位の `"draft": true` を項目ごと削除してから提出する。下書きのままでは受け付けない。再試行では新しい控えから別の票を作る。

```sh
python3 -IB kit.py start ../desk --ticket ../case/ticket.json
python3 -IB kit.py worksheet ../desk --expect SAVED --out ../submission.json
# ここで計測、記入、版の確認、draft 項目の削除を行う
python3 -IB kit.py submit ../desk --expect SAVED --artifact ../submission.json
```

照合値は別試行の誤用を減らす。古い値を人が再記入する行為を機械だけで識別できない。採取ログ、試験者、日時、候補の実体と同じ版かを [独立点検](review.md) で見る。

## ゲーム以外の例

- **週次集計**　[開始手順](start.md) で欠測を0とした平均3を拒否し、平均4を受理する。実務では表の単位、重複、母集団の範囲も別に検査する。
- **案内文の改稿**　[原文との照合](review.md) で引用の形が正しくても、臨時休業の範囲が広すぎる誤りを見つける。採用判断は現行版に限る。
- **倉庫の出庫案**　[ラベル紙の照合](../tools/workcycle/examples/label-pick/README.md) で期限順、保留、版と必要数を照合する。実際の出庫や注文は行わない。
- **調査と改善**　[調査手順](research.md) で誤判定から検査器の候補を作り、初見、通常、例外を同じ条件で比べる。新しい資料を取得できなければ未達を残す。
- **中断からの復帰**　[引継ぎ票](../templates/handoff.md) で現物と報告を分ける。`resume` が別案件の控えを拒否することを確かめる。

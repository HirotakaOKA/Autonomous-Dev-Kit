# 独立レビュー

機械検査が通った時点で `review` になる。点検者は作成に参加していない人か、作成から分離された別の担当にする。作成者しかいない間は試験結果と未確認の項目を残す。名前の使い分けだけで独立性を作らない。

## 誤りを見つける演習

```sh
python3 -IB kit.py demo ../notice --example brief
python3 -IB kit.py form ../notice --expect SAVED --out ../notice-review.json
python3 -IB tools/workcycle/cycle.py --root ../notice/ledger show passage ticket
python3 -IB tools/workcycle/cycle.py --root ../notice/ledger show passage input:A
python3 -IB tools/workcycle/cycle.py --root ../notice/ledger show passage input:B
python3 -IB tools/workcycle/cycle.py --root ../notice/ledger show passage artifact
```

`SAVED` は最初の出力で照合した `checkpoint`。同じ版の資料を読む。案内文は3つの箇条書きと参照記号がそろっている。ところが物理行3の「両回廊とも」は、資料 B の物理行3「西回廊の営業時間は通常どおり」と矛盾する。条番号は2でもファイルの行番号は3になる。

票の `checks` の各項目を記入する。`form` は書式を照合し、`evidence` はこの例なら次のように記す。引用は同じ物理行内の原文を抜く。

```json
{
  "ok": false,
  "reason": "閉鎖は東回廊だけ。西まで閉鎖する記述を訂正する。",
  "artifact": {"line": 3, "quote": "両回廊とも"},
  "sources": [{"input": "B", "line": 3, "quote": "西回廊の営業時間は通常どおり"}]
}
```

全項目で真偽、理由と根拠を埋め、最初の `order`、`run`、`artifact`、`inputs`、`target` を維持する。`sources` は1〜32件。成果に必要な項目が存在しない不合格に限り、成果側を `{"line":0,"quote":""}` として欠落を説明できる。

```sh
python3 -IB kit.py review ../notice --expect SAVED --actor audit --verdict return --note ../notice-review.json
python3 -IB kit.py submit ../notice --expect RETURNED --actor shift --artifact tools/workcycle/examples/scope/revised.md
python3 -IB kit.py form ../notice --expect REVISED --out ../notice-review-2.json
```

差戻しは終了値1。`RETURNED` と `REVISED` は各時点で保存した新しい照合値。再提出後は前の審査票を使えない。点検者は新しい票で全条件を見直す。全件が真のときだけ `--verdict accept` を記録できる。`approval` は本人の判断待ち。キットは判断者の承認を自動入力しない。

## 製品や分担作業の場合

- 操作前、入力確定、表示、保持、再開までを同じ候補でたどる。無効な操作が記録や周辺機能に触れないことも見る。
- 変更しなかった利用先にも根拠を付ける。スナップショットの一致と、表示が読めることや利用者が迷わないことを分ける。
- 各担当の審査票、候補のハッシュ、全体試験、未適用であることを確認する。検査器の作者がその結果だけで独立審査を済ませない。
- 判定に影響する未実施は保留とし、次の担当、必要な環境、再現手順と残るリスクを渡す。

詳細は [根拠付きの元形式](../tools/workcycle/SCOPE.md) と [演習の検査コード](../tests/test_cycle.py) にある。

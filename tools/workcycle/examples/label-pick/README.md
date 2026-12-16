# ラベル紙の出庫を照合する演習

1件の依頼に対して、何を何巻、どのロットから出庫するかを確認する。全データは架空。注文や出庫は行わない。必要なものは Python 3 と同梱の Workcycle。登録する2ファイルは `adapter/manifest.json` と `adapter/check.py`。展開したキットの直下で操作する。

## 判定すること

- `order.csv` は注文番号、版、出荷日、必要な残存日数、品番、巻数。同一注文では出荷日と残存日数を統一する。同じ品番は1行だけ。
- `stock.csv` は品番、ロット、使用期限、状態、巻数。`OK` の在庫だけを対象にし、`HOLD` を除く。使用期限と出荷日の暦日差が必要日数と等しければ使用可能。
- 照合対象のCSVは注文番号、版、品番、ロット、巻数。在庫・指示とも品番とロットの組は重複不可。品番単位で、期限が早い順、同日はロット名のASCII昇順で必要数まで割り当てる。CSVの行順は問わない。
- 各CSVの列順は見本どおり。日付は YYYY-MM-DD。識別子は大文字英数で始まる40文字以内の大文字英数、ハイフン、アンダースコア。数量は1から99999999までの整数、残存日数は0も可。数値の先頭ゼロや小数には対応しない。
- `ticket.json` に出庫対象と5件の合格条件、`plan.md` に手計算と期待結果を置いた。コードは入力と処理規則を参照する。条件文の自然言語を解釈しない。別の依頼で使うなら、新規の票ID、対象、入力、条件、手算の対照を一緒に点検する。処理規則を変える場合はコード点検とアダプターの改版が必要。

## 空の台帳に導入する

キットの直下から実行する。`practice` は未使用のパスにする。最初に検査コード全体を読み、固定した入力だけを使って期待どおりの基準を判定するかを確認する。

```sh
python3 -IB cycle.py --root ../practice init packing --mode exercise --workers maker --reviewers audit --owners lead
python3 -IB cycle.py --root ../practice status
python3 -IB cycle.py inspect examples/label-pick/adapter
```

status の events は0。配布時の digest は `4e8b8f4872b9038ca7054b7805fca6d69490509f65becd58681f558f942df754`。inspect の digest と一致し、点検済みの場合のみ次へ進む。不一致なら中断して差分を照合する。

```sh
python3 -IB cycle.py --root ../practice register examples/label-pick/adapter --trust 4e8b8f4872b9038ca7054b7805fca6d69490509f65becd58681f558f942df754 --actor maker
python3 -IB cycle.py --root ../practice lock examples/label-pick/ticket.json --actor maker
python3 -IB cycle.py --root ../practice resume expo418
```

次の各 HEAD1、HEAD2、HEAD3 は、直前の resume が出した対象固有の head 全64桁に1回ずつ置き換える。最初の2回の run は意図した終了値1。各回ごとに stage と subject.report.checks を確かめて進む。エラーで出力が欠けた場合は進めない。

```sh
python3 -IB cycle.py --root ../practice run expo418 --actor maker --on HEAD1 --artifact examples/label-pick/rejected-v1.csv
python3 -IB cycle.py --root ../practice resume expo418
python3 -IB cycle.py --root ../practice run expo418 --actor maker --on HEAD2 --artifact examples/label-pick/rejected-v2.csv
python3 -IB cycle.py --root ../practice resume expo418
python3 -IB cycle.py --root ../practice run expo418 --actor maker --on HEAD3 --artifact examples/label-pick/corrected.csv
python3 -IB cycle.py --root ../practice check
```

初回は形式のみ合格、再作業1は期限順だけ不合格、再作業2は全条件に合格。最後は終了0で review に進み、check は consistent が true で events は5。ここで止める。実在庫の有無、作業日の移動、物理的な品質、他の出庫者による変更は検査できない。

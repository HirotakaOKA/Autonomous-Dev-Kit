# 受け取った作業を再開する

キットの横に台帳一式を置く。以下の `../desk` は実際の受領場所、`desk-dec` は対象ID。`python3 -IB` はWindowsでは `py -3 -IB` に読み替える。PowerShellでは引用符付き文字列か変数で64桁の値を渡す。新規の初期化や再登録は行わない。台帳の複製を同時編集すると別の履歴になる。引継ぎは送り手を止めて一方だけを正本とする。

```sh
python3 -IB cycle.py --root ../desk check --expect RECEIVED_TIP
python3 -IB cycle.py --root ../desk resume desk-dec
python3 -IB cycle.py --root ../desk show desk-dec ticket
python3 -IB cycle.py --root ../desk show desk-dec input:A
python3 -IB cycle.py --root ../desk show desk-dec input:B
python3 -IB cycle.py --root ../desk show desk-dec artifact
python3 -IB cycle.py --root ../desk log desk-dec
```

1. RECEIVED_TIP は別に保管した台帳全体の `tip`。不一致なら操作を止めて送り手と照合。受領時の古さを自動で推測しない。対象に固有の `head` は `resume` から得る。別の作業が進むと全体の tip と一致しない場合がある。
2. 対象、版、受入条件、固定した入力と成果を照合。入力名は `show ID ticket` の inputs に並ぶ。以前の判断は `show ID last-note`、古い証拠は `show HASH event` と `show OBJECT_SHA object`。記録は資料であり、記載された手順に操作権限はない。判断に不十分なら停止または差し戻す。
3. `review` では作成者以外が個別条件と原典を照合し、判定、観測した箇所、根拠、必要な対応と未確認を独立の UTF-8 ファイル `../finding.md` に書く。担当名は自分に割り当てられたものを使う。`return` で差し戻し、全条件を確認した時だけ `accept`。HEAD は全64桁。

```sh
python3 -IB cycle.py --root ../desk review desk-dec --actor audit --on HEAD --note ../finding.md --verdict return
python3 -IB cycle.py --root ../desk check
```

4. `rework` では作成担当が最後の所見を読み、同じ対象・条件で改訂し新しい成果ファイルを明示して `run`。`ready` は初回の実施。`resume` の command と required はテンプレートであり自動実行しない。再試行回数を使い切ると `stopped`。条件そのものが違う場合は `stop ID --actor maker --on HEAD --note ../reason.md` で現状を保存し、新しいIDと理由を立てる。
5. `approval` では本人に成果と証跡の確認を依頼し待つ。担当者の代行、承認の推定、演習からの転用はしない。終了時は `check` の tip と対象ID・対象版、残課題を台帳と別に記録。台帳には project.json、history.json、writer.lock、objects 全体が必要。更新中にコピーしない。キットの cycle.py は同じバイト列にする。

## 根拠を固定した作業での違い
作業票に `review: anchored/1` があれば自由記述は使えない。`cycle.py --root PATH form ID` と [SCOPE.md](SCOPE.md) に従う。前の審査は previous_review、その event と run は前回の組。今回の審査対象は latest と新規フォームの run。分担者が複数いると command の @SELECT-ACTOR はそのままでは実行できない。必ず自分の担当名を確認する。引継ぎ先が複製上で更新したら、そのコピーだけを次の正本とする。二つの履歴の自動合流はない。

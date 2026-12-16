# 独自の検査を追加する

例として同梱の `templates/adapter/`、`templates/ticket.json`、`templates/fields.txt` を新しいフォルダーにコピーする。CLI は元のまま別の場所から使える。1つの検査器は `manifest.json` と `check.py` の2ファイル。検査器の版は正の整数。変更時は新しい版にする。既存の版は再登録できない。

## 契約
- マニフェストの format は `workcycle.adapter/1`。name は半角英字で始まり、英数字・ハイフン・下線で64字まで。checks は重複なし、1〜64個の ID。description にどこまで確認するかを書く。ID の文字規則は作業票・担当名・入力名にも共通。
- 作業票には id、title、target（name と revision）、adapter（`name@1` 等）、limit（再作業0〜2回）、inputs（入力名から作業票相対のファイル名へ）、criteria（checks 全IDから事前合格条件へ）。余分な項目は不可。ファイル名は / 区切り。絶対パス、親への移動、リンクは禁止。入力は1〜32個。CLI が内容を保存するので、後で元ファイルを編集しても照合に使うのは固定した版。個人情報や秘密を入れない。
- `check.py` は単一の信頼済み Python 3 プログラム。`-I -B -X utf8`、空の一時フォルダー、制限した環境変数、15秒。追加パッケージ不要で、標準入力の UTF-8 JSON 一つを読み、標準出力には結果の JSON 一つだけを返す。実行前にコードを自分で点検する。このプロセス分離に通信やファイルアクセスを禁じる機能はない。出所不明のコードや文書内の命令を実行しない。
- 要求は `format=workcycle.request/1` と `binding`（64桁）、`adapter`（固定した name@版）、`target`、`criteria`、`inputs`（名前から UTF-8 全文へ）、`artifact`（UTF-8 全文）。各資料・成果は8MiB以下、NUL なし。入力パス、作業台帳、過去のPASSは渡さない。作業固有の版や対象が成果に含まれるときは必ず照合する。
- 返却例の HASH をそのまま使わず、必ず受領した binding を返す。

```json
{"format":"workcycle.result/1","binding":"HASH","checks":[{"id":"required","ok":true,"detail":"観測した結果、まだ人が見る点"}]}
```

全チェック各1件。ok は真偽値、detail は空でない2400字以内。余分なフィールドなし、UTF-8で128KiB未満。検査失敗はプロセス正常終了かつ ok=false。結果欠損、時間超過、間違った binding、実行異常なども `run` では失敗1回に数える。`compare` では比較が不成立になる。ハッシュは内容を照合する仕組み。真偽、著者、検査品質を証明しない。

## 追加して動かす

空の作業領域を使い、以下をキット直下で実行。アダプター制作者は自身の題材に応じて template の文字列、検査と入力を置き換える。`DIGEST` は inspect の digest、`HEAD` は対象ごとに直前の head を確認し全文を使う。例は同梱の「月次報告の目次」。欠落のある `bad.txt` を自分で作り、`good.txt` には fields.txt の全項目を列挙する。

```sh
python3 -IB cycle.py --root ../sandbox init rehearsal --mode exercise --workers maker --reviewers audit --owners lead
python3 -IB cycle.py inspect templates/adapter
python3 -IB cycle.py --root ../sandbox register templates/adapter --trust DIGEST --actor maker
python3 -IB cycle.py --root ../sandbox lock templates/ticket.json --actor maker
python3 -IB cycle.py --root ../sandbox run monthly --on HEAD --actor maker --artifact ../bad.txt
python3 -IB cycle.py --root ../sandbox resume monthly
python3 -IB cycle.py --root ../sandbox run monthly --on NEW_HEAD --actor maker --artifact ../good.txt
python3 -IB cycle.py --root ../sandbox check
```

期待は初回の終了値1で rework、訂正後0で review。条件を複数にする場合は checks と criteria のキーを合わせる。判定は独立レビューに送る。コアや他のアダプターを編集しない。

## 2系の追加点
作業票の省略可能な項目 `review` は、指定するなら `"anchored/1"`。コアがレビューの受理前と履歴の再生時に確認する。検査器にはこの指定や過去の履歴を渡さない。入出力の形式は1系のまま。JSONの同名キーは不可。

### 新しい例　締日をまたぐ伝票
`examples/balance` で架空の出庫依頼と確定明細を照合する。締日の3月14日を含み、翌日を除く。P01の36から7と5を引いて24。0件のP02と未出庫のP03も報告する。明細ID重複・不明伝票・負数は不合格。対象日の妥当性や業務の実在は判定できない。

```sh
python3 -IB cycle.py inspect adapters/balance-1
python3 -IB cycle.py --root ../book init dispatch --workers maker,shift --reviewers audit --owners lead
python3 -IB cycle.py --root ../book register adapters/balance-1 --actor maker --trust 36f794ab365cb76182d87fba581e9a4d1057cdcf2ef8e018b2932d6e4ba35952
python3 -IB cycle.py --root ../book lock examples/balance/ticket.json --actor maker
python3 -IB cycle.py --root ../book run supply --actor maker --on HEAD --artifact examples/balance/initial.json
python3 -IB cycle.py --root ../book resume supply
python3 -IB cycle.py --root ../book run supply --actor shift --on REWORK_HEAD --artifact examples/balance/checked.json
python3 -IB cycle.py --root ../book form supply
```

検査器を読んで信頼できることを確認してから登録。HEAD は lock の head、REWORK_HEAD は不合格後の新しい head。初稿には翌日の6個を引く誤りを入れたため終了値1、改訂は0で審査待ち。外付け検査の追加時はこの2ファイルの構成、雛形、境界の正負例を使い、前後でコアのファイル内容が一致することを確認する。

# Fleet　隔離した並列作業を検査して候補にまとめる

Python 3.10 以降の標準ライブラリで動く。検証環境は Linux x86_64、Python 3.12。`sample` 内の計算例単体の下限と、CLI の下限を区別する。スタンドアロン版では展開後の `Fleet` に移って以下を行う。`flow.py` の機能はファイルの分担管理と判定票の照合まで。外部アカウント、Git、常駐プロセス、ゲーム、AI サービスは不要。

## 最初の試運転

新規のフォルダー名を指定する。各レポートの判定値と再試験の状態を読む。

```sh
python3 -IB test/guard.py ../first-pair
python3 -IB test/joint.py . ../first-joint
```

- [計算例](sample/README.md) は CLI を実際に呼ぶ。二つのプロセスに左右の集計を任せ、両方が着手した後で後半を書き、両方の審査が終わると合計係が動ける。途中の差し戻しと復帰も試す。`../first-pair/report.json` の `ok=true`、`retest.state=tested`、`verified.applied=false` を確認。模擬の審査を実際の承認に使わない。
- 統合だけで落ちる例では別々のファイルにある床と梁を動かす。元の空き 2,700 mm、最低 2,200 mm。単独はともに 2,400 mm で通る。合成後は 2,100 mm で `failed`。この候補の復元を拒否し、元の 2,700 mm を別の場所に戻す。梁の下がり幅を 150 mm に抑えた組合せは 2,250 mm で `tested`。`../first-joint/report.json` の `conflict` と `control` を比較する。

追加の回帰試験は以下。ファイル名、ハードリンク、タイムアウト、停止、古い控え、二重実行などを含む。`test/adapter.py` の引数だけは既存の空の親フォルダー。他は未作成の出力先。`test/adapter.py` の検査に Python の assert を使うので `-O` は付けない。

```sh
mkdir ../local-trial
python3 -IB test/adapter.py ../local-trial
python3 -IB test/regression.py flow.py ../cli-trial
python3 -IB test/bundle.py . ../handoff-trial
```

adapter の結果は試行ごとの `summary.json` にある。regression は模擬証跡で CLI を検査し、`results.json` に書き出す。

## 自分の仕事に置き換える

[小さい計画](sample/plan.json)と[基準側の検査器](sample/base/Check.py)を別の場所にコピーし、次を変える。`base` に置くのは必要なファイルだけ。認証情報、キャッシュ、Git 管理情報、リンクを混ぜない。変更先を相対パスで列挙する。末尾 `/` の範囲だけが配下を含む。削除や改名は対象外。実データ例の版を保持したまま、新しい計画を起こす。

| 項目 | 分け方 |
|---|---|
| name、root、validator | 識別子、`fingerprint` の sha、基準内の検査器。root はパスと生バイトの一覧を正規化した SHA-256。Git のコミットとは異なる |
| id、owner、reviewer | 各対象、作成者、点検者。計画内の作成側と審査側は別人にする |
| needs | 必須の先行作業。検収済みになるまで着手できない。配列順と依存順で組み立てる |
| write、deliver | 担当が書ける領域と必須の成果。検査器、ほかの担当と重ねない。別名や親子関係にも注意 |
| intent、accept、final | 目的、個別の検収条件、統合時の共有制約。final には単独で見えない上限と負例を含める |

```sh
python3 -IB flow.py fingerprint sample/base
python3 -IB flow.py init ../desk --base sample/base --plan sample/plan.json
python3 -IB flow.py status ../desk
python3 -IB flow.py dispatch ../desk
```

`status` は着手可能な群を `ready`、順序を `order` に返す。循環・未定義依存、同じ領域、自己点検、異なる基準を拒否。同じ作成者の二重着手は避ける。`dispatch` は基準から一件ずつ別の `tree` を作り、既に受理された依存先の変更だけを重ねる。先行しない枝は入れない。`packets` 内の `instruction` が作業票、`tree` が書込場所、`token` が割当票の SHA。`where ../desk JOB` で tree と token を再取得できる。作業票は tree と同階層の `ticket.json`。基準 SHA と依存を反映した入力 SHA は両方確認する。

### 実行経路と境界

調整者が各票を対応する担当者または利用可能なサブエージェントの起動・連絡機能に渡す。雛形は「JOB、owner、ticket.json の場所、tree、作業用 scratch、token、編集禁止箇所、完了条件、停止時の連絡先」。この CLI からモデルは起動しない。作業票に書かれた文字列をコマンドに展開しない。例の `writer.py` だけはテスト中に固定されたローカル処理として呼ぶ。

以下は一担当のコマンド順。大文字の値は実際の応答で置換し、`"$TOKEN"` は `dispatch` で渡された値を使う。`--on` は claim で必須。任意になっている呼出しにも必ず渡す運用にする。`seal` の返す検査要求の token と取り違えない。`--expect` はセッション全体の最新 tip を照合する。別の枝で進んだときは `status` と変更理由を確認してから控えを更新する。

```sh
python3 -IB flow.py claim ../desk JOB --actor OWNER --on "$TOKEN"
python3 -IB flow.py progress ../desk JOB --actor OWNER --on "$TOKEN" --note "確認した入力・変更と残り"
python3 -IB flow.py pause ../desk JOB --actor OWNER --on "$TOKEN" --note "停止原因・保管先・次の操作"
python3 -IB flow.py resume ../desk JOB --actor OWNER --on "$TOKEN" --note "原因を解消し入力を照合"
python3 -IB flow.py seal ../desk JOB --actor OWNER --on "$TOKEN"
python3 -IB adapter/local.py "$REQUEST" ../check-JOB --trust "$VALIDATOR_SHA"
python3 -IB flow.py collect ../desk JOB --actor OWNER --on "$TOKEN" --proof ../check-JOB
python3 -IB flow.py review ../desk JOB --actor REVIEWER --on "$TOKEN" --form ../independent-JOB.json
```

1. 受領者が票を確認してから claim し、編集は許可されたファイルだけ。試験途中の出力は `tree` の隣の `scratch` へ。中断する場合だけ pause と resume を使う。停止時は症状、再現入力、未実施、再開条件を記録する。
2. `seal` が変更を固定する。`REQUEST` はその返り値の request。`VALIDATOR_SHA` は内容を確認した基準検査器の別控え。応答内の trust と照合する。`adapter/local.py` は Python 検査器を隔離コピーで実行し、標準出力・標準エラーとチェック結果を新規フォルダーに残す。検査結果、終了値、結合値を確認する。呼出しの成功だけで作業を通さない。
3. `collect` が `review` を返したら、別担当に form と凍結した成果、入力、試験出力を渡す。form を別名で複製し、全条件の notes に 12 文字以上で根拠を記し、verdict を `accept` 又は `return` にする。元票は編集しない。review は担当・結合値・受入範囲を再検査する。受理後に再度 dispatch する。
4. `failed` または `returned` は該当作業の依存解除を止める。`retry ../desk JOB --actor OWNER --on "$TOKEN" --note "原因と修正方針"` で別の作業場所に前稿を持ち越す。`--clean` は依存までの状態から再開する。前稿の票は使わない。初回を含む上限は3回。統合時だけ落ちた場合は、検査環境の異常なら同一入力で新候補を作る。変更が必要なら失敗候補を保持したまま別の計画で修正を分担する。

### 全体の再試験と復元

```sh
python3 -IB flow.py candidate ../desk
python3 -IB adapter/local.py "$FINAL_REQUEST" ../full-check --trust "$VALIDATOR_SHA"
python3 -IB flow.py retest ../desk c1 --proof ../full-check
python3 -IB flow.py verify ../desk --expect "$TIP"
python3 -IB flow.py restore ../desk c1
python3 -IB flow.py restore ../desk
```

`candidate` は審査済みの差分を再照合し、新しい検査用コピーを作る。`FINAL_REQUEST` はその request。`c1` は返された id、`TIP` は再試験後の別控え。`verify` は失敗を含む履歴の整合性を確認する。採用可否は検査結果の `state` を読む。`restore` は試験済み候補または元の基準の別コピーを作り、履歴を一件進める。枝は削除しない。`integrate` は常に拒否。承認、既存ブランチや共有先への反映、配布は実装していない。

再開は `verify --expect`、`status`、`where` の順。別の作業場所への受渡しは [bundle](adapter/BUNDLE.md) を参照。履歴を自分で書き直さない。対応する基準、ツール、SHA の別控えを保管する。

## 信頼の範囲

担当名は協力者間の役割。認証機能と署名はない。ファイルの隔離は誤編集と混入の検出に使う。悪意あるコードを OS から隔離する機能はない。同じ権限を持つ全員が履歴も別控えも編集できる条件では真正性を保証できない。検査器とアダプターの内容を確認できない場合は実行を止める。検査器にネットワークやユーザー情報を与える必要はない。

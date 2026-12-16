# 分担から統合候補まで

## 試す

```sh
python3 -IB kit.py demo ../pair --example team
python3 -IB tools/fleet/test/joint.py tools/fleet ../clearance
```

[集計演習](../tools/fleet/sample/README.md) では二つのローカルプロセスが左列を5、右列を7と集計する。右の初稿は `+7`。数値は通るが、余計な記号があるため模擬レビューで差し戻す。両方が受理された後に合計係が12を提出する。`candidate c1` の最終検査が `tested`、作業票は `review` で止まる。

次の例では床と梁を別の担当が変更する。最小の空きは2,200 mm、元は2,700 mm。片方だけならそれぞれ2,400 mm で通る。両方を重ねると2,100 mm で失敗する。片方の変更を抑えた対照は2,250 mm で通る。ファイルが別でも全体の制約を再検査する理由がここにある。

## 役割と予算

| 責任 | 可能な作業 | ここで止める |
|---|---|---|
| 主担当・調整者 | 依頼、計画、上限と進行を管理。台帳への書込みを直列化 | 対象不一致、予算切れ、権限不足、本人の判断待ち |
| `adk-planner` | 渡された資料から1案と矛盾点の再点検1回 | 計画を返したら終了 |
| `adk-worker` | 1担当の tree で許可された成果を変更。初回と差戻し2回まで | 検査器変更、他領域の変更、独立審査が必要 |
| `adk-reviewer` | 渡された固定版を1巡し、原文と成果を照合 | 自己審査、未提示の原資料、別の版 |
| `adk-integrator` | 許可された検査用コピーで1候補1回の全体検査 | 再設計、適用、発行 |
| `adk-researcher` | 提示された資料を使い、1仮説、原資料3点、反例1件を調べる | 出所や権限が不明、新しい調査が必要 |

開始前に [割当票](../templates/assignment.md) で時間、担当、編集先、必要な正例・負例を明示する。`start --max-active` は1〜8件、既定3件。割当中、作業中、中断中、検査中、審査待ちを消費中と数える。`dispatch` は固定上限を超えられない。直接の Fleet コマンドはこの追加上限を知らないので、枠を確認してから `retry` し、再度 `status` で確認する。

統合キットは過去の割当も数える。元 CLI で一時的に上限を超えると、現在の件数が戻ってもその実行を受理しない。履歴は保護し、上限に沿う計画で新しい実行を始める。

モデル起動は別の操作で、明示的に依頼されたときだけ利用可能な役割と権限で行う。`adk-*` は [設定例](integrations.md)。モデルの同時利用枠、時間、費用の強制制御はホスト側で行う。利用できない場合は一人ずつ担当し、独立点検を待つ。

## 自分の案件へ

1. [計画例](../tools/fleet/sample/plan.json) を別の場所へ複製する。基準ディレクトリには必要なファイルと点検済みの検査器だけを置く。Git 管理情報やリンクを含めない。`name`、`validator`、`jobs`、`final` を定める。`write` は編集可能な相対パス、`deliver` は必須成果。範囲は互いに重ねない。
2. `owner` と `reviewer` は別の担当群にする。`maker`、`shift`、`audit`、`lead` は全体票専用。`needs` は先行の受理が必要な仕事だけに絞る。`final` に共有する予算や境界を含める。
3. 検査器を読んで SHA-256 を別に控える。`fingerprint` の `sha` を `plan.json` の `root` に記入する。これは Git のコミットと異なる。実案件を始める前の練習では代わりに `start ../desk --example team --max-active 2` を使える。

```sh
python3 -IB tools/fleet/flow.py fingerprint ../base
python3 -IB kit.py start ../desk --plan ../plan.json --base ../base --max-active 2
python3 -IB tools/fleet/flow.py status ../desk/fleet
python3 -IB tools/fleet/flow.py where ../desk/fleet JOB
```

`start` は上限内で着手可能な最初の割当を作成する。`where` の tree と割当 token、隣の ticket.json を渡す。書込みは調整者が実際の担当者から報告を受けて記録する。次の大文字の語は当該応答と別控えに置き換える。`TIP1` などは各コマンド実行前の Fleet の最新 tip。`MARK1` などは各時点の `kit.py status` を確認して保存した checkpoint。

```sh
python3 -IB tools/fleet/flow.py claim ../desk/fleet JOB --actor OWNER --on TOKEN --expect TIP1
# 担当者が許可された tree を編集し、完了を報告する
python3 -IB tools/fleet/flow.py seal ../desk/fleet JOB --actor OWNER --on TOKEN --expect TIP2
python3 -IB kit.py status ../desk
python3 -IB kit.py validate ../desk --job JOB --trust VALIDATOR_SHA --expect MARK1 --out ../proof-JOB
python3 -IB tools/fleet/flow.py collect ../desk/fleet JOB --actor OWNER --on TOKEN --proof ../proof-JOB --expect TIP3
# 点検者が返された form を別名に複製し、各 notes と verdict を記す
python3 -IB tools/fleet/flow.py review ../desk/fleet JOB --actor REVIEWER --on TOKEN --form ../review-JOB.json --expect TIP4
python3 -IB kit.py status ../desk
python3 -IB kit.py dispatch ../desk --expect MARK2
```

`validate` は点検済み Python 検査器を一時コピーで実行する。`--seconds` は1〜300秒、既定60秒。OS レベルの隔離は提供しない。`passed=false` の証跡も保持して `collect` する。`failed` と `returned` は先行条件を満たさない。点検者は各 `notes` に12文字以上で根拠を記し、`verdict` を `accept` または `return` とする。詳しい中断と再試行は [元の Fleet](../tools/fleet/README.md) を参照する。

## 全体を検査して引き渡す

```sh
python3 -IB tools/fleet/flow.py candidate ../desk/fleet --expect TIP5
python3 -IB kit.py status ../desk
python3 -IB kit.py validate ../desk --candidate c1 --trust VALIDATOR_SHA --expect MARK3 --out ../full-c1
python3 -IB tools/fleet/flow.py retest ../desk/fleet c1 --proof ../full-c1 --expect TIP6
python3 -IB tools/fleet/flow.py verify ../desk/fleet --expect TIP7
python3 -IB kit.py status ../desk
python3 -IB kit.py submit ../desk --candidate c1 --expect MARK4
```

`c1` は返された最新の候補番号に置き換える。全担当の受理、候補の再検査、試験記録と審査の一致、未適用を確認してから全体票へ提出する。提出後はその Fleet を固定する。`restore` も履歴を進めるため、必要なら提出前に済ませる。全体票の [独立点検](review.md) を終えても自動マージや発行はない。

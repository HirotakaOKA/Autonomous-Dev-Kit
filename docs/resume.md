# 中断と引継ぎ

## 止める前

1. 新しい変更を止める。進行中の担当は、自分の実行状態と保管場所を報告する。Fleet の `running` は必要なら `pause` し、作業中の tree を残す。Workcycle の `stop` はその票を終了する命令なので、一時停止には使わない。
2. `python3 -IB kit.py status ../desk` で現在の対象と状態を確認する。期待どおりの更新だけが進んだことを照合し、`checkpoint` を別に保管する。`rework` や `stopped` なら終了値1でも JSON が返る。
3. [引継ぎ票](../templates/handoff.md) に基準、試行、未検収、未実施、次の操作、残り予算を記す。書込者が止まってから作業フォルダー全体と対応版のキットを保管する。未提出ファイル、作業メモ、外部試験記録は個別に指紋を取り、保管先を記す。

## 戻るとき

```sh
python3 -IB kit.py doctor
python3 -IB kit.py resume ../desk --expect SAVED_CHECKPOINT
```

`SAVED_CHECKPOINT` は引継ぎ先で別に受け取った64桁。`status` の現在値をその場で貼り付けると、古い複製や別案件の検出には使えない。値がないときは読取と原本の所在確認までにとどめ、証跡の事後作成をしない。

| 値 | 何を表すか | どこで使うか |
|---|---|---|
| `checkpoint` | 作業領域の識別子、作業票、履歴、必要なら Fleet と未固定の作業木を含む要約の SHA-256 | `kit.py ... --expect` |
| `snapshot.tip` | Workcycle 台帳全体の末尾 | `cycle.py --root ... check --expect` |
| `snapshot.head` | 現在の作業票の末尾 | `cycle.py` の `--on` |
| `snapshot.fleet.tip` | 分担セッションの履歴末尾 | `flow.py ... --expect` |
| 担当別の `token` | その割当と入力 | `flow.py claim ... --on` など |

同じ作業の完全なコピーなら、置いた場所が変わっても照合できる。書込先は一つに決める。複製を同時更新しない。照合は署名や本人認証を行わず、同じ権限で書き換えられる控えを保護できない。未提出の外部ファイルや scratch の文書は保護対象外。

## 次の担当

- `ready` と `rework` は作成者。最後の所見と残り回数を調べる。Fleet があれば [担当状態](team.md) を先に確かめる。
- `review` は別の点検者。対象版に対して新しい票を作る。前回の票を再利用しない。
- `approval` は権限者の判断待ち。`approved` は決定済み。`integrated` は台帳での統合記録。`rehearsed` は演習記録。どれも実際の配布や Git 反映を証明しない。
- `stopped` は停止済み。旧票は保ち、原因を解消して新しい票を起こす。不一致のときは [障害対応](incidents.md) を先に読む。

旧 Workcycle 単独の仕事は [元の手順](../tools/workcycle/HANDOFF.md) で扱う。Fleet 単体の移送は [bundle](../tools/fleet/adapter/BUNDLE.md) で行う。どちらの記録もそのまま `kit.py` 用に変換しない。

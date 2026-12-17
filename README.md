# Autonomous Dev Kit

長い仕事を中断しても、**どの版から何を作り、どこまで確かめたか**を引き継ぐためのローカルキットです。作業票と成果を Workcycle 2.0.1 で固定し、分担する場合は Fleet で編集先を分け、統合後の試験結果を同じ作業票へ戻します。

## 最初の3分

Windows の Codex を使う場合は、[PowerShell から始める導入手順](docs/windows-codex.md)を参照してください。

必要なのは Python 3.11 以降です。キット直下で実行します。パッケージ導入、モデル起動、アカウント接続は不要です。

```sh
python3 -IB kit.py doctor
python3 -IB kit.py demo ../first-run
python3 -IB kit.py status ../first-run
```

`../first-run` は未作成か空にします。架空の4行の表に、8、欠測、0、4があります。最初の報告は欠測をゼロとして数え、検査で差し戻されます。修正後は観測3、欠測1、合計12、平均4です。`stage=review`、`attempt=2` が独立点検の開始点です。

出力先頭の `checkpoint` 64桁を作業フォルダーとは別に保管します。次に再開するときは `CHECKPOINT` をその値に置き換えます。

```sh
python3 -IB kit.py resume ../first-run --expect CHECKPOINT
python3 -IB kit.py form ../first-run --expect CHECKPOINT --out ../first-review.json
```

生成した票は空の審査票です。原資料と成果を別の担当が照合するまで、承認は進みません。[独立審査の例](docs/review.md) では、機械検査が通った案内文から誤りを探します。

## 何をしたいですか

| やりたいこと | 入口 | 例 |
|---|---|---|
| 一人で始める | [準備と作業票](docs/start.md) | CSV 集計、文書、任意の観測条件 |
| 中断から戻る | [再開と引継ぎ](docs/resume.md) | 版、担当、作業中の木、別控えの照合 |
| 複数人やエージェントで進める | [分担と全体検査](docs/team.md) | 左右の集計を別々に実行し、合計係が再計算 |
| 画面や製品を点検する | [4製品と非ゲームの事例](docs/examples.md) | 選択と確定、描画、衝突、誤挿入 |
| 問題を切り分ける | [障害対応](docs/incidents.md) | 古い証跡、誤った再開先、統合時だけの不整合 |
| 研究を続け、知見を手入れする | [調査と採否](docs/research.md) | 比較、保留、採用、撤回、廃止 |
| Codex と組み合わせる | [Skills、MCP、役割、Hook](docs/integrations.md) | 明示呼出し、読取専用の図書、再開の案内 |
| pstack を必要な範囲で使う | [固定版と使い方](docs/pstack.md) | 59資料、工程別の参照、任意の計画検査 |

## 公開版への反映

このリポジトリは非公開の正本です。配布時は [公開リリース運用](docs/public-release.md) に従い、公開可能なものだけを別リポジトリへ切り出します。

## どこまで自動か

**自動**　入力と候補の固定、検査、差戻し回数、依存、版の照合。`kit.py` は自動で採用、Git 更新、外部送信を行いません。

**演習**　`demo` と `start --example` はすべて合成入力です。`demo --example team` では実際に二つの Python プロセスを並行実行し、担当者による判断を模擬します。4製品のサンプルは判定規則の演習です。

**担当者が行うこと**　対象の選定、権限と予算の設定、実アプリの計測、意味上の判断、独立レビュー、本人の承認。モデルや外部サービスを呼ぶ場合も別の明示的な操作が要ります。

[利用文書とテスト](documentation.md) · [出典、版、ライセンス、比較表](docs/provenance.md) · [要求](prompt.md) · [実装方針](implement.md) · [計画](plans.md) · [AGENTS.md](AGENTS.md)

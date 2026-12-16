# Codex と組み合わせる

キットの基本機能は `kit.py` で完結する。下記は利用する機能だけを選ぶための設定例。実行するコードとパスを確認し、既存の設定を保つ。アカウントや組織の設定を自動変更しない。

## プロジェクトのスキル

[リポジトリ内のスキル](../.agents/skills) は各 `agents/openai.yaml` に `allow_implicit_invocation: false` を指定した。対応環境で明示的に呼び出す。[Codex のスキル仕様](https://developers.openai.com/codex/skills)

| 呼出し | 依頼例 |
|---|---|
| `$adk-cycle` | 別控えと対象版を照合し、今から再開できる工程を一つ示してください。 |
| `$adk-review` | 同じ候補と入力の根拠を条件ごとに照合し、未達と差戻し理由を挙げてください。 |
| `$adk-fleet` | 依存関係と書込先を確認し、最大2件で作業を分けてください。 |
| `$adk-research` | 反例を一つ決め、資料3件までで仮説を比較してください。 |
| `$adk-knowledge` | 同じ失敗を扱う知見があるか調べ、再利用と廃止の候補を示してください。 |
| `$adk-ui-check` | 画面からの操作と、直前に対象が変わった場合の対照を確認してください。 |
| `$adk-pstack` | 固定版を照合し、今の作業票に合う観点を二つ選んでください。 |

スキルを読み込めない環境では各 `SKILL.md` を手順書として読む。相対参照はキットの構成に依存しているので、個別フォルダーだけを移動する場合は参照先を見直す。

## サブエージェント

[5役の TOML](../.codex/agents) をプロジェクト用に用意した。計画・調査・独立点検は渡された資料を読む役割でシェルを無効化し、作成・統合確認は親の許可範囲でローカル試験を扱う。全役で apps、plugins、memories、追加権限の要求を無効にしている。モデルは固定しない。

[Codex の役割定義](https://developers.openai.com/codex/subagents) に従い、親側の許可設定、MCP、サンドボックスの範囲を別に確認する。役割ファイルだけでは OS のアクセス制御にならない。読める資料を絞った作業場所で使う。実行する環境にカスタムロールや委任機能がない場合は、[担当別の手順](team.md) を人が受け持つ。

[設定例](../config/codex.example.toml) の `[agents]` は同時に開く子スレッドを3件に制限する例で、明示的な委任依頼を前提とする。Fleet の上限、API の費用や時間制限とは別に扱う。既存の上限を引き上げず、案件で許可された小さい方を使う。役割を利用可能にする操作と、担当を起動する操作を分ける。

## 読取専用 MCP

[サーバー](../tools/mcp.py) は標準入出力だけを使用する。起動時に [固定の図書と知見](../autodev/reader.py) を読み込み、以降の要求からファイルを開かない。任意のパス、URL、コード、コマンド、台帳更新のツールは提供しない。

```sh
python3 -IB tools/configure.py mcp
```

標準出力に現在の Python とキットの絶対パスを使った TOML が表示される。自動保存はしない。使う場合は、信頼済みプロジェクトの `.codex/config.toml` に必要な項目だけを手動で統合する。同名の表を重複させない。コード、許可するツールと表示先を確認した後、選んだサーバーだけを `enabled = true` にし、対応環境で `codex mcp list` と実際のツール一覧を確認する。停止時はそのサーバーを無効にし、新しいセッションで切断を確認する。[Codex の MCP 設定](https://developers.openai.com/codex/mcp)

| ツール | 入力例 | 出力 |
|---|---|---|
| `catalog` | `{}` | 手順書 ID と有効な知見の一覧 |
| `guide` | `{"id":"resume"}` | 指定した日本語手順書だけ |
| `lesson` | `{"id":"draft-identity"}` | 知見の条件、検査、限界。旧 ID は移行先を含む |
| `summary` | `{}` | 既定は `{"available":false}`。明示した場合だけ凍結済み要約 |

作業の要約が必要な場合のみ `python3 -IB kit.py export ../desk --expect SAVED --out ../summary.json` で新規作成する。内容を確認し、起動引数の末尾に `"--summary", "/absolute/summary.json", "--sha256", "EXPORTED_SHA256"` を追加する。`EXPORTED_SHA256` は書き出したファイルの SHA-256。作業の checkpoint と混同しない。要約は工程、モード、件数、試行、照合値だけ。人名、パス、作業本文、成果、未加工ログは含まない。要約は自動更新せず、交換時は再作成と再起動が必要。

通信は UTF-8 で1行1オブジェクト、要求は改行を含め最大64 KiB。`initialize`、`notifications/initialized`、`tools/list`、`tools/call` の順で扱う。[MCP 初期化](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle) と [ツール仕様](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) に沿った小さな実装。ホスト側のモデルへ伝わる情報を事前に確認する。

## Git と Codex の Hook

| 項目 | Git の pre-commit | Codex の SessionStart |
|---|---|---|
| 時点 | Git がコミットを作る前 | セッション再開または文脈圧縮時 |
| 入力 | インデックス上の変更済みパスと対象 blob | 標準入力のイベント種別と開始理由 |
| 処理 | 危険なファイル名、秘密らしい文字列、8 MiB 超、リンク等を警告してコミットを止める | 一定の短い照合案内を返すだけ |
| 変更 | 書換えやステージ操作なし | 会話、指示、環境変数を転記せず、承認や実行を行わない |

**Git**　Git 作業場所で `python3 -IB /absolute/kit/hooks/check_index.py` を実行すればフックを登録せずに点検できる。POSIX 版の [pre-commit](../hooks/pre-commit) を使う場合は既存フックとの重複を確認して必要な処理を組み合わせる。別プロジェクトの hooksPath を一括置換しない。対象は新規・変更分で、過去の履歴や未追跡ファイルの全数監査ではない。誤検知と見逃しがあるため目視も併用する。

**Codex**　`python3 -IB tools/configure.py hook` は POSIX シェル向けの絶対パスで [設定見本](../config/hooks.example.json) を出力する。利用する場合だけ信頼済みプロジェクトの `.codex/hooks.json` へ必要部分を統合する。既存の TOML、プラグイン、ほかの階層との重複に注意する。設定を外すときは追加した項目だけを戻す。[Codex のフック仕様](https://developers.openai.com/codex/hooks)

このリポジトリには有効な `.codex/config.toml`、`.codex/hooks.json`、Git のフック登録処理を含めていない。

# Windows 11 の Codex に Autonomous Dev Kit を導入

まず **Windows ネイティブの PowerShell でキットだけを検証**し、その後 Codex で同じフォルダーを開きます。最初は MCP、Hook、サブエージェントを有効にしません。基本機能に WSL、pip、API キーは不要です。

## 1. 用意するもの

- Windows 版 [ChatGPT デスクトップアプリ](https://learn.chatgpt.com/docs/app) の Codex。インストール後、ChatGPT アカウントでサインインします。すでに Codex CLI がある場合は、同じフォルダーで `codex` を起動しても構いません。
- Git for Windows と Python 3.11 以降。PowerShell で `git --version`、`py -3 --version` を確認します。`py` がなく `python --version` が動くなら、以下の `py -3` を `python` に置き換えます。
- 書き込みできるローカルフォルダー。会社の端末では管理ポリシーを優先します。サンドボックスを無効にする必要はありません。

## 2. 取得と動作確認

PowerShell で以下を実行します。非公開の場合は、閲覧権限のある GitHub アカウントで Git Credential Manager 等を使って認証します。トークンを URL や手順書に書かないでください。既に clone 済みなら、そのフォルダーで検証に進みます。

```powershell
git clone https://github.com/HirotakaOKA/Autonomous-Dev-Kit.git
Set-Location .\Autonomous-Dev-Kit
git rev-parse HEAD
py -3 -IB kit.py doctor
```

`doctor` が `Workcycle 2.0.1` と `fleet/1` を表示し、終了コードが 0 なら次に進みます。失敗したコマンドがあればそこで止めます。次の演習の作業先はキット内の Git 対象外フォルダーです。以前の結果がある場合は、別の新しい名前に置き換えてください。

```powershell
New-Item -ItemType Directory -Path .\.work -Force | Out-Null
py -3 -IB kit.py demo .\.work\windows-first-run
py -3 -IB kit.py status .\.work\windows-first-run
```

合成データの結果は、観測3件、欠測1件、合計12、平均4。`status` では `stage: review`、`attempt: 2` が目印です。人による承認はまだ行われていません。再開に使う `checkpoint` は作業フォルダーとは別に控えます。既存の台帳を削除したり初期化したりせず、[再開手順](resume.md)で照合します。

## 3. Codex で使う

1. デスクトップアプリの **Codex** を開き、clone した `Autonomous-Dev-Kit` フォルダーをローカルの作業先に指定します。親フォルダーや Cloud ではなく、`AGENTS.md` が直下にあるフォルダーです。
2. `AGENTS.md` と使用する `.agents/skills/` を確認してから、次の依頼を送ります。スキルが表示されない環境では、依頼中の `$adk-cycle` を「`.agents/skills/adk-cycle/SKILL.md`」に置き換えます。

   > $adk-cycle を使い、Windows の PowerShell で `py -3 -IB kit.py status .\.work\windows-first-run` を実行してください。工程・試行回数と、次に人が確認すべき点を答えてください。ファイルの変更、承認、push、サブエージェントの起動はしないでください。

3. 手元の `status` と Codex の結果が一致すれば導入完了です。別案件で使うときは、先にその案件の `AGENTS.md` や権限と整合させます。既存プロジェクトの設定をキットの設定で一括上書きしないでください。

## 4. 必要に応じて追加する設定

| 機能 | Windows での導入方法 |
| --- | --- |
| スキル | リポジトリ内の `.agents/skills/` を使い、必要なものだけ明示的に呼びます。 |
| MCP | `py -3 -IB tools/configure.py mcp` で、この Windows 環境の Python とキットへの絶対パスが入った TOML を出力します。出力だけで設定は変わりません。信頼済みプロジェクトの `.codex/config.toml` に `[mcp_servers.autodev]` を手動で統合し、同名の表が重複していないことを確認します。内容確認後にだけ `enabled = true` にし、新しいセッションで `catalog` を試します。CLI があれば同じ作業先で `codex mcp list` も確認します。 |
| サブエージェント | 対応するクライアントで `.codex/agents/` の5役を選んで使います。最初はロールを指定して1件だけ明示的に委任します。既存の上限と既定権限は引き上げません。 |
| Git の事前点検 | 対象 Git リポジトリのルートで `py -3 -IB "<キットの絶対パス>\hooks\check_index.py"` を必要なときに手動実行します。ステージ済み変更の点検であり、履歴全体の監査ではありません。既存の Git フックを置き換えません。 |
| Codex Hook | 同梱の `tools/configure.py hook` は POSIX 用です。Windows ネイティブではその構成を登録せず、必要なら WSL 側で改めてパスと実行環境を確認します。 |

MCP を外すときは `enabled = false` に戻し、新規セッションでツールが出ないことを確認します。詳しくは [統合設定](integrations.md) と [OpenAI の Windows サンドボックスガイド](https://learn.chatgpt.com/docs/windows/windows-sandbox) を参照してください。

## うまくいかないとき

- **Codex からだけ Python が見つからない**：Codex のローカル実行環境で `Get-Command py, python -ErrorAction SilentlyContinue` を確認します。アプリを再起動してから再確認します。PowerShell と WSL のコマンドやパスを混ぜないでください。
- **書き込みが拒否される**：作業先が開いたローカルプロジェクト内の `.work\` か確認します。権限を広げる前に、組織が許可した場所へ移してやり直します。
- **スキルや役割が見えない**：一階層上を開いていないか確認し、新規セッションを作ります。未対応なら同梱ファイルを手順書として読めば、基本の Workcycle 操作は使えます。
- **更新する**：進行中の台帳に新旧のキットを混ぜず、手元の変更と checkpoint を先に保存します。更新後は `doctor` と新規作業先の `demo` をやり直します。

検証範囲：この手順の Python コマンドと演習は Linux でも同じ引数で試験できます。Windows 実機上の Codex UI、Windows サンドボックス、MCP の接続は本手順の作成時点では実機未検証です。

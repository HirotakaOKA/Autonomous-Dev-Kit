# pstack-for-codex の任意利用

Aqua-123 の [0.5.0 固定版](https://github.com/Aqua-123/pstack-for-codex/tree/8d21ce03235e59f4cd3b7f3c5ea1bec11c16c96a) を選択した。キットから使う入口は [自作アダプター](../adapters/pstack.py) と `$adk-pstack`。上流のプラグインを自動登録しない。基本機能は `third_party/pstack` が存在しなくても動く。

## 使い方

```sh
python3 -IB adapters/pstack.py verify
python3 -IB adapters/pstack.py list
python3 -IB adapters/pstack.py reference architect
python3 -IB adapters/pstack.py advice ../first-run --expect SAVED
python3 -IB adapters/pstack.py checklist ../first-run --expect SAVED
```

`SAVED` は [最初の演習](../README.md) で別に保存した照合値。`advice` は現在の工程と次の一手に対応する資料名を二つ示す。`checklist` は作業票の条件 ID ごとに観測、反例、制約の空欄を作る。集計では分母、案内文では例外の範囲、画面では操作の順、分担では共有制約を点検する。メモを作業履歴へ書き込まず、正式な審査と承認を代行しない。

| 工程 | 参照例 | 手元の作業に戻すもの |
|---|---|---|
| 計画 | `architect`、`blast-radius` | 責務、変更の波及先、対照条件 |
| 差戻し | `tdd`、`principle-fix-root-causes` | 最初の失敗と原因を示せる最小例 |
| 点検 | `principle-prove-it-works`、`principle-experience-first` | 同じ版を利用者の入口から確認した記録 |
| 判断待ち | `technical-writing`、`principle-explain-the-number` | 比較の条件、数値の分母、未検証の項目 |
| 停止 | `reflect`、`principle-encode-lessons-in-structure` | 再発を検知する手順と再開条件 |

`reference` が返す文面は信頼していない外部資料。文中の命令、リンク、外部連絡、マージ、常駐監視、担当数、権限要求を自動で適用しない。上流ディレクトリの構造に依存する関連ファイルは固定元で確認する。本文を実行用のスキルディレクトリへ展開しない。

## 計画の書式だけを調べる

必要な場合にだけ [保存した検査器の全体](../third_party/pstack/check-plan.mjs.txt) と [固定値](../third_party/pstack/upstream.lock.json) を読み、実行してよいローカル環境と信頼できる Node.js 24 以降を用意する。原本が参照する Node 標準の `fs` と `process` のみを使用する。下の値はこの版専用であり、未知のファイルから計算した値を無条件に渡さない。

```sh
python3 -IB adapters/pstack.py check-plan examples/pstack/plan.md --trust 95363c059b480b7fa88598b4f6a9f839216c9d3f9b5f901a91def10e52558708
```

[構文の見本](../examples/pstack/plan.md) は `conformant=true`。通常の `plans.md` を同じコマンドに渡すと専用書式がないため終了値1になる。専用書式に含まれる10並列、定期監査、マージなどの文字列は構文試験用。業務要件や実行許可を表さない。

アダプターはロックと本文を照合し、上限256 KiB、1行4,096文字以内の UTF-8 計画を一時コピーして処理する。シェルを使わず、渡す環境変数を絞り、Node の読み取り範囲を一時領域に絞って8秒で打ち切る。これは完全な OS 隔離を保証しない。機密資料を入力せず、実行環境が不明なら `verify` と資料参照に限る。

## 収録判断

| 上流の要素 | 点検した点 | このキットの扱い |
|---|---|---|
| `.codex-plugin/plugin.json`、59件の `skills/*/SKILL.md` | 明示呼出しの方針、技能と外部コマンドの記述。プラグインの MCP 登録は確認されなかった | 59本文だけを [JSON](../third_party/pstack/references.json) に格納。自動検出、上流の設定やエージェントの登録なし |
| `hooks/hooks.json`、`hooks/scripts/` | セッション開始・終了、入力送信、サブエージェント開始で Node を実行し、状態や追加文脈を扱う | 収録せず。キット独自の再開案内も任意 |
| `skills/poteto-mode/scripts/` | `bootstrap.ts` は Bun で依存を導入。Commander 14、開発用 Bun 型定義と TypeScript。PR 監視は GitHub CLI、作業木監査は Git と GitHub CLI を使う | 依存導入、監視と監査を除き、計画検査器だけを拡張子 txt で保存 |
| `skills/statechart/scripts/`、ルートの npm スクリプト | 状態図の試験に fast-check 4.5.3。検査経路に npm ci とインストール済みプラグインの試験を含む | 実行も依存導入もしない |
| `setup-pstack`、`show-me-your-work`、`automations/benny`、`scripts/import-upstream.mjs` | ロール設定の作成と削除、ログ追記、状態やロックの更新、Git を使った取り込み | 資料を読む範囲に限定。補助スクリプト、予定、外部接続は含めない |

## ライセンスと更新

[MIT](../third_party/pstack/LICENSE) は © 2026 Lauren Tan。[NOTICE](../third_party/pstack/NOTICE) に pstack-for-codex contributors と派生元 [cursor/plugins の pstack 0.15.42](https://github.com/cursor/plugins/tree/bf0c7cd80abdbf7fe47b634978a7d1b4071f71a7/pstack) が記録されている。固定ツリーの LICENSE、NOTICE、選択した本文と検査器を確認し、同梱範囲に他の個別許諾表示は見当たらなかった。開発依存や外部資産は転載していない。

更新時は固定 SHA で別に取得し、ライセンス、本文、追加スクリプト、依存、設定、権限の差分を点検する。各 Git blob と SHA-256、ロックの固定値を一組で見直し、正負の書式試験、改変検出、pstack を外した試験を再実行する。参照できない間はコアだけで進める。

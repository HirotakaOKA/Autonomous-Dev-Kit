# Workcycle 2.0.1 を単独で使う

同梱した50ファイルは [固定版](../../sources.lock.json) のうち CLI、検査器、演習、手順、ひな型とテストを選んだもの。この案内だけを追加した。過去の台帳や実行記録は含めない。

初めてなら [統合キット](../../README.md) を使う。旧形式の仕事や新しい独自アダプターでは、このディレクトリを起点に単独で操作する。旧版のプロジェクトは `project.json` に記録された版と SHA-256 の CLI を用意し、原本を移行先で書き換えない。1系や異なるバイト列への自動移行はない。

```sh
python3 -IB cycle.py --version
python3 -IB exercise.py ../../../workcycle-exercise
python3 -IB tests/verify.py
python3 -IB tests/anchored.py
```

`exercise.py` は演習専用。差戻しから承認と局所統合までを模擬し、`rehearsed` が最終状態になる。出力先を使い回さない。

- [アダプターを追加](ADAPTER.md) する。登録は信頼済みのコードだけに限る。
- [根拠付きの審査](SCOPE.md) で物理行、引用、版、判断を照合する。
- [以前の台帳を再開](HANDOFF.md) する。元の台帳に統合キット用の登録を追加しない。
- [ラベル紙の出庫例](examples/label-pick/README.md) は品番、ロット、使用期限、数量の検査を示す。
- `python3 -IB report.py --root PATH --expect TIP --output NEW.html` はスクリプトを含まない閲覧用の控えを作る。所見や業務データを含む可能性があるため管理された場所だけで使う。

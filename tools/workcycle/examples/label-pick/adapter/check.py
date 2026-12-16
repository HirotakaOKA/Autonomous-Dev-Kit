"""Check a one-order pick list from the two CSV texts supplied by workcycle."""
import csv
import io
import json
import re
import sys
from collections import Counter
from datetime import date

IDS = ("schema", "identity", "demand", "available", "priority")


def require(test, message):
    if not test:
        raise ValueError(message)


def records(text, label, header, keys):
    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    names = header.split(",")
    require(next(rows, []) == names, label + " の列名または列順が不一致")
    seen = set()
    result = []
    for row in rows:
        loc = f"{label} の{rows.line_num}行"
        require(len(row) == len(names), loc + "の列数不一致")
        item = dict(zip(names, row))
        for key, value in item.items():
            if key in ("ship_date", "use_by"):
                require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value), loc + "の日付形式")
                item[key] = date.fromisoformat(value)
            elif key in ("rolls", "min_days"):
                require(re.fullmatch(r"0|[1-9][0-9]{0,7}", value), loc + "の整数形式")
                item[key] = int(value)
                require(key == "min_days" or int(value) > 0, loc + "の巻数は正整数")
            elif key == "status":
                require(value in ("OK", "HOLD"), loc + "の状態は OK か HOLD")
            else:
                require(re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,39}", value), loc + "の識別子形式")
        identity = tuple(item[k] for k in keys)
        require(identity not in seen, loc + "にキー重複")
        seen.add(identity)
        result.append(item)
    require(result, label + " にデータ行がない")
    return result


def lot(row):
    return row["sku"], row["lot"]


def evaluate(q):
    inputs = q["inputs"]
    require(set(inputs) == {"order", "stock"}, "固定した入力名は order と stock の2個")
    order = records(inputs["order"], "依頼", "order,revision,ship_date,min_days,sku,rolls", ["sku"])
    stock = records(inputs["stock"], "在庫", "sku,lot,use_by,status,rolls", ["sku", "lot"])
    picks = records(q["artifact"], "指示", "order,revision,sku,lot,rolls", ["sku", "lot"])
    policy = {(r["ship_date"], r["min_days"]) for r in order}
    require(len(policy) == 1, "出荷日と必要残日数は1件の依頼で共通")
    ship, minimum = policy.pop()
    target = q["target"]["name"], q["target"]["revision"]
    names = {(p["order"], p["revision"]) for p in order + picks}
    demand = {r["sku"]: r["rolls"] for r in order}
    totals = Counter()
    inventory = {lot(r): r for r in stock}
    actual = {lot(r): r["rolls"] for r in picks}
    issues = []
    for (sku, code), amount in actual.items():
        totals[sku] += amount
        row = inventory.get((sku, code))
        if row is None:
            issues.append(code + " は在庫表にない")
            continue
        days = (row["use_by"] - ship).days
        if row["status"] != "OK":
            issues.append(code + " は保留")
        if days < minimum:
            issues.append(f"{code} は残り{days}日")
        if amount > row["rolls"]:
            issues.append(f"{code} は在庫{row['rolls']}巻に対し{amount}巻")

    remaining = demand.copy()
    expected = {}
    for row in sorted(stock, key=lambda r: (r["sku"], r["use_by"], r["lot"])):
        if row["status"] != "OK" or (row["use_by"] - ship).days < minimum:
            continue
        sku = row["sku"]
        used = min(remaining.get(sku, 0), row["rolls"])
        if used:
            expected[lot(row)] = used
            remaining[sku] -= used
    allocation = ", ".join(f"{sku}/{code}={n}" for (sku, code), n in expected.items())
    return [
        (True, f"依頼{len(order)}行、在庫{len(stock)}行、指示{len(picks)}行。形式と重複を照合"),
        (names == {target}, f"対象・版は{target}。依頼と指示の記載は{sorted(names)}"),
        (dict(totals) == demand, f"依頼{demand}。指示{dict(totals)}"),
        (not issues, "、".join(issues) or f"使用可、在庫以内、残り{minimum}日以上"),
        (not any(remaining.values()) and expected == actual,
         "在庫不足、確定不可" if any(remaining.values()) else "期限・番号順の期待配分 " + allocation),
    ]


q = json.load(sys.stdin.buffer)
require(q["format"] == "workcycle.request/1" and q["adapter"] == "labelpick@1", "依頼形式または版")
require(set(q["criteria"]) == set(IDS), "条件のキー不一致")
try:
    observations = evaluate(q)
except (ValueError, csv.Error) as exc:
    observations = [(False, str(exc))] + [(False, "形式不備のため判定保留")] * (len(IDS) - 1)
checks = [{"id": key, "ok": ok, "detail": detail[:2200]} for key, (ok, detail) in zip(IDS, observations)]
result = {"format": "workcycle.result/1", "binding": q["binding"], "checks": checks}
sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))

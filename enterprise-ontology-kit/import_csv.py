# -*- coding: utf-8 -*-
"""把 CSV 导入为本体数据文件（data/*.json）。

objects.csv 列：type,id,name,properties
  - type：对象类型名（必须存在于 model/ontology.json）
  - id：对象主键
  - name：显示名（Document / Policy 会写入 title，其余写入 name）
  - properties：JSON 字符串，可选；会与 id/name 合并

links.csv 列：type,from_type,from_id,to_type,to_id

示例：
    python import_csv.py --objects import/objects.csv --links import/links.csv --out data/my_company.json
    python import_csv.py --objects ... --links ... --base data/sample.json --out data/merged.json
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_objects(path: str, model: dict):
    valid_types = {o["name"] for o in model["objectTypes"]}
    rows = []
    errors = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return [], ["objects.csv 缺少表头"]
        for line_no, row in enumerate(reader, start=2):
            t = (row.get("type") or "").strip()
            oid = (row.get("id") or "").strip()
            if not t or not oid:
                errors.append(f"objects.csv 第 {line_no} 行：type 或 id 为空")
                continue
            if t not in valid_types:
                errors.append(f"objects.csv 第 {line_no} 行：未知对象类型 {t}")
                continue
            props = {}
            raw = (row.get("properties") or "").strip()
            if raw:
                try:
                    props = json.loads(raw)
                except json.JSONDecodeError as e:
                    errors.append(f"objects.csv 第 {line_no} 行：properties 不是合法 JSON（{e}）")
                    continue
                if not isinstance(props, dict):
                    errors.append(f"objects.csv 第 {line_no} 行：properties 必须是 JSON 对象")
                    continue
            name = (row.get("name") or "").strip()
            obj = {}
            if name:
                if t in ("Document", "Policy"):
                    obj["title"] = name
                else:
                    obj["name"] = name
            obj.update(props)
            obj["id"] = oid
            rows.append((t, obj))
    return rows, errors


def read_links(path: str, model: dict, known_refs: set):
    valid_types = {l["name"] for l in model["linkTypes"]}
    rows = []
    errors = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return [], ["links.csv 缺少表头"]
        for line_no, row in enumerate(reader, start=2):
            lt = (row.get("type") or "").strip()
            ft = (row.get("from_type") or "").strip()
            fi = (row.get("from_id") or "").strip()
            tt = (row.get("to_type") or "").strip()
            ti = (row.get("to_id") or "").strip()
            if not all([lt, ft, fi, tt, ti]):
                errors.append(f"links.csv 第 {line_no} 行：存在空字段")
                continue
            if lt not in valid_types:
                errors.append(f"links.csv 第 {line_no} 行：未知关系类型 {lt}")
                continue
            fref = f"{ft}:{fi}"
            tref = f"{tt}:{ti}"
            if fref not in known_refs:
                errors.append(f"links.csv 第 {line_no} 行：找不到起点对象 {fref}")
                continue
            if tref not in known_refs:
                errors.append(f"links.csv 第 {line_no} 行：找不到终点对象 {tref}")
                continue
            rows.append({"type": lt, "from": fref, "to": tref})
    return rows, errors


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(description="CSV → 本体数据文件")
    parser.add_argument("--objects", default=os.path.join(BASE, "import", "objects.csv"))
    parser.add_argument("--links", default=os.path.join(BASE, "import", "links.csv"))
    parser.add_argument("--base", default=None, help="可选：合并到已有数据文件")
    parser.add_argument("--out", default=os.path.join(BASE, "data", "custom.json"))
    args = parser.parse_args()

    model = load_json(os.path.join(BASE, "model", "ontology.json"))

    if args.base:
        data = load_json(args.base)
        data.setdefault("objects", {})
        data.setdefault("links", [])
    else:
        data = {"version": _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=8))).isoformat(timespec="seconds"),
                "note": "由 import_csv.py 导入", "objects": {}, "links": []}

    # 现有对象引用集合
    known_refs = set()
    for t, items in data["objects"].items():
        for obj in items:
            known_refs.add(f"{t}:{obj['id']}")

    obj_rows, obj_errors = read_objects(args.objects, model)
    link_rows, link_errors = read_links(args.links, model, known_refs | {f"{t}:{o['id']}" for t, o in obj_rows})

    # 写入对象（同类型同 id 覆盖）
    replaced = 0
    added = 0
    for t, obj in obj_rows:
        bucket = data["objects"].setdefault(t, [])
        idx = next((i for i, o in enumerate(bucket) if o.get("id") == obj["id"]), None)
        if idx is None:
            bucket.append(obj)
            added += 1
        else:
            bucket[idx] = obj
            replaced += 1

    # 写入关系（去重）
    existing = {(l["type"], l["from"], l["to"]) for l in data["links"]}
    added_links = 0
    for l in link_rows:
        key = (l["type"], l["from"], l["to"])
        if key not in existing:
            data["links"].append(l)
            existing.add(key)
            added_links += 1

    errors = obj_errors + link_errors
    if errors:
        print(f"发现 {len(errors)} 个问题：", file=sys.stderr)
        for e in errors:
            print("  - " + e, file=sys.stderr)
        print("未写入输出文件。请修正后重试。", file=sys.stderr)
        sys.exit(1)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"已写入：{args.out}")
    print(f"对象：新增 {added}，覆盖 {replaced}；关系：新增 {added_links}")
    print("下一步：")
    print(f'  $env:ONTOLOGY_DATA = "{os.path.relpath(args.out, BASE)}"')
    print("  python demo.py")


if __name__ == "__main__":
    main()

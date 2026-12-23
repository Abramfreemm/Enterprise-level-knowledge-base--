# -*- coding: utf-8 -*-
"""命令行探索工具。

示例：
    python cli.py profile --user E003
    python cli.py search --user E003 "订单 延期 处理"
    python cli.py impact --user E003 --supplier S01
    python cli.py recommend --user E003 --material M01
    python cli.py knowledge --user E003 --order O1005
    python cli.py submit --user E003 --material M01 --from PO03 --to PO05 --quantity 20 --reason "保加急单"
    python cli.py approve --user E004 --request REQ-0001
    python cli.py lineage -n 3
"""
from __future__ import annotations

import argparse
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from engine import Ontology, OntologyError  # noqa: E402


def build_onto() -> Ontology:
    p = os.environ.get("ONTOLOGY_DATA") or os.path.join("data", "sample.json")
    data_path = p if os.path.isabs(p) else os.path.join(BASE, p)
    return Ontology(
        os.path.join(BASE, "model", "ontology.json"),
        data_path,
        os.path.join(BASE, "model", "users.json"),
        state_dir=os.path.join(BASE, "out"),
        reset=False,
    )


def dump(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def realloc_params(args) -> dict:
    return {
        "materialId": args.material,
        "fromProductionOrderId": args.from_po,
        "toProductionOrderId": args.to_po,
        "quantity": args.quantity,
        "reason": args.reason,
    }


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    parser = argparse.ArgumentParser(prog="ontology-cli", description="企业 Ontology 知识库命令行工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("profile", help="查看用户角色与权限")
    p.add_argument("--user", default="E003")

    p = sub.add_parser("search", help="知识检索")
    p.add_argument("--user", default="E003")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=8)

    p = sub.add_parser("impact", help="供应商停供影响分析")
    p.add_argument("--user", default="E003")
    p.add_argument("--supplier", required=True)

    p = sub.add_parser("recommend", help="物料重分配方案推荐")
    p.add_argument("--user", default="E003")
    p.add_argument("--material", required=True)

    p = sub.add_parser("knowledge", help="订单相关知识装配")
    p.add_argument("--user", default="E003")
    p.add_argument("--order", required=True)

    for name, help_text in (("simulate", "场景模拟（不改数据）"), ("submit", "提交动作")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--user", default="E003")
        p.add_argument("--material", required=True)
        p.add_argument("--from", dest="from_po", required=True)
        p.add_argument("--to", dest="to_po", required=True)
        p.add_argument("--quantity", type=float, required=True)
        p.add_argument("--reason", default="")

    p = sub.add_parser("approve", help="审批动作请求")
    p.add_argument("--user", default="E004")
    p.add_argument("--request", required=True)

    p = sub.add_parser("reject", help="驳回动作请求")
    p.add_argument("--user", default="E004")
    p.add_argument("--request", required=True)
    p.add_argument("--reason", default="")

    p = sub.add_parser("lineage", help="查看决策血缘")
    p.add_argument("-n", type=int, default=3)

    p = sub.add_parser("pending", help="查看动作请求列表")
    p.add_argument("--all", action="store_true")

    args = parser.parse_args()
    onto = build_onto()
    user = onto.users.get(args.user)
    if user is None and args.cmd not in ("lineage", "pending"):
        print(f"未知用户: {args.user}", file=sys.stderr)
        sys.exit(1)

    try:
        if args.cmd == "profile":
            dump(onto.profile(user))
        elif args.cmd == "search":
            for h in onto.search(user, args.query, limit=args.limit):
                print(f"[{h['type']:<8}] {h['title']}  ({h['ref']})  score={h['score']}")
                print(f"           {h['snippet']}")
        elif args.cmd == "impact":
            dump(onto.impact_analysis(user, args.supplier))
        elif args.cmd == "recommend":
            dump(onto.recommend_reallocation(user, args.material))
        elif args.cmd == "knowledge":
            dump(onto.knowledge_for_order(user, args.order))
        elif args.cmd == "simulate":
            dump(onto.simulate(user, "ReallocateMaterial", realloc_params(args)))
        elif args.cmd == "submit":
            req = onto.actions.submit(user, "ReallocateMaterial", realloc_params(args))
            dump(req)
        elif args.cmd == "approve":
            dump(onto.actions.approve(user, args.request))
        elif args.cmd == "reject":
            dump(onto.actions.reject(user, args.request, args.reason))
        elif args.cmd == "lineage":
            dump(onto.recent_lineage(args.n))
        elif args.cmd == "pending":
            reqs = onto.pending if args.all else [r for r in onto.pending if r.get("status") == "pending"]
            dump(reqs)
    except OntologyError as e:
        print(f"错误：{e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()

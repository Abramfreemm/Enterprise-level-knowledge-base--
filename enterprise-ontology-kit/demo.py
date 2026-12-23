# -*- coding: utf-8 -*-
"""企业 Ontology 知识库 · 可执行本体演示脚本。

运行：
    python demo.py
"""
from __future__ import annotations

import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from engine import Ontology, PermissionDenied  # noqa: E402


def data_path() -> str:
    """默认使用 data/sample.json，可用环境变量 ONTOLOGY_DATA 覆盖。"""
    p = os.environ.get("ONTOLOGY_DATA") or os.path.join("data", "sample.json")
    return p if os.path.isabs(p) else os.path.join(BASE, p)


def banner(no: str, title: str) -> None:
    print("\n" + "=" * 72)
    print(f"  {no}. {title}")
    print("=" * 72)


def kv(label: str, value) -> None:
    print(f"  {label}: {value}")


def write_impact_report(onto: Ontology, impact: dict, path: str) -> None:
    lines = [
        "# 供应商停供影响分析报告（示例）",
        "",
        f"- 生成时间：{onto.data_version}",
        f"- 供应商：{impact['supplier']['name']}（{impact['supplier']['id']}）",
        f"- 供应商状态：{impact['supplier']['status']}",
        "",
        "## 受影响物料",
        "",
        "| 物料 | 当前库存 | 安全库存 | 生产需求 | 已分配 | 缺口 | 采购提前期 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for m in impact["materials"]:
        lines.append(
            f"| {m['name']}（{m['id']}） | {m['stockQty']} | {m['safetyStock']} | "
            f"{m['required']} | {m['allocated']} | {m['gap']} | {m.get('leadTimeDays')} 天 |"
        )
    lines += [
        "",
        "## 受影响客户订单（按优先级排序）",
        "",
        "| 订单 | 客户 | 产品 | 承诺日期 | 状态 | 风险 | 优先级 | 受影响物料 |",
        "|---|---|---|---|---|---|---:|---|",
    ]
    for o in impact["affectedOrders"]:
        lines.append(
            f"| {o['id']} {o['name']} | {o['customer']} | {o['product']} | {o['promisedDate']} | "
            f"{o['status']} | {o['riskLevel']} | {o['priority']['score']} | {', '.join(o['materials'])} |"
        )
    lines += ["", "> 本报告由确定性函数 impact_analysis 生成，金额等敏感字段未进入报告。", ""]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    onto = Ontology(
        os.path.join(BASE, "model", "ontology.json"),
        data_path(),
        os.path.join(BASE, "model", "users.json"),
        state_dir=os.path.join(BASE, "out"),
        reset=True,
    )
    users = onto.users
    wang = users["E003"]   # 王芳 · 供应链分析师
    zhao = users["E004"]   # 赵磊 · 生产经理
    chen = users["E005"]   # 陈静 · 财务分析师
    li = users["E002"]     # 李强 · 销售经理

    print("=" * 72)
    print("  企业 Ontology 知识库 · 可执行本体演示")
    print("=" * 72)
    print(f"  数据版本: {onto.data_version}")
    print(f"  对象总数: {len(onto.objects)}   关系总数: {len(onto.links)}   动作类型: {len(onto.action_types)}")

    # 1 ------------------------------------------------------------------
    banner("1", "身份与动态权限（同一份数据，不同的人看到不同的字段）")
    prof = onto.profile(wang)
    kv("当前用户", f"{prof['name']}（{prof['title']} / {prof['dept']}）")
    kv("角色", ", ".join(prof["roles"]))
    kv("可提交动作", ", ".join(prof["canSubmit"]) or "无")
    kv("可审批动作", ", ".join(prof["canApprove"]) or "无")
    kv("对其脱敏的字段", ", ".join(prof["maskedFields"]) or "无")
    o_wang = onto.view(wang, "Order:O1001")
    o_chen = onto.view(chen, "Order:O1001")
    kv("订单 O1001 金额（王芳视角）", o_wang["amount"])
    kv("订单 O1001 金额（陈静·财务视角）", o_chen["amount"])
    c_wang = onto.view(wang, "Customer:C01")
    c_li = onto.view(li, "Customer:C01")
    kv("客户联系电话（王芳视角）", c_wang["contactPhone"])
    kv("客户联系电话（李强·销售视角）", c_li["contactPhone"])

    # 2 ------------------------------------------------------------------
    banner("2", "知识检索：用业务语言提问，命中带出处的流程/制度/文档")
    hits = onto.search(wang, "订单 延期 处理", limit=6)
    for h in hits:
        print(f"  [{h['type']:<8}] {h['title']}  ({h['ref']})  score={h['score']}")
        print(f"             {h['snippet']}")

    # 3 ------------------------------------------------------------------
    banner("3", "事件：供应商 S01 状态变为「停供」，沿关系计算影响")
    onto.objects["Supplier:S01"]["status"] = "stopped"
    impact = onto.impact_analysis(wang, "S01")
    kv("供应商", f"{impact['supplier']['name']}（{impact['supplier']['id']}）状态={impact['supplier']['status']}")
    print("  受影响物料：")
    for m in impact["materials"]:
        print(f"    - {m['name']}（{m['id']}）库存 {m['stockQty']} / 安全库存 {m['safetyStock']} / 需求 {m['required']} / 缺口 {m['gap']}")
    print("  受影响订单（按优先级排序）：")
    for o in impact["affectedOrders"]:
        print(f"    - {o['id']} {o['name']} | {o['customer']} | 承诺 {o['promisedDate']} | 风险 {o['riskLevel']} | 优先级 {o['priority']['score']}")
        print(f"        优先级理由：{'；'.join(o['priority']['reasons'])}")
    report_path = os.path.join(BASE, "out", "impact_report.md")
    write_impact_report(onto, impact, report_path)
    kv("影响报告已生成", report_path)

    # 4 ------------------------------------------------------------------
    banner("4", "确定性函数：为 M01 生成物料重分配候选方案")
    rec = onto.recommend_reallocation(wang, "M01")
    for i, opt in enumerate(rec["options"], 1):
        print(f"  方案 {i}: {opt['fromProductionOrderId']} → {opt['toProductionOrderId']}  数量 {opt['quantity']}")
        print(f"         理由：{opt['reason']}")
    if not rec["options"]:
        print("  （当前没有可转移的分配量）")
        return

    opt = rec["options"][0]
    params = {
        "materialId": opt["materialId"],
        "fromProductionOrderId": opt["fromProductionOrderId"],
        "toProductionOrderId": opt["toProductionOrderId"],
        "quantity": opt["quantity"],
        "reason": opt["reason"],
    }

    # 5 ------------------------------------------------------------------
    banner("5", "场景模拟：先看后果，再决定是否执行（不改生产数据）")
    sim = onto.simulate(wang, "ReallocateMaterial", params)
    print("  模拟结果：")
    print("   ", json.dumps(sim["result"], ensure_ascii=False))
    po03_after_sim = next(r for r in onto.objects["ProductionOrder:PO03"]["materialRequirements"] if r["materialId"] == "M01")
    kv("模拟后生产数据是否被修改", f"否（PO03 的 M01 已分配仍为 {po03_after_sim['allocated']}）")

    # 6 ------------------------------------------------------------------
    banner("6", "提交 Action：权限校验、前置校验、幂等")
    req = onto.actions.submit(wang, "ReallocateMaterial", params, options=rec["options"])
    kv("请求编号", req["id"])
    kv("状态", req["status"] + "（需要生产经理审批）")
    kv("幂等键", req["idempotencyKey"])
    req_again = onto.actions.submit(wang, "ReallocateMaterial", params, options=rec["options"])
    kv("重复提交是否返回同一请求", "是" if req_again["id"] == req["id"] else "否")
    try:
        onto.actions.submit(li, "ReallocateMaterial", params)
    except PermissionDenied as e:
        kv("越权拦截（李强·销售经理尝试提交）", str(e))

    # 7 ------------------------------------------------------------------
    banner("7", "审批与执行：生产经理批准后，Action 才真正改变世界")
    try:
        onto.actions.approve(wang, req["id"])
    except PermissionDenied as e:
        kv("审批越权拦截（王芳尝试自批）", str(e))
    done = onto.actions.approve(zhao, req["id"])
    kv("状态", done["status"])
    kv("审批人", done.get("approvedByName"))
    kv("执行人", done.get("executedByName"))
    kv("执行结果", json.dumps(done["result"], ensure_ascii=False))
    kv("写回文件", os.path.join(BASE, "out", "writeback_erp.json"))

    # 8 ------------------------------------------------------------------
    banner("8", "决策血缘：谁、基于哪版数据、用什么逻辑、执行了什么、结果如何")
    lineage = onto.recent_lineage(1)
    if lineage:
        print(json.dumps(lineage[-1], ensure_ascii=False, indent=2))

    # 9 ------------------------------------------------------------------
    banner("9", "风险升级 Action：自动执行并创建 Issue（另一条动作链路）")
    r2 = onto.actions.submit(
        wang,
        "EscalateOrderRisk",
        {"orderId": "O1005", "level": "高", "reason": "供应商停供导致承诺日期存在风险"},
    )
    kv("请求状态", r2["status"])
    kv("执行结果", json.dumps(r2.get("result"), ensure_ascii=False))
    if r2.get("result"):
        issue = onto.view(wang, r2["result"]["issueRef"])
        kv("新建风险事项", f"{issue['id']} | {issue['title']} | 等级 {issue['level']} | 负责人 {issue['ownerId']}")

    # 10 -----------------------------------------------------------------
    banner("10", "知识装配：处理订单 O1005 应该看什么、找谁")
    k = onto.knowledge_for_order(wang, "O1005")
    kv("适用流程", "、".join(p["name"] for p in k["processes"]) or "无")
    kv("适用制度", "、".join(p["title"] for p in k["policies"]) or "无")
    kv("参考文档", "、".join(d["title"] for d in k["documents"]) or "无")
    kv("相关术语", "、".join(t["name"] for t in k["terms"]) or "无")
    print("  找谁：")
    for p in k["people"]:
        print(f"    - {p['name']}（{p['title']} / {p['dept']}）— {p['why']}")

    print("\n" + "=" * 72)
    print("  演示结束。审计日志：out/audit.jsonl  决策血缘：out/lineage.jsonl")
    print("  待办请求：out/pending_actions.json  写回快照：out/writeback_erp.json")
    print("=" * 72)


if __name__ == "__main__":
    main()

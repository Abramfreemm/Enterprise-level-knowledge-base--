"""零依赖的可执行本体引擎（教学版）。

能力：
- 对象 / 关系加载与查询
- 关键词知识检索
- 确定性业务函数（影响分析、优先级、方案推荐、知识装配）
- 受控 Action：提交、审批、幂等、写回、审计
- 场景模拟（不修改生产数据）
- 决策血缘记录

依赖：Python 3.9+ 标准库。
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
import os
import re
from typing import Any

TZ = _dt.timezone(_dt.timedelta(hours=8))


def now_iso() -> str:
    return _dt.datetime.now(TZ).isoformat(timespec="seconds")


class OntologyError(Exception):
    """本体引擎通用异常。"""


class PermissionDenied(OntologyError):
    """权限不足。"""


class PreconditionError(OntologyError):
    """动作前置条件不满足。"""


# ---------------------------------------------------------------------------
# 确定性动作处理器：只操作传入的 store（objects + links），便于模拟与回滚
# ---------------------------------------------------------------------------

def _get_obj(store: dict, ref: str) -> dict:
    try:
        return store["objects"][ref]
    except KeyError:
        raise PreconditionError(f"对象不存在: {ref}")


def handle_reallocate(store: dict, params: dict) -> dict:
    mid = params["materialId"]
    qty = params["quantity"]
    if not isinstance(qty, (int, float)) or qty <= 0:
        raise PreconditionError("数量必须大于 0")
    from_id = params["fromProductionOrderId"]
    to_id = params["toProductionOrderId"]
    if from_id == to_id:
        raise PreconditionError("让出方与获得方不能相同")
    fpo = _get_obj(store, f"ProductionOrder:{from_id}")
    tpo = _get_obj(store, f"ProductionOrder:{to_id}")
    allowed = ("planned", "released", "in_progress")
    if tpo.get("status") not in allowed:
        raise PreconditionError("目标生产订单状态不允许接收分配")
    if fpo.get("status") not in allowed:
        raise PreconditionError("让出方生产订单状态不允许转出分配")
    fr = next((r for r in fpo.get("materialRequirements", []) if r["materialId"] == mid), None)
    tr = next((r for r in tpo.get("materialRequirements", []) if r["materialId"] == mid), None)
    if fr is None or tr is None:
        raise PreconditionError("生产订单未包含该物料需求")
    if fr["allocated"] < qty:
        raise PreconditionError(f"让出方已分配量不足（{fr['allocated']} < {qty}）")
    before = {"fromAllocated": fr["allocated"], "toAllocated": tr["allocated"]}
    fr["allocated"] -= qty
    tr["allocated"] += qty
    after = {"fromAllocated": fr["allocated"], "toAllocated": tr["allocated"]}
    return {
        "materialId": mid,
        "quantity": qty,
        "from": from_id,
        "to": to_id,
        "before": before,
        "after": after,
        "reason": params.get("reason", ""),
    }


def handle_escalate(store: dict, params: dict) -> dict:
    oref = f"Order:{params['orderId']}"
    order = _get_obj(store, oref)
    level = params["level"]
    if level not in ("low", "medium", "high", "低", "中", "高"):
        raise PreconditionError("风险等级不合法")
    order["riskLevel"] = level
    n = 1 + sum(1 for k in store["objects"] if k.startswith("Issue:"))
    iid = f"ISS-{n:03d}"
    iref = f"Issue:{iid}"
    issue = {
        "id": iid,
        "title": f"订单风险升级：{order.get('name')}",
        "level": level,
        "status": "open",
        "orderId": params["orderId"],
        "reason": params.get("reason", ""),
        "ownerId": order.get("ownerId"),
        "createdAt": now_iso(),
    }
    store["objects"][iref] = issue
    store["links"].append({"type": "issueForOrder", "from": iref, "to": oref})
    if order.get("ownerId"):
        store["links"].append({"type": "issueOwner", "from": iref, "to": f"Employee:{order['ownerId']}"})
    return {"issueId": iid, "issueRef": iref, "orderId": params["orderId"], "level": level}


HANDLERS = {
    "ReallocateMaterial": handle_reallocate,
    "EscalateOrderRisk": handle_escalate,
}


# ---------------------------------------------------------------------------
# 引擎
# ---------------------------------------------------------------------------

class Ontology:
    def __init__(self, model_path: str, data_path: str, users_path: str, state_dir: str = "out", reset: bool = False):
        with open(model_path, encoding="utf-8") as f:
            self.model = json.load(f)
        with open(data_path, encoding="utf-8") as f:
            self.data = json.load(f)
        with open(users_path, encoding="utf-8") as f:
            raw_users = json.load(f)

        self.state_dir = state_dir
        os.makedirs(state_dir, exist_ok=True)
        if reset:
            for name in ("audit.jsonl", "lineage.jsonl", "pending_actions.json", "writeback_erp.json"):
                p = os.path.join(state_dir, name)
                if os.path.exists(p):
                    os.remove(p)

        self.object_types = {o["name"]: o for o in self.model["objectTypes"]}
        self.link_types = {l["name"]: l for l in self.model["linkTypes"]}
        self.action_types = {a["name"]: a for a in self.model["actionTypes"]}
        self.functions = {f["name"]: f for f in self.model.get("functions", [])}

        self.objects: dict[str, dict] = {}
        self.by_type: dict[str, list[str]] = {}
        for t, items in self.data.get("objects", {}).items():
            self.by_type[t] = []
            for obj in items:
                ref = f"{t}:{obj['id']}"
                self.objects[ref] = obj
                self.by_type[t].append(ref)
        self.links: list[dict] = list(self.data.get("links", []))
        self.data_version = self.data.get("version", self.model["meta"].get("dataVersion", ""))

        self.users: dict[str, dict] = {}
        for uid, meta in raw_users.items():
            emp = self.objects.get(f"Employee:{uid}", {})
            self.users[uid] = {
                "id": uid,
                "name": emp.get("name", uid),
                "title": emp.get("title", ""),
                "deptId": emp.get("deptId", ""),
                "roles": list(meta.get("roles", [])),
                "purpose": meta.get("purpose", ""),
            }

        self.audit_log: list[dict] = []
        self.lineage_log: list[dict] = []
        self.pending: list[dict] = []
        self._load_state()
        self._lineage_seq = len(self.lineage_log)
        self.actions = ActionRuntime(self)

    # -- 持久化 -------------------------------------------------------------

    def _load_state(self) -> None:
        p = os.path.join(self.state_dir, "pending_actions.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                self.pending = json.load(f)
        for name, target in (("lineage.jsonl", self.lineage_log), ("audit.jsonl", self.audit_log)):
            p = os.path.join(self.state_dir, name)
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            target.append(json.loads(line))

    def _append_jsonl(self, name: str, record: dict) -> None:
        with open(os.path.join(self.state_dir, name), "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _save_pending(self) -> None:
        p = os.path.join(self.state_dir, "pending_actions.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(self.pending, f, ensure_ascii=False, indent=2)

    def _audit(self, user: dict, event: str, action: str, request_id: str, detail: dict) -> None:
        rec = {
            "time": now_iso(),
            "actor": user["id"],
            "actorName": user["name"],
            "event": event,
            "action": action,
            "requestId": request_id,
            "detail": detail,
        }
        self.audit_log.append(rec)
        self._append_jsonl("audit.jsonl", rec)

    def _record_lineage(self, user: dict, req: dict) -> None:
        self._lineage_seq += 1
        rec = {
            "id": f"DL-{self._lineage_seq:04d}",
            "time": now_iso(),
            "action": req["action"],
            "params": req["params"],
            "options": req.get("options", []),
            "dataVersion": self.data_version,
            "functionVersions": {name: f.get("version") for name, f in self.functions.items()},
            "submittedBy": req.get("submittedBy"),
            "approvedBy": req.get("approvedBy"),
            "executedBy": user["id"],
            "idempotencyKey": req["idempotencyKey"],
            "result": req.get("result"),
            "status": "executed",
        }
        self.lineage_log.append(rec)
        self._append_jsonl("lineage.jsonl", rec)

    def _writeback(self, req: dict) -> None:
        """把生产订单物料分配快照写回 out/writeback_erp.json（模拟 ERP 写回）。"""
        snap: dict[str, dict] = {}
        for ref in self.by_type.get("ProductionOrder", []):
            po = self.objects[ref]
            snap[po["id"]] = {r["materialId"]: r["allocated"] for r in po.get("materialRequirements", [])}
        p = os.path.join(self.state_dir, "writeback_erp.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "syncedAt": now_iso(),
                    "source": "Ontology Action: " + req["action"],
                    "requestId": req["id"],
                    "allocations": snap,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )

    # -- 权限与视图 ---------------------------------------------------------

    def _roles(self, user: dict) -> set:
        return set(user.get("roles", []))

    def _read_rule(self, obj_type: str):
        return self.model.get("security", {}).get("readRules", {}).get(obj_type)

    def can_read(self, user: dict, ref: str) -> bool:
        t = ref.split(":", 1)[0]
        rule = self._read_rule(t)
        if not rule:
            return True
        roles = set(rule.get("roles", ["*"]))
        return "*" in roles or bool(roles & self._roles(user))

    def view(self, user: dict, ref: str) -> dict:
        if not self.can_read(user, ref):
            raise PermissionDenied(f"{user['name']} 无权读取 {ref}")
        obj = self.objects.get(ref)
        if obj is None:
            raise OntologyError(f"对象不存在: {ref}")
        out = {"_ref": ref, "_type": ref.split(":", 1)[0]}
        out.update(copy.deepcopy(obj))
        rule = self._read_rule(out["_type"]) or {}
        for field, roles in (rule.get("maskedFields") or {}).items():
            if field in out and not ("*" in roles or set(roles) & self._roles(user)):
                out[field] = "***"
        return out

    def permission_summary(self, user: dict) -> dict:
        roles = self._roles(user)
        masked = []
        for t, rule in self.model.get("security", {}).get("readRules", {}).items():
            for field, allowed in (rule.get("maskedFields") or {}).items():
                if not ("*" in allowed or set(allowed) & roles):
                    masked.append(f"{t}.{field}")
        can_submit = [a["name"] for a in self.model["actionTypes"] if set(a.get("submitRoles", [])) & roles]
        can_approve = [a["name"] for a in self.model["actionTypes"] if set(a.get("approveRoles", [])) & roles]
        return {"roles": sorted(roles), "maskedFields": masked, "canSubmit": can_submit, "canApprove": can_approve}

    def profile(self, user: dict) -> dict:
        return {
            "id": user["id"],
            "name": user["name"],
            "title": user["title"],
            "dept": self._name(f"Department:{user['deptId']}"),
            "purpose": user["purpose"],
            **self.permission_summary(user),
        }

    # -- 基础查询 -----------------------------------------------------------

    def _name(self, ref: str | None) -> str:
        if not ref:
            return ""
        obj = self.objects.get(ref)
        if not obj:
            return ref
        return obj.get("name") or obj.get("title") or ref

    def _first(self, ref: str, link_type: str, direction: str = "out") -> str | None:
        ns = self.neighbors(ref, link_type, direction)
        return ns[0] if ns else None

    def links_of(self, ref: str, link_type: str | None = None, direction: str = "out") -> list[dict]:
        res = []
        for l in self.links:
            if link_type and l["type"] != link_type:
                continue
            if direction in ("out", "both") and l["from"] == ref:
                res.append(l)
            if direction in ("in", "both") and l["to"] == ref:
                res.append(l)
        return res

    def neighbors(self, ref: str, link_type: str, direction: str = "out") -> list[str]:
        out = []
        for l in self.links_of(ref, link_type, direction):
            out.append(l["to"] if direction == "out" else l["from"])
        return out

    def query(self, user: dict, obj_type: str, where: dict | None = None) -> list[dict]:
        res = []
        for ref in self.by_type.get(obj_type, []):
            if not self.can_read(user, ref):
                continue
            obj = self.objects[ref]
            if where and not all(obj.get(k) == v for k, v in where.items()):
                continue
            res.append(self.view(user, ref))
        return res

    # -- 知识检索 -----------------------------------------------------------

    def _tokens(self, text: str) -> list[str]:
        toks = re.findall(r"[A-Za-z0-9]+", text.lower())
        for seq in re.findall(r"[\u4e00-\u9fff]+", text):
            if len(seq) <= 2:
                toks.append(seq)
            else:
                toks.extend(seq[i:i + 2] for i in range(len(seq) - 1))
        return list(dict.fromkeys(toks))

    def _snippet(self, blob: str, tokens: list[str], width: int = 70) -> str:
        pos = -1
        for tok in tokens:
            pos = blob.find(tok)
            if pos >= 0:
                break
        if pos < 0:
            return blob[:width]
        start = max(0, pos - 20)
        return ("…" if start else "") + blob[start:start + width] + ("…" if len(blob) > start + width else "")

    def search(self, user: dict, text: str, limit: int = 20) -> list[dict]:
        tokens = self._tokens(text)
        results = []
        types = ["Document", "Policy", "Process", "Term", "Product", "Order", "Customer", "Material", "Supplier", "Issue"]
        for t in types:
            for ref in self.by_type.get(t, []):
                if not self.can_read(user, ref):
                    continue
                obj = self.objects[ref]
                fields = []
                for k in ("title", "name", "summary", "content", "definition", "description", "tags", "synonyms", "notes"):
                    v = obj.get(k)
                    if isinstance(v, list):
                        v = " ".join(map(str, v))
                    if v:
                        fields.append(str(v))
                blob = " ".join(fields)
                score = 0
                for tok in tokens:
                    if tok in blob:
                        score += 1
                if not tokens:
                    score = 1
                if score:
                    title = obj.get("title") or obj.get("name") or ref
                    results.append({
                        "ref": ref,
                        "type": t,
                        "title": title,
                        "score": score,
                        "snippet": self._snippet(blob, tokens),
                    })
        results.sort(key=lambda x: (-x["score"], x["title"]))
        return results[:limit]

    # -- 确定性业务函数 -----------------------------------------------------

    def _base_date(self) -> _dt.date:
        try:
            return _dt.date.fromisoformat(self.data_version[:10])
        except Exception:
            return _dt.date.today()

    def order_priority(self, order_ref: str) -> dict:
        o = self.objects[order_ref]
        cref = self._first(order_ref, "placedBy", "out")
        tier = self.objects[cref].get("tier", "C") if cref else "C"
        base = self._base_date()
        promised = _dt.date.fromisoformat(o["promisedDate"])
        days_left = (promised - base).days
        urgency = max(0.0, min(1.0, (30 - days_left) / 30.0))
        tier_score = {"A": 40, "B": 25, "C": 10}.get(tier, 10)
        urgency_score = round(urgency * 40)
        risk = o.get("riskLevel", "低")
        risk_score = {"高": 20, "中": 10, "低": 0}.get(risk, 0)
        score = tier_score + urgency_score + risk_score
        reasons = [
            f"客户等级 {tier}（{tier_score} 分）",
            f"距承诺日期 {days_left} 天（{urgency_score} 分）",
            f"风险等级 {risk}（{risk_score} 分）",
        ]
        return {"score": score, "reasons": reasons, "tier": tier, "daysLeft": days_left}

    def impact_analysis(self, user: dict, supplier_id: str) -> dict:
        sref = f"Supplier:{supplier_id}"
        sup = self.view(user, sref)
        materials = []
        pos_map: dict[str, dict] = {}
        orders_map: dict[str, dict] = {}
        for mref in self.neighbors(sref, "supplies", "out"):
            m = self.objects[mref]
            mid = m["id"]
            pos = self.neighbors(mref, "consumes", "in")
            required = 0
            allocated = 0
            for pref in pos:
                po = self.objects[pref]
                for r in po.get("materialRequirements", []):
                    if r["materialId"] == mid:
                        required += r["qty"]
                        allocated += r["allocated"]
                        pos_map[pref] = {
                            "ref": pref, "id": po["id"], "name": po["name"],
                            "dueDate": po["dueDate"], "status": po["status"],
                            "materialId": mid, "required": r["qty"], "allocated": r["allocated"],
                        }
            gap = max(0, required + m.get("safetyStock", 0) - m.get("stockQty", 0))
            materials.append({
                "ref": mref, "id": mid, "name": m["name"], "unit": m.get("unit"),
                "stockQty": m["stockQty"], "safetyStock": m["safetyStock"],
                "required": required, "allocated": allocated, "gap": gap,
                "leadTimeDays": m.get("leadTimeDays"),
            })
            for pref in pos:
                for oref in self.neighbors(pref, "fulfilledBy", "in"):
                    o = self.objects[oref]
                    if oref not in orders_map:
                        orders_map[oref] = {
                            "ref": oref, "id": o["id"], "name": o["name"],
                            "customer": self._name(self._first(oref, "placedBy", "out")),
                            "product": self._name(self._first(oref, "includes", "out")),
                            "qty": o["qty"], "status": o["status"],
                            "promisedDate": o["promisedDate"], "riskLevel": o["riskLevel"],
                            "priority": self.order_priority(oref),
                            "materials": [],
                        }
                    if mid not in orders_map[oref]["materials"]:
                        orders_map[oref]["materials"].append(mid)
        orders = sorted(orders_map.values(), key=lambda x: -x["priority"]["score"])
        return {
            "supplier": sup,
            "materials": materials,
            "affectedProductionOrders": list(pos_map.values()),
            "affectedOrders": orders,
        }

    def recommend_reallocation(self, user: dict, material_id: str) -> dict:
        mref = f"Material:{material_id}"
        if mref not in self.objects:
            raise OntologyError(f"物料不存在: {material_id}")
        rows = []
        for pref in self.neighbors(mref, "consumes", "in"):
            po = self.objects[pref]
            req = next((r for r in po.get("materialRequirements", []) if r["materialId"] == material_id), None)
            if not req:
                continue
            orders = self.neighbors(pref, "fulfilledBy", "in")
            pri = max((self.order_priority(o)["score"] for o in orders), default=0)
            promised = min((self.objects[o]["promisedDate"] for o in orders), default="9999-12-31")
            rows.append({
                "ref": pref, "id": po["id"], "name": po["name"], "priority": pri,
                "promisedDate": promised, "status": po["status"],
                "required": req["qty"], "allocated": req["allocated"],
                "deficit": max(0, req["qty"] - req["allocated"]),
            })
        targets = sorted([r for r in rows if r["deficit"] > 0], key=lambda r: (-r["priority"], r["promisedDate"]))
        donors = sorted([r for r in rows if r["allocated"] > 0], key=lambda r: (r["priority"], r["promisedDate"]))
        remaining = {d["ref"]: d["allocated"] for d in donors}
        options = []
        for t in targets:
            need = t["deficit"]
            for d in donors:
                if d["ref"] == t["ref"]:
                    continue
                lower_priority = d["priority"] < t["priority"] or (
                    d["priority"] == t["priority"] and d["promisedDate"] > t["promisedDate"]
                )
                if not lower_priority:
                    continue
                avail = remaining.get(d["ref"], 0)
                if avail <= 0:
                    continue
                qty = min(need, avail)
                if qty <= 0:
                    continue
                remaining[d["ref"]] = avail - qty
                need -= qty
                options.append({
                    "materialId": material_id,
                    "fromProductionOrderId": d["id"],
                    "toProductionOrderId": t["id"],
                    "quantity": qty,
                    "reason": (
                        f"{t['id']}（优先级 {t['priority']}，承诺 {t['promisedDate']}）"
                        f"高于 {d['id']}（优先级 {d['priority']}，承诺 {d['promisedDate']}），"
                        f"且存在 {t['deficit']} 的分配缺口"
                    ),
                    "impact": {"fromRemaining": remaining[d["ref"]], "toRemainingDeficit": need},
                })
                if need <= 0:
                    break
        return {"materialId": material_id, "options": options, "rows": rows}

    def _owner_people(self, user: dict, ref: str, link_type: str, label: str, source_name: str) -> list[dict]:
        res = []
        for e in self.neighbors(ref, link_type, "out"):
            if not self.can_read(user, e):
                continue
            emp = self.view(user, e)
            res.append({
                "ref": e, "name": emp.get("name"), "title": emp.get("title"),
                "dept": self._name(f"Department:{emp.get('deptId')}"),
                "why": f"{label}：{source_name}",
            })
        return res

    def knowledge_for_order(self, user: dict, order_id: str) -> dict:
        oref = f"Order:{order_id}"
        procs = self.neighbors(oref, "orderProcess", "out")
        policies, docs = [], []
        for p in procs:
            policies += self.neighbors(p, "processGovernedBy", "out")
            docs += self.neighbors(p, "docProcess", "in")
        for prod in self.neighbors(oref, "includes", "out"):
            docs += self.neighbors(prod, "docProduct", "in")
        policies = list(dict.fromkeys(policies))
        docs = list(dict.fromkeys(docs))
        for pol in policies:
            docs += self.neighbors(pol, "docPolicy", "in")
        docs = list(dict.fromkeys(docs))
        terms = []
        for d in docs:
            terms += self.neighbors(d, "docTerm", "out")
        terms = list(dict.fromkeys(terms))
        people = []
        for p in procs:
            people += self._owner_people(user, p, "processOwner", "流程负责人", self._name(p))
        for pol in policies:
            people += self._owner_people(user, pol, "policyOwner", "制度负责人", self._name(pol))
        for d in docs:
            people += self._owner_people(user, d, "docOwner", "文档负责人", self._name(d))
        seen = set()
        uniq_people = []
        for p in people:
            key = (p["ref"], p["why"])
            if key not in seen:
                seen.add(key)
                uniq_people.append(p)
        return {
            "order": self.view(user, oref),
            "processes": [self.view(user, r) for r in procs],
            "policies": [self.view(user, r) for r in policies],
            "documents": [self.view(user, r) for r in docs],
            "terms": [self.view(user, r) for r in terms],
            "people": uniq_people,
        }

    def who_to_ask(self, user: dict, order_id: str) -> list[dict]:
        return self.knowledge_for_order(user, order_id)["people"]

    # -- 场景模拟 -----------------------------------------------------------

    def simulate(self, user: dict, action_name: str, params: dict) -> dict:
        if action_name not in HANDLERS:
            raise OntologyError(f"未定义的动作处理器: {action_name}")
        store = {"objects": copy.deepcopy(self.objects), "links": copy.deepcopy(self.links)}
        result = HANDLERS[action_name](store, params)
        return {
            "action": action_name,
            "params": params,
            "result": result,
            "simulated": True,
            "note": "仅模拟，未修改生产数据",
        }

    # -- 血缘 / 审计读取 ----------------------------------------------------

    def recent_lineage(self, n: int = 5) -> list[dict]:
        return self.lineage_log[-n:]

    def recent_audit(self, n: int = 10) -> list[dict]:
        return self.audit_log[-n:]


# ---------------------------------------------------------------------------
# Action 运行时
# ---------------------------------------------------------------------------

class ActionRuntime:
    def __init__(self, onto: Ontology):
        self.onto = onto

    def _check_role(self, user: dict, roles: list[str], what: str) -> None:
        if not roles:
            return
        if not (set(roles) & set(user.get("roles", []))):
            raise PermissionDenied(
                f"{user['name']} 没有{what}权限（需要角色：{', '.join(roles)}）"
            )

    def _precheck(self, action_name: str, params: dict) -> None:
        store = {"objects": copy.deepcopy(self.onto.objects), "links": copy.deepcopy(self.onto.links)}
        try:
            HANDLERS[action_name](store, params)
        except PreconditionError:
            raise
        except (KeyError, ValueError) as e:
            raise PreconditionError(f"前置条件不满足: {e}")

    def submit(self, user: dict, action_name: str, params: dict, options: list | None = None) -> dict:
        onto = self.onto
        at = onto.action_types.get(action_name)
        if not at:
            raise OntologyError(f"未定义的动作类型: {action_name}")
        self._check_role(user, at.get("submitRoles", []), "提交")
        for p in at.get("params", []):
            if p["name"] not in params:
                raise OntologyError(f"缺少参数: {p['name']}")
        key_tpl = at.get("idempotencyKey", "")
        idem = key_tpl.format(**params) if key_tpl else f"{action_name}:{json.dumps(params, sort_keys=True, ensure_ascii=False)}"
        for req in onto.pending:
            if req.get("idempotencyKey") == idem and req.get("status") in ("pending", "executed"):
                return req
        self._precheck(action_name, params)
        req = {
            "id": f"REQ-{len(onto.pending) + 1:04d}",
            "action": action_name,
            "params": dict(params),
            "options": options or [],
            "submittedBy": user["id"],
            "submittedByName": user["name"],
            "submittedAt": now_iso(),
            "status": "pending" if at.get("requiresApproval") else "executing",
            "idempotencyKey": idem,
        }
        onto.pending.append(req)
        onto._audit(user, "submit", action_name, req["id"], {"params": params})
        onto._save_pending()
        if not at.get("requiresApproval"):
            self._execute(user, req)
        return req

    def approve(self, user: dict, request_id: str) -> dict:
        onto = self.onto
        req = next((r for r in onto.pending if r["id"] == request_id), None)
        if not req:
            raise OntologyError(f"未找到请求 {request_id}")
        if req["status"] != "pending":
            return req
        at = onto.action_types[req["action"]]
        self._check_role(user, at.get("approveRoles", []), "审批")
        req["approvedBy"] = user["id"]
        req["approvedByName"] = user["name"]
        req["approvedAt"] = now_iso()
        onto._audit(user, "approve", req["action"], req["id"], {})
        self._execute(user, req)
        return req

    def reject(self, user: dict, request_id: str, reason: str = "") -> dict:
        onto = self.onto
        req = next((r for r in onto.pending if r["id"] == request_id), None)
        if not req:
            raise OntologyError(f"未找到请求 {request_id}")
        if req["status"] != "pending":
            return req
        at = onto.action_types[req["action"]]
        self._check_role(user, at.get("approveRoles", []), "审批")
        req["status"] = "rejected"
        req["rejectedBy"] = user["id"]
        req["rejectedAt"] = now_iso()
        req["rejectReason"] = reason
        onto._audit(user, "reject", req["action"], req["id"], {"reason": reason})
        onto._save_pending()
        return req

    def _execute(self, user: dict, req: dict) -> dict:
        onto = self.onto
        handler = HANDLERS[req["action"]]
        result = handler({"objects": onto.objects, "links": onto.links}, req["params"])
        req["status"] = "executed"
        req["executedAt"] = now_iso()
        req["executedBy"] = user["id"]
        req["executedByName"] = user["name"]
        req["result"] = result
        onto._writeback(req)
        onto._record_lineage(user, req)
        onto._audit(user, "execute", req["action"], req["id"], {"result": result})
        onto._save_pending()
        return result

# -*- coding: utf-8 -*-
"""冒烟测试：python -m unittest discover -s tests -v"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from engine import Ontology, PermissionDenied, PreconditionError  # noqa: E402


def make_onto() -> Ontology:
    return Ontology(
        os.path.join(BASE, "model", "ontology.json"),
        os.path.join(BASE, "data", "sample.json"),
        os.path.join(BASE, "model", "users.json"),
        state_dir=tempfile.mkdtemp(prefix="onto-test-"),
        reset=True,
    )


class SmokeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.onto = make_onto()
        self.wang = self.onto.users["E003"]
        self.zhao = self.onto.users["E004"]
        self.li = self.onto.users["E002"]
        self.chen = self.onto.users["E005"]

    def test_masking(self) -> None:
        self.assertEqual(self.onto.view(self.wang, "Order:O1001")["amount"], "***")
        self.assertEqual(self.onto.view(self.chen, "Order:O1001")["amount"], 960000)
        self.assertEqual(self.onto.view(self.wang, "Customer:C01")["contactPhone"], "***")
        self.assertEqual(self.onto.view(self.li, "Customer:C01")["contactPhone"], "138-0000-1234")

    def test_search(self) -> None:
        hits = self.onto.search(self.wang, "订单 延期 处理")
        refs = [h["ref"] for h in hits[:2]]
        self.assertIn("Document:DOC01", refs)
        self.assertIn("Process:PR01", refs)

    def test_impact(self) -> None:
        impact = self.onto.impact_analysis(self.wang, "S01")
        self.assertEqual({m["id"] for m in impact["materials"]}, {"M01", "M03"})
        order_ids = [o["id"] for o in impact["affectedOrders"]]
        self.assertIn("O1005", order_ids)
        self.assertIn("O1001", order_ids)
        # 高优先级加急单应排在第一位
        self.assertEqual(order_ids[0], "O1005")
        self.assertNotIn("amount", impact["affectedOrders"][0])

    def test_recommend(self) -> None:
        rec = self.onto.recommend_reallocation(self.wang, "M01")
        self.assertGreaterEqual(len(rec["options"]), 1)
        first = rec["options"][0]
        self.assertEqual(first["fromProductionOrderId"], "PO03")
        self.assertEqual(first["toProductionOrderId"], "PO05")
        self.assertEqual(first["quantity"], 20)

    def test_simulate_no_mutation(self) -> None:
        params = {
            "materialId": "M01",
            "fromProductionOrderId": "PO03",
            "toProductionOrderId": "PO05",
            "quantity": 20,
            "reason": "test",
        }
        self.onto.simulate(self.wang, "ReallocateMaterial", params)
        po03 = self.onto.objects["ProductionOrder:PO03"]
        req = next(r for r in po03["materialRequirements"] if r["materialId"] == "M01")
        self.assertEqual(req["allocated"], 30)

    def test_submit_approve_idempotent(self) -> None:
        params = {
            "materialId": "M01",
            "fromProductionOrderId": "PO03",
            "toProductionOrderId": "PO05",
            "quantity": 20,
            "reason": "test",
        }
        req = self.onto.actions.submit(self.wang, "ReallocateMaterial", params)
        self.assertEqual(req["status"], "pending")
        again = self.onto.actions.submit(self.wang, "ReallocateMaterial", params)
        self.assertEqual(again["id"], req["id"])
        self.assertEqual(len(self.onto.pending), 1)
        with self.assertRaises(PermissionDenied):
            self.onto.actions.approve(self.wang, req["id"])
        done = self.onto.actions.approve(self.zhao, req["id"])
        self.assertEqual(done["status"], "executed")
        po03 = self.onto.objects["ProductionOrder:PO03"]
        po05 = self.onto.objects["ProductionOrder:PO05"]
        self.assertEqual(next(r for r in po03["materialRequirements"] if r["materialId"] == "M01")["allocated"], 10)
        self.assertEqual(next(r for r in po05["materialRequirements"] if r["materialId"] == "M01")["allocated"], 20)
        self.assertEqual(len(self.onto.recent_lineage(1)), 1)

    def test_permission_denied(self) -> None:
        params = {
            "materialId": "M01",
            "fromProductionOrderId": "PO03",
            "toProductionOrderId": "PO05",
            "quantity": 20,
            "reason": "test",
        }
        with self.assertRaises(PermissionDenied):
            self.onto.actions.submit(self.li, "ReallocateMaterial", params)

    def test_precondition(self) -> None:
        params = {
            "materialId": "M01",
            "fromProductionOrderId": "PO03",
            "toProductionOrderId": "PO05",
            "quantity": 999,
            "reason": "test",
        }
        with self.assertRaises(PreconditionError):
            self.onto.actions.submit(self.wang, "ReallocateMaterial", params)

    def test_escalate(self) -> None:
        req = self.onto.actions.submit(
            self.wang, "EscalateOrderRisk",
            {"orderId": "O1005", "level": "high", "reason": "test"},
        )
        self.assertEqual(req["status"], "executed")
        issue_ref = req["result"]["issueRef"]
        self.assertIn(issue_ref, self.onto.objects)
        self.assertEqual(self.onto.objects["Order:O1005"]["riskLevel"], "high")

    def test_knowledge_for_order(self) -> None:
        k = self.onto.knowledge_for_order(self.wang, "O1005")
        self.assertEqual([p["id"] for p in k["processes"]], ["PR01"])
        self.assertIn("POL03", [p["id"] for p in k["policies"]])
        self.assertIn("T02", [t["id"] for t in k["terms"]])
        self.assertTrue(any(p["name"] == "李强" for p in k["people"]))

    def test_persisted_state(self) -> None:
        params = {
            "materialId": "M01",
            "fromProductionOrderId": "PO03",
            "toProductionOrderId": "PO05",
            "quantity": 20,
            "reason": "test",
        }
        self.onto.actions.submit(self.wang, "ReallocateMaterial", params)
        # 重新加载同一 state_dir，待办请求应仍在
        onto2 = Ontology(
            os.path.join(BASE, "model", "ontology.json"),
            os.path.join(BASE, "data", "sample.json"),
            os.path.join(BASE, "model", "users.json"),
            state_dir=self.onto.state_dir,
            reset=False,
        )
        self.assertEqual(len(onto2.pending), 1)


if __name__ == "__main__":
    unittest.main()

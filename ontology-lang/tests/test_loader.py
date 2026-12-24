# -*- coding: utf-8 -*-
"""ontology-lang 加载器测试。"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from ontology_lang import PackLoadError, load_pack  # noqa: E402

EXAMPLE = BASE / "examples" / "minimal"


class LoaderTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ontology-lang-test-")
        self.tmp = Path(self._tmp.name)
        self.pack_dir = self.tmp / "pack"
        shutil.copytree(EXAMPLE, self.pack_dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_load_minimal_pack(self) -> None:
        pack = load_pack(self.pack_dir)
        self.assertEqual(pack.meta.api_name, "minimal-demo")
        self.assertEqual(pack.meta.version, "0.1.0")
        self.assertEqual(pack.meta.ontology_version, 2)
        self.assertEqual(pack.meta.owner, "示例组")
        self.assertEqual(set(pack.object_types), {"Supplier", "Material"})
        self.assertIn("supplies", pack.link_types)
        self.assertIn("SuspendSupplier", pack.action_types)
        self.assertIn("supplier_risk", pack.functions)
        self.assertEqual([p["id"] for p in pack.policies], ["pol-supplier-read"])
        self.assertEqual(len(pack.bindings), 2)
        self.assertEqual(pack.source_dir, self.pack_dir.resolve())

    def test_load_by_pack_file(self) -> None:
        pack = load_pack(self.pack_dir / "pack.yaml")
        self.assertEqual(pack.meta.api_name, "minimal-demo")

    def test_missing_pack_yaml(self) -> None:
        (self.pack_dir / "pack.yaml").unlink()
        with self.assertRaises(PackLoadError) as ctx:
            load_pack(self.pack_dir)
        self.assertIn("pack.yaml", str(ctx.exception))

    def test_missing_meta_field(self) -> None:
        meta = (self.pack_dir / "pack.yaml").read_text(encoding="utf-8")
        (self.pack_dir / "pack.yaml").write_text(
            meta.replace("version: 0.1.0\n", ""), encoding="utf-8"
        )
        with self.assertRaises(PackLoadError) as ctx:
            load_pack(self.pack_dir)
        self.assertIn("version", str(ctx.exception))

    def test_unsupported_ontology_version(self) -> None:
        meta = (self.pack_dir / "pack.yaml").read_text(encoding="utf-8")
        (self.pack_dir / "pack.yaml").write_text(
            meta.replace("ontologyVersion: 2", "ontologyVersion: 1"), encoding="utf-8"
        )
        with self.assertRaises(PackLoadError) as ctx:
            load_pack(self.pack_dir)
        self.assertIn("ontologyVersion", str(ctx.exception))

    def test_duplicate_object_name(self) -> None:
        (self.pack_dir / "objects" / "supplier-copy.yaml").write_text(
            "apiName: Supplier\nprimaryKey: supplierId\n", encoding="utf-8"
        )
        with self.assertRaises(PackLoadError) as ctx:
            load_pack(self.pack_dir)
        self.assertIn("重复", str(ctx.exception))
        self.assertIn("Supplier", str(ctx.exception))

    def test_duplicate_policy_id(self) -> None:
        (self.pack_dir / "security" / "duplicate.yaml").write_text(
            "policies:\n  - id: pol-supplier-read\n    effect: deny\n", encoding="utf-8"
        )
        with self.assertRaises(PackLoadError) as ctx:
            load_pack(self.pack_dir)
        self.assertIn("pol-supplier-read", str(ctx.exception))

    def test_malformed_yaml(self) -> None:
        (self.pack_dir / "objects" / "broken.yaml").write_text(
            "apiName: [unclosed\n", encoding="utf-8"
        )
        with self.assertRaises(PackLoadError) as ctx:
            load_pack(self.pack_dir)
        self.assertIn("YAML 解析失败", str(ctx.exception))

    def test_entry_missing_name(self) -> None:
        (self.pack_dir / "actions" / "nameless.yaml").write_text(
            "displayName: 无名称动作\n", encoding="utf-8"
        )
        with self.assertRaises(PackLoadError) as ctx:
            load_pack(self.pack_dir)
        self.assertIn("apiName", str(ctx.exception))

    def test_list_and_wrapper_formats(self) -> None:
        (self.pack_dir / "objects" / "extra.yaml").write_text(
            "- apiName: Order\n  primaryKey: orderId\n"
            "- apiName: Customer\n  primaryKey: customerId\n",
            encoding="utf-8",
        )
        pack = load_pack(self.pack_dir)
        self.assertIn("Order", pack.object_types)
        self.assertIn("Customer", pack.object_types)


if __name__ == "__main__":
    unittest.main()

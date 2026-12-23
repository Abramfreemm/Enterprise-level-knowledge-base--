# -*- coding: utf-8 -*-
"""授权码与状态存储单元测试。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from license import (  # noqa: E402
    LicenseError,
    decode_request,
    generate_keypair,
    load_private_key,
    load_public_key,
    make_authorization_payload,
    make_request,
    sign_code,
    verify_authorization,
)
from state_store import StateStore, StateTampered  # noqa: E402


class LicenseTest(unittest.TestCase):
    def setUp(self) -> None:
        priv_pem, pub_pem = generate_keypair()
        self.priv = load_private_key(priv_pem)
        self.pub = load_public_key(pub_pem)
        self.machine = "a" * 32

    def _code(self, **kwargs):
        payload = make_authorization_payload(
            machine=self.machine, current="lib-a", target="lib-b", days=7, **kwargs
        )
        return sign_code(self.priv, payload), payload

    def test_sign_and_verify(self) -> None:
        code, payload = self._code()
        out = verify_authorization(self.pub, code, machine=self.machine, current_industry="lib-a")
        self.assertEqual(out["to"], "lib-b")
        self.assertEqual(out["nonce"], payload["nonce"])

    def test_tampered_code(self) -> None:
        code, _ = self._code()
        parts = code.split(".")
        parts[1] = parts[1][:-2] + ("AA" if not parts[1].endswith("AA") else "BB")
        with self.assertRaises(LicenseError):
            verify_authorization(self.pub, ".".join(parts), machine=self.machine, current_industry="lib-a")

    def test_wrong_machine(self) -> None:
        code, _ = self._code()
        with self.assertRaises(LicenseError):
            verify_authorization(self.pub, code, machine="b" * 32, current_industry="lib-a")

    def test_wrong_current_industry(self) -> None:
        code, _ = self._code()
        with self.assertRaises(LicenseError):
            verify_authorization(self.pub, code, machine=self.machine, current_industry="lib-x")

    def test_expired(self) -> None:
        now = int(time.time())
        payload = make_authorization_payload(
            machine=self.machine, current="lib-a", target="lib-b", days=1, now=now - 3 * 86400
        )
        code = sign_code(self.priv, payload)
        with self.assertRaises(LicenseError):
            verify_authorization(self.pub, code, machine=self.machine, current_industry="lib-a", now=now)

    def test_used_nonce(self) -> None:
        code, payload = self._code()
        with self.assertRaises(LicenseError):
            verify_authorization(
                self.pub, code, machine=self.machine, current_industry="lib-a",
                used_nonces=[payload["nonce"]],
            )

    def test_wrong_key(self) -> None:
        _, other_pub_pem = generate_keypair()
        other_pub = load_public_key(other_pub_pem)
        code, _ = self._code()
        with self.assertRaises(LicenseError):
            verify_authorization(other_pub, code, machine=self.machine, current_industry="lib-a")

    def test_request_roundtrip(self) -> None:
        req = make_request(self.machine, "lib-a", "lib-b")
        payload = decode_request(req["code"])
        self.assertEqual(payload["machine"], self.machine)
        self.assertEqual(payload["from"], "lib-a")
        self.assertEqual(payload["to"], "lib-b")

    def test_recovery_wildcards(self) -> None:
        payload = make_authorization_payload(machine=self.machine, current="*", target="*", days=1)
        code = sign_code(self.priv, payload)
        out = verify_authorization(self.pub, code, machine=self.machine, current_industry=None)
        self.assertEqual(out["to"], "*")


class StateStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="ikf-test-")
        self.machine = "c" * 32
        self.store = StateStore(
            self.tmp, machine=self.machine, user_dir=os.path.join(self.tmp, "user"), use_registry=False
        )

    def test_save_load(self) -> None:
        self.assertIsNone(self.store.load())
        self.store.save({"v": 1, "status": "locked", "industry": "lib-a", "usedNonces": []})
        loaded = self.store.load()
        self.assertEqual(loaded["industry"], "lib-a")

    def test_tamper_detected(self) -> None:
        self.store.save({"v": 1, "status": "locked", "industry": "lib-a", "usedNonces": []})
        path = os.path.join(self.tmp, "state", "lock.json")
        with open(path, encoding="utf-8") as f:
            env = json.load(f)
        env["payload"]["industry"] = "lib-b"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(env, f, ensure_ascii=False)
        with self.assertRaises(StateTampered):
            self.store.load()

    def test_copy_mismatch_detected(self) -> None:
        self.store.save({"v": 1, "status": "locked", "industry": "lib-a", "usedNonces": []})
        user_path = os.path.join(self.tmp, "user", "state.json")
        with open(user_path, encoding="utf-8") as f:
            env = json.load(f)
        env["payload"]["industry"] = "lib-b"
        # 重新用当前密钥封装，使其自身校验通过，但与 app 副本不一致
        import hashlib
        import hmac

        from license import canonical

        body = canonical(env["payload"])
        env["mac"] = hmac.new(
            hashlib.sha256(("ikf-state-key-v1|" + self.machine).encode()).digest(), body, hashlib.sha256
        ).hexdigest()
        with open(user_path, "w", encoding="utf-8") as f:
            json.dump(env, f, ensure_ascii=False)
        with self.assertRaises(StateTampered):
            self.store.load()


if __name__ == "__main__":
    unittest.main()

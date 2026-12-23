# -*- coding: utf-8 -*-
"""锁定状态存储。

本地状态不是安全边界，而是「防误改 + 防随意篡改」的治理锁：
- 状态用 HMAC 保护（密钥由机器指纹派生），并保存到多个位置（应用目录、用户目录、Windows 注册表）。
- 副本不一致或校验失败时判定为 tampered，需要管理员授权码恢复。
- 局限：拥有本机完全控制权的用户可以删除所有副本或修改源码；真正的强控制请使用在线授权服务。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from typing import Any

from license import canonical, machine_id


class StateTampered(Exception):
    """状态被修改或副本不一致。"""


class StateStore:
    def __init__(
        self,
        app_dir: str,
        machine: str | None = None,
        user_dir: str | None = None,
        use_registry: bool = True,
    ):
        self.machine = machine or machine_id()
        self.app_file = os.path.join(app_dir, "state", "lock.json")
        if user_dir is None:
            if os.name == "nt":
                base = os.environ.get("APPDATA") or os.path.expanduser("~")
                user_dir = os.path.join(base, "IndustryKB")
            else:
                user_dir = os.path.join(os.path.expanduser("~"), ".industrykb")
        self.user_file = os.path.join(user_dir, "state.json")
        self.use_registry = bool(use_registry) and os.name == "nt"
        self.key = hashlib.sha256(("ikf-state-key-v1|" + self.machine).encode("utf-8")).digest()

    # -- 封装 -------------------------------------------------------------

    def _seal(self, payload: dict) -> dict:
        payload = dict(payload)
        payload["machine"] = self.machine
        body = canonical(payload)
        mac = hmac.new(self.key, body, hashlib.sha256).hexdigest()
        return {"payload": payload, "mac": mac}

    def _open(self, envelope: Any) -> dict:
        if not isinstance(envelope, dict) or "payload" not in envelope or "mac" not in envelope:
            raise StateTampered("状态文件结构异常")
        payload = envelope["payload"]
        if not isinstance(payload, dict):
            raise StateTampered("状态内容异常")
        body = canonical(payload)
        expect = hmac.new(self.key, body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(str(envelope["mac"]), expect):
            raise StateTampered("状态校验失败（可能被修改）")
        if payload.get("machine") != self.machine:
            raise StateTampered("状态与当前机器不匹配")
        return payload

    # -- 读取各副本 -------------------------------------------------------

    def _read_file(self, path: str) -> dict | None:
        if not os.path.exists(path):
            return None
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception as exc:  # noqa: BLE001
            raise StateTampered(f"状态文件损坏: {exc}") from exc

    def _read_registry(self) -> dict | None:
        if not self.use_registry:
            return None
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\IndustryKB") as key:
                val, _ = winreg.QueryValueEx(key, "State")
            return json.loads(val)
        except FileNotFoundError:
            return None
        except Exception as exc:  # noqa: BLE001
            raise StateTampered(f"注册表状态损坏: {exc}") from exc

    def load(self) -> dict | None:
        found: list[tuple[str, Any]] = []
        for name, path in (("app", self.app_file), ("user", self.user_file)):
            env = self._read_file(path)
            if env is not None:
                found.append((name, env))
        env = self._read_registry()
        if env is not None:
            found.append(("registry", env))
        if not found:
            return None
        payloads = [(name, self._open(env)) for name, env in found]
        first_name, first = payloads[0]
        for name, payload in payloads[1:]:
            if canonical(payload) != canonical(first):
                raise StateTampered(f"状态副本不一致（{first_name} 与 {name}）")
        return first

    # -- 保存 -------------------------------------------------------------

    def save(self, payload: dict) -> None:
        envelope = self._seal(payload)
        written = 0
        for path in (self.user_file, self.app_file):
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(envelope, f, ensure_ascii=False, indent=2)
                os.replace(tmp, path)
                written += 1
            except OSError:
                continue
        if self.use_registry:
            try:
                import winreg

                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\IndustryKB") as key:
                    winreg.SetValueEx(key, "State", 0, winreg.REG_SZ, json.dumps(envelope, ensure_ascii=False))
                written += 1
            except OSError:
                pass
        if written == 0:
            raise OSError("无法写入任何状态位置")

    def clear(self) -> None:
        for path in (self.app_file, self.user_file):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass
        if self.use_registry:
            try:
                import winreg

                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\IndustryKB", 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, "State")
            except OSError:
                pass

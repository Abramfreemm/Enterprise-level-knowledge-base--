# -*- coding: utf-8 -*-
"""行业知识库框架 · 授权码核心（Ed25519 非对称签名）。

设计要点：
- 管理员持有私钥；客户端只内置公钥。授权码无法被伪造。
- 授权码绑定机器指纹、当前行业、目标行业、有效期与一次性 nonce。
- 离线可验证，不依赖服务器；开源免费（cryptography，Apache-2.0/BSD）。

码格式：
    申请码（用户 → 管理员）：REQ1.<base64url(payload_json)>
    授权码（管理员 → 用户）：IKF1.<base64url(payload_json)>.<base64url(signature)>
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import time
import uuid
from typing import Any

CODE_PREFIX = "IKF1"
REQ_PREFIX = "REQ1"
APP_VERSION = "1.0.0"


class LicenseError(Exception):
    """授权码错误。"""


# ---------------------------------------------------------------------------
# 编码工具
# ---------------------------------------------------------------------------

def b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _b64url_decode_json(text: str) -> dict:
    try:
        return json.loads(b64d(text).decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise LicenseError(f"码内容无法解析: {exc}") from exc


# ---------------------------------------------------------------------------
# 机器指纹
# ---------------------------------------------------------------------------

def machine_id() -> str:
    """返回 32 位十六进制机器指纹（SHA-256 截断），不暴露原始机器信息。"""
    raw = ""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                raw, _ = winreg.QueryValueEx(key, "MachineGuid")
        except Exception:  # noqa: BLE001
            raw = ""
    if not raw:
        try:
            raw = f"{platform.node()}|{uuid.getnode()}|{platform.machine()}"
        except Exception:  # noqa: BLE001
            raw = platform.node()
    return hashlib.sha256(("ikf-machine-v1|" + str(raw)).encode("utf-8")).hexdigest()[:32]


# ---------------------------------------------------------------------------
# Ed25519 密钥与签名
# ---------------------------------------------------------------------------

def generate_keypair(password: str | None = None) -> tuple[bytes, bytes]:
    """生成 Ed25519 密钥对，返回 (private_pem, public_pem)。"""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    private_key = Ed25519PrivateKey.generate()
    if password:
        enc = serialization.BestAvailableEncryption(password.encode("utf-8"))
    else:
        enc = serialization.NoEncryption()
    private_pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        enc,
    )
    public_pem = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def load_private_key(pem: bytes, password: str | None = None):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    return serialization.load_pem_private_key(
        pem,
        password=password.encode("utf-8") if password else None,
    )


def load_public_key(pem: bytes):
    from cryptography.hazmat.primitives import serialization

    key = serialization.load_pem_public_key(pem)
    if not hasattr(key, "verify"):
        raise LicenseError("不是 Ed25519 公钥")
    return key


def public_key_fingerprint(public_pem: bytes) -> str:
    return hashlib.sha256(public_pem).hexdigest()[:16]


def sign_code(private_key, payload: dict) -> str:
    payload_b64 = b64e(canonical(payload))
    msg = f"{CODE_PREFIX}.{payload_b64}".encode("ascii")
    sig = private_key.sign(msg)
    return f"{CODE_PREFIX}.{payload_b64}.{b64e(sig)}"


def verify_code(public_key, code: str) -> dict:
    """验证签名并返回 payload；失败抛出 LicenseError。"""
    from cryptography.exceptions import InvalidSignature

    code = (code or "").strip()
    parts = code.split(".")
    if len(parts) != 3 or parts[0] != CODE_PREFIX:
        raise LicenseError("授权码格式不正确（应为 IKF1.内容.签名）")
    msg = f"{CODE_PREFIX}.{parts[1]}".encode("ascii")
    try:
        public_key.verify(b64d(parts[2]), msg)
    except (InvalidSignature, ValueError) as exc:
        raise LicenseError("授权码签名校验失败") from exc
    payload = _b64url_decode_json(parts[1])
    if not isinstance(payload, dict):
        raise LicenseError("授权码内容不是对象")
    return payload


# ---------------------------------------------------------------------------
# 申请码（不签名，仅用于向管理员传递请求）
# ---------------------------------------------------------------------------

def make_request(machine: str, current: str, requested: str, note: str = "") -> dict:
    payload = {
        "v": 1,
        "typ": "change_request",
        "machine": machine,
        "from": current,
        "to": requested,
        "iat": int(time.time()),
        "app": APP_VERSION,
        "note": note,
    }
    code = f"{REQ_PREFIX}." + b64e(canonical(payload))
    return {"payload": payload, "code": code}


def decode_request(code: str) -> dict:
    code = (code or "").strip()
    parts = code.split(".")
    if len(parts) != 2 or parts[0] != REQ_PREFIX:
        raise LicenseError("申请码格式不正确（应为 REQ1.内容）")
    payload = _b64url_decode_json(parts[1])
    if payload.get("typ") != "change_request":
        raise LicenseError("不是变更申请码")
    return payload


# ---------------------------------------------------------------------------
# 授权码校验（客户端）
# ---------------------------------------------------------------------------

MAX_VALID_DAYS = 90
CLOCK_SKEW = 300


def verify_authorization(
    public_key,
    code: str,
    *,
    machine: str,
    current_industry: str | None,
    used_nonces: list[str] | None = None,
    now: int | None = None,
) -> dict:
    """校验变更授权码。

    - 签名必须有效
    - 机器必须一致
    - 当前行业必须匹配（允许 from == "*" 用于异常恢复）
    - 未过期、未使用过
    - 有效期不超过 MAX_VALID_DAYS 天
    """
    now = int(now if now is not None else time.time())
    payload = verify_code(public_key, code)
    if payload.get("v") != 1 or payload.get("typ") != "change_industry":
        raise LicenseError("授权码类型不正确")
    if payload.get("machine") != machine:
        raise LicenseError("授权码与本机机器指纹不匹配")
    frm = payload.get("from", "")
    if frm != "*" and frm != current_industry:
        raise LicenseError("授权码的当前行业与本机锁定行业不匹配")
    iat = int(payload.get("iat", 0))
    exp = int(payload.get("exp", 0))
    if exp <= now:
        raise LicenseError("授权码已过期")
    if iat - CLOCK_SKEW > now:
        raise LicenseError("授权码生效时间晚于当前时间")
    if exp - iat > MAX_VALID_DAYS * 86400:
        raise LicenseError("授权码有效期超过允许上限")
    nonce = payload.get("nonce", "")
    if not nonce:
        raise LicenseError("授权码缺少一次性标识")
    if used_nonces and nonce in used_nonces:
        raise LicenseError("授权码已使用过（防重放）")
    return payload


def make_authorization_payload(
    *,
    machine: str,
    current: str,
    target: str,
    days: int = 7,
    note: str = "",
    nonce: str | None = None,
    now: int | None = None,
) -> dict:
    now = int(now if now is not None else time.time())
    days = max(1, min(int(days), MAX_VALID_DAYS))
    return {
        "v": 1,
        "typ": "change_industry",
        "machine": machine,
        "from": current,
        "to": target,
        "iat": now,
        "exp": now + days * 86400,
        "nonce": nonce or uuid.uuid4().hex,
        "note": note,
        "iss": "admin",
    }


def describe_payload(payload: dict) -> str:
    lines = []
    for key in ("v", "typ", "machine", "from", "to", "iat", "exp", "nonce", "note", "iss", "app"):
        if key in payload:
            val = payload[key]
            if key in ("iat", "exp"):
                val = f"{val} ({time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(int(val)))})"
            lines.append(f"  {key}: {val}")
    return "\n".join(lines)

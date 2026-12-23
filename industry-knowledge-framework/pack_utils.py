# -*- coding: utf-8 -*-
"""行业包摘要与签名工具（构建端与客户端共用）。"""
from __future__ import annotations

import hashlib
import json


def _canon(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def compute_pack_digest(pack_id: str, scenes: list) -> str:
    return hashlib.sha256(_canon({"id": pack_id, "scenes": scenes})).hexdigest()


def manifest_signing_message(manifest: dict) -> bytes:
    return _canon({
        "id": manifest.get("id"),
        "name": manifest.get("name"),
        "digest": manifest.get("digest"),
        "version": manifest.get("version"),
    })

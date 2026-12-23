# -*- coding: utf-8 -*-
"""行业知识库框架 · 本地服务（仅监听 127.0.0.1）。

启动：
    python app.py
默认地址：http://127.0.0.1:8765
"""
from __future__ import annotations

import datetime as _dt
import json
import mimetypes
import os
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from license import (  # noqa: E402
    APP_VERSION,
    LicenseError,
    b64d,
    load_public_key,
    machine_id,
    make_request,
    public_key_fingerprint,
    verify_authorization,
)
from pack_utils import compute_pack_digest, manifest_signing_message  # noqa: E402
from state_store import StateStore, StateTampered  # noqa: E402

PACKS_DIR = BASE / "packs"
WEB_DIR = BASE / "web"
PUBLIC_KEY_PATH = BASE / "public_key.pem"
HOST = os.environ.get("IKF_HOST", "127.0.0.1")
PORT = int(os.environ.get("IKF_PORT", "8765"))

STATE_LOCK = threading.Lock()
APP_STATE_DIR = Path(os.environ.get("IKF_STATE_DIR", str(BASE)))
USER_STATE_DIR = os.environ.get("IKF_USER_STATE_DIR") or None
USE_REGISTRY = os.environ.get("IKF_NO_REGISTRY", "") != "1"
STORE = StateStore(str(APP_STATE_DIR), user_dir=USER_STATE_DIR, use_registry=USE_REGISTRY)

MACHINE = machine_id()

PUBLIC_PEM = PUBLIC_KEY_PATH.read_bytes() if PUBLIC_KEY_PATH.exists() else None
PUBLIC_KEY = load_public_key(PUBLIC_PEM) if PUBLIC_PEM else None
PUBLIC_FP = public_key_fingerprint(PUBLIC_PEM) if PUBLIC_PEM else None


def load_index() -> dict:
    p = PACKS_DIR / "index.json"
    if not p.exists():
        return {"packs": [], "groups": [], "count": 0}
    return json.loads(p.read_text(encoding="utf-8"))


INDEX = load_index()
PACK_BY_ID = {p["id"]: p for p in INDEX.get("packs", [])}


class PackIntegrityError(Exception):
    pass


def iso_now() -> str:
    return _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=8))).isoformat(timespec="seconds")


def industry_info(pid: str | None) -> dict | None:
    if not pid:
        return None
    p = PACK_BY_ID.get(pid)
    if not p:
        return {"id": pid, "name": pid, "group": "", "sceneCount": 0}
    return {"id": p["id"], "name": p["name"], "group": p["group"], "sceneCount": p.get("sceneCount", 0)}


def verify_pack(pid: str) -> tuple[dict, list]:
    pack_dir = PACKS_DIR / pid
    manifest_path = pack_dir / "manifest.json"
    scenes_path = pack_dir / "scenes.json"
    if not manifest_path.exists() or not scenes_path.exists():
        raise PackIntegrityError("行业包文件不完整")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    scenes = json.loads(scenes_path.read_text(encoding="utf-8"))
    digest = compute_pack_digest(pid, scenes)
    if digest != manifest.get("digest"):
        raise PackIntegrityError("行业包内容被修改（摘要不一致）")
    if manifest.get("sig"):
        if PUBLIC_KEY is None:
            raise PackIntegrityError("缺少公钥，无法校验行业包签名")
        try:
            PUBLIC_KEY.verify(b64d(manifest["sig"]), manifest_signing_message(manifest))
        except Exception as exc:  # noqa: BLE001
            raise PackIntegrityError("行业包签名校验失败") from exc
    return manifest, scenes


def safe_state():
    try:
        return STORE.load(), None
    except StateTampered as exc:
        return None, str(exc)


def state_payload() -> dict:
    with STATE_LOCK:
        st, err = safe_state()
        base = {
            "machine": MACHINE,
            "machineShort": MACHINE[:10],
            "publicKeyFingerprint": PUBLIC_FP,
            "appVersion": APP_VERSION,
        }
        if err:
            return {**base, "status": "tampered", "error": err, "industry": None, "industryId": None}
        if st is None:
            return {**base, "status": "fresh", "industry": None, "industryId": None}
        status = st.get("status", "locked")
        # 选择授权过期：恢复到之前的锁定行业，或回到未选择状态
        if status == "choosing" and st.get("unlockExpires") and time.time() > int(st["unlockExpires"]):
            prev = st.get("previousIndustry")
            if prev:
                st = {**st, "status": "locked", "industry": prev}
            else:
                st = {"v": 1, "status": "fresh", "industry": None, "usedNonces": st.get("usedNonces", [])}
            st.pop("unlockExpires", None)
            st.pop("previousIndustry", None)
            STORE.save(st)
            status = st.get("status", "fresh")
        return {
            **base,
            "status": status,
            "industry": industry_info(st.get("industry")),
            "industryId": st.get("industry"),
            "selectedAt": st.get("selectedAt"),
            "unlockExpires": st.get("unlockExpires"),
            "usedNonceCount": len(st.get("usedNonces", [])),
        }


def do_select(pid: str) -> tuple[int, dict]:
    with STATE_LOCK:
        st, err = safe_state()
        if err:
            return 409, {"error": "锁定状态异常，请先使用管理员授权码恢复", "code": "TAMPERED"}
        if st and st.get("status") == "locked":
            return 403, {"error": "行业已锁定，变更需要管理员授权码", "code": "LOCKED"}
        if st and st.get("status") == "choosing" and st.get("unlockExpires") and time.time() > int(st["unlockExpires"]):
            return 403, {"error": "管理员授权已过期，请重新申请", "code": "EXPIRED"}
        if pid not in PACK_BY_ID:
            return 404, {"error": "行业不存在", "code": "NOT_FOUND"}
        try:
            manifest, _ = verify_pack(pid)
        except PackIntegrityError as exc:
            return 409, {"error": str(exc), "code": "PACK_TAMPERED"}
        new = {
            "v": 1,
            "status": "locked",
            "industry": pid,
            "selectedAt": iso_now(),
            "packDigest": manifest["digest"],
            "usedNonces": (st or {}).get("usedNonces", []),
        }
        STORE.save(new)
    return 200, state_payload()


def do_request_change(body: dict) -> tuple[int, dict]:
    with STATE_LOCK:
        st, err = safe_state()
        if err:
            req = make_request(MACHINE, "*", "*", str(body.get("note") or "state recovery")[:120])
            return 200, {
                "requestCode": req["code"],
                "payload": req["payload"],
                "current": None,
                "target": None,
                "recovery": True,
            }
        if not st or st.get("status") != "locked":
            return 403, {"error": "当前未处于锁定状态", "code": "NOT_LOCKED"}
        to = (body.get("to") or "*").strip()
        if to != "*" and to not in PACK_BY_ID:
            return 404, {"error": "目标行业不存在", "code": "NOT_FOUND"}
        req = make_request(MACHINE, st.get("industry"), to, str(body.get("note") or "")[:120])
        return 200, {
            "requestCode": req["code"],
            "payload": req["payload"],
            "current": industry_info(st.get("industry")),
            "target": industry_info(to) if to != "*" else None,
        }


def do_unlock(body: dict) -> tuple[int, dict]:
    code = str(body.get("code") or "").strip()
    if not code:
        return 400, {"error": "请输入授权码", "code": "EMPTY"}
    if PUBLIC_KEY is None:
        return 500, {"error": "未配置 public_key.pem，无法校验授权码", "code": "NO_PUBLIC_KEY"}
    with STATE_LOCK:
        st, err = safe_state()
        if err:
            st, current, used = None, None, []
        else:
            current = (st or {}).get("industry")
            used = (st or {}).get("usedNonces", [])
        try:
            payload = verify_authorization(
                PUBLIC_KEY, code,
                machine=MACHINE, current_industry=current, used_nonces=used,
            )
        except LicenseError as exc:
            return 400, {"error": str(exc), "code": "INVALID_CODE"}
        to = str(payload.get("to") or "")
        if to != "*" and to not in PACK_BY_ID:
            return 404, {"error": "授权码中的目标行业不存在", "code": "NOT_FOUND"}
        new_used = (list(used) + [payload["nonce"]])[-500:]
        if to == "*":
            prev = current if current else None
            new = {
                "v": 1,
                "status": "choosing",
                "industry": prev,
                "previousIndustry": prev,
                "unlockExpires": int(time.time()) + 3600,
                "usedNonces": new_used,
                "selectedAt": (st or {}).get("selectedAt"),
            }
        else:
            try:
                manifest, _ = verify_pack(to)
            except PackIntegrityError as exc:
                return 409, {"error": str(exc), "code": "PACK_TAMPERED"}
            new = {
                "v": 1,
                "status": "locked",
                "industry": to,
                "selectedAt": iso_now(),
                "packDigest": manifest["digest"],
                "usedNonces": new_used,
            }
        STORE.save(new)
        summary = {k: payload.get(k) for k in ("from", "to", "note", "exp", "nonce")}
    return 200, {"message": "授权通过", "payload": summary, "state": state_payload()}


def kb_payload() -> tuple[int, dict]:
    with STATE_LOCK:
        st, err = safe_state()
    if err:
        return 409, {"error": "锁定状态异常", "code": "TAMPERED"}
    if not st or st.get("status") != "locked":
        return 403, {"error": "尚未锁定行业", "code": "NOT_LOCKED"}
    pid = st.get("industry")
    try:
        manifest, scenes = verify_pack(pid)
    except PackIntegrityError as exc:
        return 409, {"error": str(exc), "code": "PACK_TAMPERED"}
    return 200, {
        "manifest": manifest,
        "scenes": scenes,
        "packBase": f"/pack/{urllib.parse.quote(pid)}/",
        "workbench": (
            f"/pack/{urllib.parse.quote(pid)}/{urllib.parse.quote(manifest['workbench'])}"
            if manifest.get("workbench") else None
        ),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "IndustryKB/" + APP_VERSION

    def log_message(self, fmt, *args):  # noqa: D401
        if os.environ.get("IKF_VERBOSE"):
            super().log_message(fmt, *args)

    # -- 响应工具 ---------------------------------------------------------

    def send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, path: Path, download: bool = False) -> None:
        if not path.is_file():
            self.send_json(404, {"error": "文件不存在"})
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def serve_static(self, path: str) -> None:
        if path in ("/", ""):
            path = "/index.html"
        name = path.lstrip("/")
        if "/" in name or ".." in name:
            self.send_json(404, {"error": "not found"})
            return
        self.send_file(WEB_DIR / name)

    def serve_pack_file(self, path: str) -> None:
        rest = path[len("/pack/"):]
        if "/" not in rest:
            self.send_json(404, {"error": "not found"})
            return
        pid_enc, rel_enc = rest.split("/", 1)
        pid = urllib.parse.unquote(pid_enc)
        rel = urllib.parse.unquote(rel_enc)
        with STATE_LOCK:
            st, err = safe_state()
        if err or not st or st.get("status") != "locked" or st.get("industry") != pid:
            self.send_json(403, {"error": "该行业包未解锁"})
            return
        raw_root = (PACKS_DIR / pid / "raw").resolve()
        target = (raw_root / rel).resolve()
        try:
            target.relative_to(raw_root)
        except ValueError:
            self.send_json(403, {"error": "非法路径"})
            return
        self.send_file(target)

    def read_json_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            body = json.loads(raw.decode("utf-8") or "{}")
            return body if isinstance(body, dict) else {}
        except Exception:  # noqa: BLE001
            return {}

    # -- 路由 -------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/state":
            self.send_json(200, state_payload())
        elif path == "/api/industries":
            self.send_json(200, INDEX)
        elif path == "/api/kb":
            status, payload = kb_payload()
            self.send_json(status, payload)
        elif path.startswith("/api/"):
            self.send_json(404, {"error": "unknown api"})
        elif path.startswith("/pack/"):
            self.serve_pack_file(path)
        else:
            self.serve_static(path)

    def do_POST(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        body = self.read_json_body()
        if path == "/api/select":
            status, payload = do_select(str(body.get("industry") or "").strip())
            self.send_json(status, payload)
        elif path == "/api/request-change":
            status, payload = do_request_change(body)
            self.send_json(status, payload)
        elif path == "/api/unlock":
            status, payload = do_unlock(body)
            self.send_json(status, payload)
        else:
            self.send_json(404, {"error": "unknown api"})


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    if not PACK_BY_ID:
        print("警告：packs/index.json 为空，请先运行 python build_library.py 构建行业包。")
    if PUBLIC_KEY is None:
        print("警告：未找到 public_key.pem，授权码校验不可用。请先运行管理员工具 keygen。")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print("=" * 64)
    print("  行业知识库框架已启动")
    print(f"  访问地址：http://{HOST}:{PORT}")
    print(f"  机器指纹：{MACHINE}（前 10 位：{MACHINE[:10]}）")
    print(f"  公钥指纹：{PUBLIC_FP or '未配置'}")
    print(f"  状态目录：{APP_STATE_DIR}（另存用户目录与注册表）")
    print("=" * 64)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")


if __name__ == "__main__":
    main()

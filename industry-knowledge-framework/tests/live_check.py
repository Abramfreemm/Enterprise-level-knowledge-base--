# -*- coding: utf-8 -*-
"""端到端联调：启动本地服务，验证选择/锁定/授权变更/防重放/状态篡改恢复。

运行：
    python tests/live_check.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from license import (  # noqa: E402
    decode_request,
    load_private_key,
    make_authorization_payload,
    sign_code,
)

PORT = 8799
BASE_URL = f"http://127.0.0.1:{PORT}"
ADMIN_PASS = os.environ.get("IKF_ADMIN_PASSPHRASE", "ikf-admin-2026")


def http(method: str, path: str, body: dict | None = None):
    data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8") if method == "POST" else None
    req = urllib.request.Request(BASE_URL + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def wait_server(timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            status, _ = http("GET", "/api/state")
            if status == 200:
                return
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
    raise RuntimeError("服务未能启动")


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    state_dir = tempfile.mkdtemp(prefix="ikf-live-")
    env = os.environ.copy()
    env.update({
        "IKF_STATE_DIR": state_dir,
        "IKF_USER_STATE_DIR": os.path.join(state_dir, "user"),
        "IKF_NO_REGISTRY": "1",
        "IKF_PORT": str(PORT),
        "PYTHONIOENCODING": "utf-8",
    })
    proc = subprocess.Popen(
        [sys.executable, os.path.join(BASE, "app.py")],
        cwd=BASE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        wait_server()
        print("1) 服务启动")

        _, st = http("GET", "/api/state")
        assert st["status"] == "fresh", st
        machine = st["machine"]
        print(f"2) 初始状态 fresh，机器指纹 {st['machineShort']}…")

        _, idx = http("GET", "/api/industries")
        assert idx["count"] == 62, idx["count"]
        p1, p2, p3 = idx["packs"][0], idx["packs"][1], idx["packs"][2]
        print(f"3) 行业库 {idx['count']} 个（示例：{p1['name']} / {p2['name']}）")

        status, res = http("POST", "/api/select", {"industry": p1["id"]})
        assert status == 200 and res["status"] == "locked", (status, res)
        print(f"4) 选择并锁定：{res['industry']['name']}")

        status, res = http("POST", "/api/select", {"industry": p2["id"]})
        assert status == 403 and res.get("code") == "LOCKED", (status, res)
        print("5) 再次选择被拒绝：已锁定，需要授权码")

        status, kb = http("GET", "/api/kb")
        assert status == 200 and kb["manifest"]["id"] == p1["id"] and kb["scenes"], status
        print(f"6) 知识库可读：{kb['manifest']['name']}，{len(kb['scenes'])} 个场景")

        status, req = http("POST", "/api/request-change", {"to": p2["id"]})
        assert status == 200 and req["requestCode"].startswith("REQ1."), (status, req)
        req_payload = decode_request(req["requestCode"])
        assert req_payload["machine"] == machine and req_payload["to"] == p2["id"]
        print("7) 生成变更申请码（REQ1）")

        priv = load_private_key(
            open(os.path.join(BASE, "admin", "keys", "admin_private.pem"), "rb").read(),
            ADMIN_PASS,
        )
        code = sign_code(priv, make_authorization_payload(
            machine=machine, current=p1["id"], target=p2["id"], days=1, note="live check",
        ))
        assert code.startswith("IKF1.")
        print("8) 管理员签发授权码（IKF1，绑定机器与当前/目标行业）")

        status, res = http("POST", "/api/unlock", {"code": code})
        assert status == 200 and res["state"]["status"] == "locked", (status, res)
        assert res["state"]["industry"]["id"] == p2["id"], res
        print(f"9) 授权通过并切换到：{res['state']['industry']['name']}")

        # 用同一授权码重放（用 from=* 的码单独验证 nonce 防重放）
        replay_code = sign_code(priv, make_authorization_payload(
            machine=machine, current="*", target=p2["id"], days=1,
        ))
        status, res = http("POST", "/api/unlock", {"code": replay_code})
        assert status == 200, (status, res)
        status, res = http("POST", "/api/unlock", {"code": replay_code})
        assert status == 400 and "已使用" in res.get("error", ""), (status, res)
        print("10) 同一授权码重放被拒绝")

        # 用错误的机器签发
        bad = sign_code(priv, make_authorization_payload(
            machine="0" * 32, current=p2["id"], target=p3["id"], days=1,
        ))
        status, res = http("POST", "/api/unlock", {"code": bad})
        assert status == 400 and "机器指纹" in res.get("error", ""), (status, res)
        print("11) 非本机授权码被拒绝")

        # 篡改本地状态（直接改 lock.json）
        lock_path = os.path.join(state_dir, "state", "lock.json")
        with open(lock_path, encoding="utf-8") as f:
            env_obj = json.load(f)
        env_obj["payload"]["industry"] = p3["id"]
        with open(lock_path, "w", encoding="utf-8") as f:
            json.dump(env_obj, f, ensure_ascii=False)
        status, st = http("GET", "/api/state")
        assert status == 200 and st["status"] == "tampered", (status, st)
        print("12) 篡改状态被检测为 tampered")

        status, req = http("POST", "/api/request-change", {"to": "*"})
        assert status == 200 and req.get("recovery"), (status, req)
        rec_payload = decode_request(req["requestCode"])
        rec_code = sign_code(priv, make_authorization_payload(
            machine=machine, current="*", target="*", days=1, note="recovery",
        ))
        status, res = http("POST", "/api/unlock", {"code": rec_code})
        assert status == 200 and res["state"]["status"] == "choosing", (status, res)
        print("13) 管理员恢复授权通过，进入重新选择状态")

        status, res = http("POST", "/api/select", {"industry": p3["id"]})
        assert status == 200 and res["status"] == "locked" and res["industry"]["id"] == p3["id"], (status, res)
        print(f"14) 重新选择并锁定：{res['industry']['name']}")

        print("\n全部 14 步通过。")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            proc.kill()
        shutil.rmtree(state_dir, ignore_errors=True)


if __name__ == "__main__":
    main()

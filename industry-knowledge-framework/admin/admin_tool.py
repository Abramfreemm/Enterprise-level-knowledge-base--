# -*- coding: utf-8 -*-
"""管理员工具（不要随客户端分发）。

用法：
    python admin/admin_tool.py keygen --out admin/keys --passphrase "your-passphrase"
    python admin/admin_tool.py issue --request "REQ1...." --to lib-xxxxxxxxxx --days 7
    python admin/admin_tool.py issue --machine <machineId> --from lib-aaa --to lib-bbb --days 7
    python admin/admin_tool.py decode --code "IKF1...."
    python admin/admin_tool.py verify --code "IKF1...." --machine <id> --current lib-aaa
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from license import (  # noqa: E402
    LicenseError,
    decode_request,
    describe_payload,
    generate_keypair,
    load_private_key,
    load_public_key,
    make_authorization_payload,
    public_key_fingerprint,
    sign_code,
    verify_authorization,
    verify_code,
)


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def cmd_keygen(args) -> int:
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    password = args.passphrase
    if password is None and not args.no_encrypt:
        password = getpass.getpass("设置私钥口令（留空表示不加密）：")
    if not password and not args.no_encrypt:
        print("警告：未设置口令，私钥将以明文保存。生产环境强烈建议设置口令。")
    priv_pem, pub_pem = generate_keypair(password or None)
    priv_path = os.path.join(out_dir, "admin_private.pem")
    pub_path = os.path.join(out_dir, "public_key.pem")
    with open(priv_path, "wb") as f:
        f.write(priv_pem)
    with open(pub_path, "wb") as f:
        f.write(pub_pem)
    # 客户端只需要公钥
    client_pub = os.path.join(ROOT, "public_key.pem")
    with open(client_pub, "wb") as f:
        f.write(pub_pem)
    print(f"私钥（仅管理员保存，切勿分发）：{priv_path}")
    print(f"公钥（随客户端分发）：{pub_path}")
    print(f"已同步客户端公钥：{client_pub}")
    print(f"公钥指纹：{public_key_fingerprint(pub_pem)}")
    return 0


def _load_priv(args):
    path = os.path.abspath(args.private_key)
    password = args.passphrase
    if password is None:
        password = getpass.getpass("私钥口令：")
    try:
        return load_private_key(_read(path), password or None)
    except Exception as exc:  # noqa: BLE001
        print(f"无法读取私钥（口令错误或文件损坏）：{exc}", file=sys.stderr)
        raise SystemExit(2)


def cmd_issue(args) -> int:
    private_key = _load_priv(args)
    if args.request:
        try:
            req = decode_request(args.request)
        except LicenseError as exc:
            print(f"申请码无效：{exc}", file=sys.stderr)
            return 2
        machine = args.machine or req.get("machine", "")
        current = args.from_industry or req.get("from", "")
        target = args.to or req.get("to", "")
        note = args.note or req.get("note", "")
        print("已解析申请码：")
        print(describe_payload(req))
    else:
        machine = args.machine or ""
        current = args.from_industry or ""
        target = args.to or ""
        note = args.note or ""
    if not machine or not target:
        print("错误：需要 machine 与 to（或提供 --request）", file=sys.stderr)
        return 2
    payload = make_authorization_payload(
        machine=machine,
        current=current or "*",
        target=target,
        days=args.days,
        note=note,
    )
    code = sign_code(private_key, payload)
    print("\n授权码（发给用户）：")
    print(code)
    print("\n内容：")
    print(describe_payload(payload))
    return 0


def cmd_decode(args) -> int:
    code = (args.code or "").strip()
    if code.startswith("REQ1."):
        payload = decode_request(code)
    else:
        payload = verify_code(load_public_key(_read(os.path.abspath(args.public_key))), code)
    print(describe_payload(payload))
    return 0


def cmd_verify(args) -> int:
    public_key = load_public_key(_read(os.path.abspath(args.public_key)))
    try:
        payload = verify_authorization(
            public_key,
            args.code,
            machine=args.machine,
            current_industry=args.current or None,
            now=None,
        )
    except LicenseError as exc:
        print(f"校验失败：{exc}")
        return 1
    print("校验通过：")
    print(describe_payload(payload))
    return 0


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    parser = argparse.ArgumentParser(description="行业知识库框架 · 管理员工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("keygen", help="生成 Ed25519 密钥对（公钥自动复制到客户端根目录）")
    p.add_argument("--out", default=os.path.join(HERE, "keys"))
    p.add_argument("--passphrase", default=None)
    p.add_argument("--no-encrypt", action="store_true")
    p.set_defaults(func=cmd_keygen)

    p = sub.add_parser("issue", help="签发变更授权码")
    p.add_argument("--request", default=None, help="用户提供的 REQ1 申请码")
    p.add_argument("--machine", default=None, help="机器指纹（32 位十六进制）")
    p.add_argument("--from", dest="from_industry", default=None, help="当前行业 ID，或 * 表示不限制")
    p.add_argument("--to", default=None, help="目标行业 ID，或 * 表示允许用户任选")
    p.add_argument("--days", type=int, default=7, help="有效期（天），默认 7，最大 90")
    p.add_argument("--note", default="")
    p.add_argument("--private-key", default=os.path.join(HERE, "keys", "admin_private.pem"))
    p.add_argument("--passphrase", default=None)
    p.set_defaults(func=cmd_issue)

    p = sub.add_parser("decode", help="解析申请码或授权码")
    p.add_argument("--code", required=True)
    p.add_argument("--public-key", default=os.path.join(ROOT, "public_key.pem"))
    p.set_defaults(func=cmd_decode)

    p = sub.add_parser("verify", help="校验授权码")
    p.add_argument("--code", required=True)
    p.add_argument("--machine", required=True)
    p.add_argument("--current", default=None)
    p.add_argument("--public-key", default=os.path.join(ROOT, "public_key.pem"))
    p.set_defaults(func=cmd_verify)

    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()

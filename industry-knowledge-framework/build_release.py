# -*- coding: utf-8 -*-
"""生成客户端分发包（排除 admin/、state/、out/、tests/ 等）。

用法：python build_release.py
输出：dist/industry-knowledge-framework-<version>.zip
"""
from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from license import APP_VERSION  # noqa: E402

INCLUDE_FILES = [
    "app.py",
    "license.py",
    "state_store.py",
    "pack_utils.py",
    "public_key.pem",
    "requirements.txt",
    "README.md",
    "LICENSE",
    "start.bat",
    "start.sh",
]
INCLUDE_DIRS = ["web", "packs", "docs"]
EXCLUDE_DIRS = {"__pycache__", "state", "out", "admin", "tests", ".git"}
EXCLUDE_FILES = {".DS_Store"}


def add_file(zf: zipfile.ZipFile, path: Path, arcname: str) -> int:
    zf.write(path, arcname)
    return path.stat().st_size


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    dist = BASE / "dist"
    dist.mkdir(exist_ok=True)
    zip_path = dist / f"industry-knowledge-framework-{APP_VERSION}.zip"
    count = 0
    total = 0
    missing = []
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for name in INCLUDE_FILES:
            p = BASE / name
            if not p.exists():
                missing.append(name)
                continue
            arc = f"industry-knowledge-framework/{name}"
            total += add_file(zf, p, arc)
            count += 1
        for dirname in INCLUDE_DIRS:
            root = BASE / dirname
            if not root.exists():
                missing.append(dirname + "/")
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS and not d.startswith("._")]
                for fn in filenames:
                    if fn.startswith("._") or fn in EXCLUDE_FILES or fn.endswith(".pyc"):
                        continue
                    p = Path(dirpath) / fn
                    rel = p.relative_to(BASE).as_posix()
                    arc = f"industry-knowledge-framework/{rel}"
                    total += add_file(zf, p, arc)
                    count += 1

    size_mb = zip_path.stat().st_size / 1024 / 1024
    print(f"已生成：{zip_path}")
    print(f"文件数：{count}，原始大小：{total / 1024 / 1024:.1f} MB，压缩后：{size_mb:.1f} MB")
    if missing:
        print("缺少（未包含）：" + ", ".join(missing))
    # 自检：确认没有 admin/ 与私钥
    with zipfile.ZipFile(zip_path) as zf:
        bad = [n for n in zf.namelist() if "/admin/" in n or n.endswith("admin_private.pem") or "/state/" in n]
    if bad:
        print("警告：分发包中出现了不应包含的文件：", bad[:5])
        sys.exit(1)
    print("自检通过：分发包不含 admin/、私钥与 state/。")


if __name__ == "__main__":
    main()

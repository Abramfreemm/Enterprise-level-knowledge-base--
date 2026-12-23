# -*- coding: utf-8 -*-
"""把《场景案例库综合包》构建为可选择的行业知识包。

用法：
    python build_library.py --source "..\\scenario-case-library\\场景案例库综合包"
    python build_library.py --source ... --sign-key admin/keys/admin_private.pem --passphrase "..."

输出：
    packs/index.json                 行业列表（选择页用）
    packs/<id>/manifest.json         行业包清单（含摘要与可选签名）
    packs/<id>/scenes.json           规范化后的场景（SOP/Prompt/输出/工具）
    packs/<id>/raw/...               原始文件副本（工作台、工具页、Skill 等）
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from license import b64e, load_private_key  # noqa: E402
from pack_utils import compute_pack_digest, manifest_signing_message  # noqa: E402

GROUP_ORDER = [
    "制造业与工业",
    "信息技术与互联网",
    "数字内容与创意",
    "消费与零售",
    "金融",
    "医疗与健康",
    "教育与科研",
    "能源与公用事业",
    "交通物流与出行",
    "政务与公共事业",
    "建筑文旅与农业",
    "新行业案例库",
]

TOP_GROUP_MAP = {
    "品牌与快消": "消费与零售",
    "电商与跨境电商": "消费与零售",
    "直播电商与内容带货": "消费与零售",
    "教育行业": "教育与科研",
}

IGNORE = shutil.ignore_patterns("._*", ".DS_Store", "__MACOSX", "*.pyc", "__pycache__")


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def natural_key(text: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def group_of(rel: str) -> str:
    parts = rel.split("/")
    if parts[0] == "02_行业场景库":
        if len(parts) >= 4 and parts[1] == "行业库02-12":
            seg = parts[2]
            return seg.split("_", 1)[1] if "_" in seg else seg
        if len(parts) >= 3 and parts[1] == "制造业与工业":
            return "制造业与工业"
        if len(parts) >= 3 and parts[1] == "新行业案例库":
            return "新行业案例库"
        if len(parts) >= 2:
            return TOP_GROUP_MAP.get(parts[1], parts[1])
    return "其他"


def discover(source: Path) -> list[str]:
    rels = []
    for dirpath, dirnames, _ in os.walk(source):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "__MACOSX"]
        if "场景产物" in dirnames:
            rel = os.path.relpath(dirpath, source).replace("\\", "/")
            if rel.startswith("03_岗位场景库"):
                continue
            rels.append(rel)
    return sorted(rels)


def parse_scene(scene_dir: Path, lib_dir: Path) -> dict:
    card: dict = {}
    card_path = scene_dir / "card.json"
    if card_path.exists():
        try:
            card = json.loads(card_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            card = {}
    sid = str(card.get("id") or card.get("card_id") or scene_dir.name)
    title = str(card.get("title") or sid)
    role = card.get("role_name") or card.get("role") or "通用"
    if not isinstance(role, str):
        role = "通用"
    tier = str(card.get("tier") or card.get("tool_type") or "")
    tags = card.get("tags") or []
    if not isinstance(tags, list):
        tags = [str(tags)]
    hook = str(card.get("hook") or card.get("scene_original") or card.get("pain") or "")
    summary = str(card.get("summary") or card.get("value_original") or "")
    truth = card.get("truth") if isinstance(card.get("truth"), dict) else {}
    source_url = str(card.get("source_url") or truth.get("source") or "")

    sop = read_text(scene_dir / "sop.md")
    prompt = read_text(scene_dir / "prompt.md")
    outputs = read_text(scene_dir / "outputs.md")
    if not outputs and isinstance(card.get("outputs"), list):
        outputs = "\n".join(f"- {x}" for x in card["outputs"])

    sample_data = None
    sd_path = scene_dir / "sample-data.json"
    if sd_path.exists():
        try:
            sample_data = json.loads(sd_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            sample_data = read_text(sd_path)

    tool = None
    tool_path = scene_dir / "tool.html"
    if tool_path.exists():
        tool = os.path.relpath(tool_path, lib_dir).replace("\\", "/")

    return {
        "id": sid,
        "title": title,
        "role": role,
        "tier": tier,
        "tags": tags,
        "hook": hook,
        "summary": summary,
        "sourceUrl": source_url,
        "sop": sop,
        "prompt": prompt,
        "outputs": outputs,
        "sampleData": sample_data,
        "tool": tool,
        "card": card,
    }


def build_pack(lib_dir: Path, rel: str, packs_dir: Path, sign_key=None) -> dict:
    pid = "lib-" + hashlib.sha1(rel.encode("utf-8")).hexdigest()[:10]
    name = lib_dir.name
    group = group_of(rel)
    pack_dir = packs_dir / pid
    if pack_dir.exists():
        shutil.rmtree(pack_dir)
    pack_dir.mkdir(parents=True)

    scenes = []
    scenes_root = lib_dir / "场景产物"
    for scene_dir in sorted([p for p in scenes_root.iterdir() if p.is_dir()], key=lambda p: natural_key(p.name)):
        scenes.append(parse_scene(scene_dir, lib_dir))
    scenes.sort(key=lambda s: natural_key(s["id"]))

    # 原始文件副本（工具页、工作台、Skill 等）
    shutil.copytree(lib_dir, pack_dir / "raw", ignore=IGNORE)

    digest = compute_pack_digest(pid, scenes)
    manifest = {
        "id": pid,
        "name": name,
        "group": group,
        "version": "1.0.0",
        "sceneCount": len(scenes),
        "roles": sorted({s["role"] for s in scenes if s["role"]}),
        "builtAt": _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=8))).isoformat(timespec="seconds"),
        "source": rel,
        "digest": digest,
        "workbench": "工作台.html" if (lib_dir / "工作台.html").exists() else None,
    }
    if sign_key is not None:
        sig = sign_key.sign(manifest_signing_message(manifest))
        manifest["sig"] = b64e(sig)

    (pack_dir / "scenes.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=2), encoding="utf-8")
    (pack_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest, scenes


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    parser = argparse.ArgumentParser(description="构建行业知识包")
    parser.add_argument("--source", default=str(HERE.parent / "scenario-case-library" / "场景案例库综合包"))
    parser.add_argument("--out", default=str(HERE / "packs"))
    parser.add_argument("--sign-key", default=None, help="可选：用于签名 manifest 的管理员私钥")
    parser.add_argument("--passphrase", default=None)
    args = parser.parse_args()

    source = Path(args.source).resolve()
    packs_dir = Path(args.out).resolve()
    if not source.exists():
        print(f"找不到源目录：{source}", file=sys.stderr)
        sys.exit(1)
    packs_dir.mkdir(parents=True, exist_ok=True)

    sign_key = None
    if args.sign_key:
        pem = Path(args.sign_key).read_bytes()
        sign_key = load_private_key(pem, args.passphrase or None)

    rels = discover(source)
    print(f"发现行业库：{len(rels)} 个")
    index = []
    for rel in rels:
        lib_dir = source / rel
        manifest, scenes = build_pack(lib_dir, rel, packs_dir, sign_key)
        entry = {
            "id": manifest["id"],
            "name": manifest["name"],
            "group": manifest["group"],
            "sceneCount": manifest["sceneCount"],
            "roles": manifest["roles"],
            "topScenes": [s["title"] for s in scenes[:4]],
            "hook": scenes[0]["hook"] if scenes else "",
            "digest": manifest["digest"],
            "signed": "sig" in manifest,
        }
        index.append(entry)
        print(f"  [{manifest['group']}] {manifest['name']}  scenes={manifest['sceneCount']}  id={manifest['id']}")

    group_rank = {g: i for i, g in enumerate(GROUP_ORDER)}
    index.sort(key=lambda e: (group_rank.get(e["group"], 99), e["name"]))
    groups = []
    for e in index:
        if e["group"] not in groups:
            groups.append(e["group"])
    out = {
        "builtAt": _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=8))).isoformat(timespec="seconds"),
        "count": len(index),
        "groups": groups,
        "packs": index,
    }
    (packs_dir / "index.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n完成：{len(index)} 个行业包，索引写入 {packs_dir / 'index.json'}")


if __name__ == "__main__":
    main()

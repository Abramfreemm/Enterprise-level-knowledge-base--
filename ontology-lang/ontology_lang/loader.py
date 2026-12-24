# -*- coding: utf-8 -*-
"""本体包加载器（v2）。

只负责读取、归并和基础完整性检查；更细的 Schema、引用与兼容性校验由后续
任务（P1-02 起）在 validator 中实现。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .model import Pack, PackMeta

SUPPORTED_ONTOLOGY_VERSIONS = {2}
_YAML_SUFFIXES = {".yaml", ".yml", ".json"}


class PackLoadError(Exception):
    """本体包加载失败（文件缺失、格式非法、重复命名等）。"""


def load_pack(path: str | Path) -> Pack:
    """加载本体包目录或其中的 pack.yaml。"""
    target = Path(path)
    if target.is_file():
        if target.name not in {"pack.yaml", "pack.yml"}:
            raise PackLoadError(f"不是本体包入口文件: {target}")
        pack_dir = target.parent
        pack_file = target
    elif target.is_dir():
        pack_dir = target
        pack_file = target / "pack.yaml"
        if not pack_file.exists():
            pack_file = target / "pack.yml"
    else:
        raise PackLoadError(f"本体包路径不存在: {target}")

    if not pack_file.exists():
        raise PackLoadError(f"缺少 pack.yaml: {pack_dir}")

    meta_raw = _load_yaml(pack_file)
    if not isinstance(meta_raw, dict):
        raise PackLoadError(f"{pack_file}: pack.yaml 顶层必须是对象")

    meta = _parse_meta(meta_raw, pack_file)

    pack = Pack(meta=meta, source_dir=pack_dir.resolve())
    pack.object_types = _load_named(pack_dir / "objects", "对象", key="apiName")
    pack.link_types = _load_named(pack_dir / "links", "关系", key="apiName")
    pack.interfaces = _load_named(pack_dir / "interfaces", "接口", key="apiName")
    pack.action_types = _load_named(pack_dir / "actions", "动作", key="apiName")
    pack.functions = _load_named(pack_dir / "functions", "函数", key="name", wrapper="functions")
    pack.policies = _load_list(
        pack_dir / "security", "安全策略", wrapper="policies", name_key="id", id_prefix="策略"
    )
    pack.bindings = _load_list(pack_dir / "knowledge", "知识绑定", wrapper="bindings")
    pack.migrations = _load_migrations(pack_dir / "migrations")
    return pack


def _parse_meta(raw: dict[str, Any], path: Path) -> PackMeta:
    for required in ("apiName", "version", "ontologyVersion"):
        if required not in raw or raw[required] in (None, ""):
            raise PackLoadError(f"{path}: 缺少必填字段 {required}")

    ontology_version = raw["ontologyVersion"]
    if not isinstance(ontology_version, int) or isinstance(ontology_version, bool):
        raise PackLoadError(f"{path}: ontologyVersion 必须是整数")
    if ontology_version not in SUPPORTED_ONTOLOGY_VERSIONS:
        raise PackLoadError(
            f"{path}: 不支持的 ontologyVersion={ontology_version}，"
            f"当前支持 {sorted(SUPPORTED_ONTOLOGY_VERSIONS)}"
        )

    for list_field in ("dependsOn", "targets"):
        value = raw.get(list_field, [])
        if not isinstance(value, list):
            raise PackLoadError(f"{path}: {list_field} 必须是列表")

    return PackMeta(
        api_name=str(raw["apiName"]),
        version=str(raw["version"]),
        ontology_version=ontology_version,
        display_name=str(raw.get("displayName", "")),
        owner=str(raw.get("owner", "")),
        description=str(raw.get("description", "")),
        depends_on=list(raw.get("dependsOn", [])),
        targets=list(raw.get("targets", [])),
        raw=raw,
    )


def _load_yaml(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PackLoadError(f"{path}: 读取失败: {exc}") from exc
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PackLoadError(f"{path}: YAML 解析失败: {exc}") from exc


def _iter_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in _YAML_SUFFIXES
    )


def _entries(data: Any, path: Path, wrapper: str | None = None) -> list[dict[str, Any]]:
    if data is None:
        return []
    if wrapper and isinstance(data, dict) and wrapper in data:
        data = data[wrapper]
    if isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = [data]
    else:
        raise PackLoadError(f"{path}: 顶层必须是对象或列表")

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise PackLoadError(f"{path}: 第 {index + 1} 项必须是对象")
    return items


def _load_named(
    directory: Path,
    label: str,
    key: str,
    wrapper: str | None = None,
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for file in _iter_files(directory):
        entries = _entries(_load_yaml(file), file, wrapper=wrapper)
        for entry in entries:
            name = entry.get(key) or entry.get("apiName") or entry.get("name")
            if not name:
                raise PackLoadError(f"{file}: {label}缺少 {key}")
            name = str(name)
            if name in result:
                raise PackLoadError(f"{file}: 重复的{label}名称 {name}")
            result[name] = entry
    return result


def _load_list(
    directory: Path,
    label: str,
    wrapper: str | None = None,
    name_key: str | None = None,
    id_prefix: str = "条目",
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for file in _iter_files(directory):
        for entry in _entries(_load_yaml(file), file, wrapper=wrapper):
            if name_key:
                name = entry.get(name_key)
                if not name:
                    raise PackLoadError(f"{file}: {label}缺少 {name_key}")
                name = str(name)
                if name in seen:
                    raise PackLoadError(f"{file}: 重复的{label} {name}")
                seen.add(name)
            result.append(entry)
    return result


def _load_migrations(directory: Path) -> list[dict[str, Any]]:
    migrations: list[dict[str, Any]] = []
    for file in _iter_files(directory):
        data = _load_yaml(file)
        if data is None:
            continue
        if isinstance(data, dict):
            migrations.append(data)
        elif isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    raise PackLoadError(f"{file}: 迁移条目必须是对象")
                migrations.append(item)
        else:
            raise PackLoadError(f"{file}: 迁移文件顶层必须是对象或列表")
    return migrations

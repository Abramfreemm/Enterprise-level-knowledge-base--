# -*- coding: utf-8 -*-
"""ontology-lang 数据模型。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PackMeta:
    """本体包元信息（来自 pack.yaml）。"""

    api_name: str
    version: str
    ontology_version: int
    display_name: str = ""
    owner: str = ""
    description: str = ""
    depends_on: list[dict[str, Any]] = field(default_factory=list)
    targets: list[dict[str, Any]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Pack:
    """已加载的本体包。命名类元素按名称索引，其余保持列表。"""

    meta: PackMeta
    source_dir: Path
    object_types: dict[str, dict[str, Any]] = field(default_factory=dict)
    link_types: dict[str, dict[str, Any]] = field(default_factory=dict)
    interfaces: dict[str, dict[str, Any]] = field(default_factory=dict)
    action_types: dict[str, dict[str, Any]] = field(default_factory=dict)
    functions: dict[str, dict[str, Any]] = field(default_factory=dict)
    policies: list[dict[str, Any]] = field(default_factory=list)
    bindings: list[dict[str, Any]] = field(default_factory=list)
    migrations: list[dict[str, Any]] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.meta.api_name

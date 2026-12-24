# -*- coding: utf-8 -*-
"""ontology-lang：企业 Ontology 声明式建模语言。"""
from .loader import PackLoadError, load_pack
from .model import Pack, PackMeta

__all__ = ["Pack", "PackMeta", "PackLoadError", "load_pack"]

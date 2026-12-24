# ontology-lang

企业级 Ontology 的声明式建模语言与工具包（v2）。

## 当前能力（P1-01）

- 加载 v2 本体包目录：`pack.yaml` + `objects/`、`links/`、`interfaces/`、`actions/`、`functions/`、`security/`、`knowledge/`、`migrations/`
- 校验包元信息：`apiName`、`version`、`ontologyVersion`（必须为 2）
- 检测命名冲突（对象、关系、接口、动作、函数、策略）
- 错误信息包含文件路径，便于定位

> 结构校验、引用完整性、兼容性检查等后续任务（P1-02 ~ P1-08）在此包上继续实现。

## 使用

```python
from ontology_lang import load_pack

pack = load_pack("examples/minimal")
print(pack.meta.api_name, list(pack.object_types))
```

## 运行测试

```powershell
cd ontology-lang
python -m unittest discover -s tests -v
```

## 目录

```
ontology-lang/
├── ontology_lang/
│   ├── __init__.py
│   ├── model.py      # Pack / PackMeta 数据模型
│   └── loader.py     # 包加载与基础校验
├── examples/
│   └── minimal/      # 最小示例包
└── tests/
    └── test_loader.py
```

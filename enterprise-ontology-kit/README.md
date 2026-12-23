# 企业 Ontology 知识库 · 从 0 到 1 的可执行本体起步套件

> 一套**能跑起来**的企业 Ontology 知识库最小可行框架：模型 + 引擎 + 合成数据 + 演示 + 交互式图谱 + 面向「零权限员工」的落地路线。
>
> 核心命题：**Ontology 不是更漂亮的知识图谱，而是企业现实的实时、受治理、可执行数字模型。**

---

## 1. 这套东西是什么

| 模块 | 内容 |
|---|---|
| **本体模型** | 13 类业务对象、24 类关系、2 个受控 Action、5 个确定性函数、动态脱敏规则 |
| **可执行引擎** | 纯 Python 标准库：查询、检索、影响分析、方案推荐、场景模拟、提交/审批/幂等/写回/审计、决策血缘 |
| **合成样例数据** | 某装备制造企业的「订单履约 + 供应链停供应急」场景，62 个对象、117 条关系 |
| **演示** | `demo.py` 一条命令走完「检索 → 影响分析 → 方案 → 模拟 → 提交 → 审批 → 写回 → 血缘」闭环 |
| **图谱浏览器** | `out/explorer.html` 单文件交互式图谱：搜索、筛选、拖拽、点击看属性与关系 |
| **落地文档** | 设计理念、模型说明、零权限落地路线、更新维护、向上汇报一页纸 |

全部数据为**合成数据**，不涉及任何真实企业信息；模型与数据都可替换成你自己的领域。

---

## 2. 五分钟跑起来

环境要求：Python 3.9+（无需安装任何第三方库）。

```powershell
cd enterprise-ontology-kit

# 1) 跑完整演示（会重置 out/ 下的运行记录）
python demo.py

# 2) 生成交互式图谱浏览器
python build_explorer.py
# 然后用浏览器打开 out/explorer.html

# 3) 跑冒烟测试（11 项）
python -m unittest discover -s tests -v

# 4) 命令行探索
python cli.py profile --user E003
python cli.py search --user E003 "订单 延期 处理"
python cli.py impact --user E003 --supplier S01
python cli.py recommend --user E003 --material M01
python cli.py knowledge --user E003 --order O1005
```

演示会生成：

| 文件 | 含义 |
|---|---|
| `out/impact_report.md` | 供应商停供影响分析报告（确定性函数生成） |
| `out/writeback_erp.json` | 动作执行后写回「ERP」的物料分配快照 |
| `out/lineage.jsonl` | 决策血缘：谁、基于哪版数据、用了什么逻辑、审批与执行结果 |
| `out/audit.jsonl` | 审计日志：提交、审批、执行事件 |
| `out/pending_actions.json` | 动作请求及状态（pending / executed / rejected） |
| `out/explorer.html` | 交互式图谱浏览器 |

---

## 3. 目录结构

```
enterprise-ontology-kit/
├── README.md                     # 本文件
├── model/
│   ├── ontology.json             # 本体模型：对象/关系/动作/函数/安全
│   └── users.json                # 示例用户与角色
├── data/
│   └── sample.json               # 合成样例数据
├── engine/
│   ├── __init__.py
│   └── core.py                   # 零依赖可执行本体引擎
├── demo.py                       # 10 步闭环演示
├── cli.py                        # 命令行探索工具
├── build_explorer.py             # 生成单文件图谱浏览器
├── import_csv.py                 # CSV → 本体数据导入工具（对接你自己的数据）
├── import/
│   ├── objects.csv               # 导入模板：对象
│   └── links.csv                 # 导入模板：关系
├── tests/
│   └── test_smoke.py             # 11 项冒烟测试
├── docs/
│   ├── 01-设计理念.md
│   ├── 02-本体模型说明.md
│   ├── 03-零权限落地路线.md
│   ├── 04-更新维护与治理.md
│   └── 05-向上汇报一页纸.md
└── out/                          # 运行产物（演示时自动生成）
```

---

## 4. 演示里发生了什么（10 步闭环）

| 步骤 | 发生的事 | 体现的本体能力 |
|---|---|---|
| 1 | 王芳（供应链分析师）登录，查看权限 | **动态安全**：同一订单，王芳看不到金额，财务陈静能看到；销售李强能看到客户电话，王芳只能看到 `***` |
| 2 | 搜索「订单 延期 处理」 | **语义检索**：命中流程、制度、文档，带对象引用与摘要片段 |
| 3 | 供应商 S01 状态变为「停供」 | **事件驱动 + 关系计算**：沿「供应—消耗—生产—履约」算出受影响物料、缺口、订单优先级 |
| 4 | 为物料 M01 生成重分配候选方案 | **确定性函数**：客户等级 + 承诺日期 + 风险等级 → 优先级 → 可转移分配量 |
| 5 | 场景模拟 | **Scenario**：在副本上试算，生产数据不变 |
| 6 | 王芳提交 Action | **权限校验 + 前置校验 + 幂等**：李强提交被拦截；重复提交返回同一请求 |
| 7 | 赵磊（生产经理）审批 | **受控行动**：王芳不能自批；审批后执行并写回 `out/writeback_erp.json` |
| 8 | 查看决策血缘 | **决策血缘**：数据版本、函数版本、候选方案、审批人、执行结果完整记录 |
| 9 | 升级订单 O1005 风险 | **第二条动作链路**：自动执行并创建 Issue 对象与关系 |
| 10 | 查看 O1005 应遵循的知识与责任人 | **知识装配**：订单 → 流程 → 制度 → 文档 → 术语 → 负责人 |

> 关键差异：知识图谱告诉你「哪些订单受影响」；可执行本体还要让你**安全地评估方案、提交动作、写回系统并从结果中学习**。

---

## 5. 如何改成你自己的企业

### 5.1 先改模型，再改数据

1. 打开 `model/ontology.json`，按你的领域修改 `objectTypes` / `linkTypes` / `actionTypes` / `functions` / `security`。
2. 复制 `data/sample.json` 为 `data/my_company.json`，替换对象与关系。
3. 运行 `python demo.py` 前设置环境变量指定数据文件：

```powershell
$env:ONTOLOGY_DATA = "data/my_company.json"
python demo.py
```

### 5.2 用 CSV 导入你自己的（脱敏）数据

`import/objects.csv` 与 `import/links.csv` 是模板：

```powershell
python import_csv.py --objects import/objects.csv --links import/links.csv --out data/my_company.json
```

- `objects.csv` 列：`type,id,name,properties`（`properties` 为 JSON 字符串，可留空）
- `links.csv` 列：`type,from_type,from_id,to_type,to_id`
- 工具会按模型校验类型名与关系端点，并给出可读的报错。

### 5.3 新增一个动作的步骤

1. 在 `model/ontology.json` 的 `actionTypes` 中声明动作：参数、提交角色、审批角色、前置条件、幂等键。
2. 在 `engine/core.py` 中实现一个 `handle_xxx(store, params)` 处理器：**先校验、再变更**，不要写外部系统。
3. 把处理器注册进 `HANDLERS`。
4. 写测试：权限、前置条件、幂等、审批、写回。
5. 演示脚本里加一条调用，确认血缘里有记录。

### 5.4 新增一个对象类型的检查清单

- [ ] 它有明确的业务身份与主键吗？
- [ ] 它服务于哪个决策？没有用途就不要建。
- [ ] 谁对它负责（owner）？
- [ ] 来自哪些源系统？字段血缘是什么？
- [ ] 生命周期与状态机是什么？
- [ ] 哪些字段敏感、对谁脱敏？
- [ ] 与现有对象的关系如何命名、基数是什么？

---

## 6. 边界与说明

- 这是一个**教学原型**，不是生产系统：没有真实连接器、没有分布式存储、没有真实身份认证、没有外部系统写回适配器。
- 写回是写本地 JSON 文件模拟；用户与角色是示例配置。
- 所有数据为合成数据；**不要**把未授权的真实客户信息、薪酬、合同等敏感数据放进原型。
- 本套件基于《可执行本体工程手册》与 Palantir 公开文档中的概念整理，为独立教学项目，与 Palantir Technologies 无隶属、合作或官方授权关系。
- 引擎里的函数输出已避免带出被脱敏字段（例如影响分析不输出订单金额）；接入真实场景时仍需做**函数级防泄露评审**。

---

## 7. 下一步读什么

| 文档 | 你会得到 |
|---|---|
| [01-设计理念](docs/01-设计理念.md) | 为什么这样设计，与知识图谱/知识库的区别，愿景 |
| [02-本体模型说明](docs/02-本体模型说明.md) | 13 类对象、24 类关系、2 个动作、5 个函数、安全模型的完整说明 |
| [03-零权限落地路线](docs/03-零权限落地路线.md) | **没有权限和数据的员工**如何从 0 起步：30/60/90 天计划、找盟友、合法拿数据、做汇报 |
| [04-更新维护与治理](docs/04-更新维护与治理.md) | 版本化、监控、权限复审、事件响应、治理节奏 |
| [05-向上汇报一页纸](docs/05-向上汇报一页纸.md) | 可直接复制给领导的立项/试点申请 |

---

## 8. 参考来源

1. [Executable Ontology Handbook（可执行本体工程手册）](https://awch-d.github.io/Executable-Ontology-Handbook/)
2. [Palantir 官方：The Ontology system](https://www.palantir.com/docs/foundry/architecture-center/ontology-system/)
3. [Palantir 官方：Ontology overview](https://www.palantir.com/docs/foundry/ontology/overview/)
4. [Palantir 官方：Action types](https://www.palantir.com/docs/foundry/action-types/overview/)
5. [Thomas R. Gruber: A Translation Approach to Portable Ontology Specifications (1993)](https://tomgruber.org/writing/ontolingua-kaj-1993/)

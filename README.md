# 企业级 Ontology 知识库框架

> 以「可执行本体」为核心的企业知识基础设施：把**对象与关系、规则与函数、受控行动、动态安全与审计**，与**行业场景知识库**统一到一个可运行、可治理、可演进的框架中。

本仓库是下一阶段开发的基线，包含三部分现有资产与一套面向企业级目标的增强方案：

| 资产 | 现状 | 在目标架构中的位置 |
|---|---|---|
| [`企业Ontology知识库建设指南.md`](企业Ontology知识库建设指南.md) | 方法论：设计理念、底层逻辑、技术框架、架构、落地、维护 | 设计依据与治理准则 |
| [`enterprise-ontology-kit/`](enterprise-ontology-kit/) | 零依赖 Python 原型：13 类对象、24 类关系、2 个 Action、5 个函数、脱敏、审计、血缘、图谱浏览器 | 运行引擎（Engine）与本体语言（Language）原型 |
| [`industry-knowledge-framework/`](industry-knowledge-framework/) | 62 个行业包 / 515 个场景、选择-锁定-授权码、包签名、状态防篡改、Web 界面、分发构建 | 知识库内容层（Knowledge）与授权治理（Governance） |
| [`scenario-case-library/`](scenario-case-library/) | 原始《场景案例库综合包》：场景卡、SOP、Prompt、样例数据、Skill 文档 | 内容生产流水线的输入语料 |
| [`ontology-lang/`](ontology-lang/README.md) | v2 声明式本体语言工具包（进行中：P1-01 包加载器已完成） | 本体语言层（Language）

## 增强方案（本次新增）

| 文档 | 回答的问题 |
|---|---|
| [01-总体架构设计](docs/01-总体架构设计.md) | 企业级框架由哪些层、哪些模块组成？与现有代码如何映射？非功能要求是什么？ |
| [02-本体语言与建模规范](docs/02-本体语言与建模规范.md) | 如何用「本体即代码」定义对象、关系、动作、函数与安全策略？如何版本化与兼容演进？ |
| [03-知识库内容工程](docs/03-知识库内容工程.md) | 知识资产如何建模、生产、绑定到对象、被检索与装配？如何评估质量？ |
| [04-安全治理与授权](docs/04-安全治理与授权.md) | 权限、脱敏、授权码、审计、供应链与多租户如何设计？现有机制的边界在哪里？ |
| [05-开发路线图与里程碑](docs/05-开发路线图与里程碑.md) | 先做什么、后做什么？每个阶段的交付物与验收标准是什么？ |
| [06-技术选型与风险决策](docs/06-技术选型与风险决策.md) | 存储、服务形态、LLM 边界、授权升级等关键决策及理由与风险。 |
| [07-接口与Agent接入设计](docs/07-接口与Agent接入设计.md) | 对外 API、对象集查询、Action 生命周期、MCP 工具与 Agent 安全边界。 |
| [00-迁移包总览](docs/00-迁移包总览.md) | 原迁移说明（保留存档）。 |
| [08-任务拆分与每日计划](docs/08-任务拆分与每日计划.md) | 每日任务看板、状态与完成定义。 |
| [09-开发进度总结](docs/09-开发进度总结.md) | 截至 2026-12-24 的进度、测试基线、换机指南。 |
| [HANDOFF.md](HANDOFF.md) | 每日交接记录：当前状态、下一个任务、开工提示。 |

## 目标架构一图流

```mermaid
flowchart TB
    subgraph APP["应用与 Agent 层"]
        A1["Web 工作台"]
        A2["业务应用 / 工作流"]
        A3["AI Agent（MCP 工具）"]
    end

    subgraph GOV["治理与安全（横切）"]
        G1["策略引擎 RBAC/ABAC/用途"]
        G2["审计与决策血缘"]
        G3["授权与分发（Ed25519 → 在线授权）"]
        G4["可观测性 / 指标 / 告警"]
    end

    subgraph KB["知识库层 Knowledge"]
        K1["行业包 / 场景 / SOP / Prompt / 样例"]
        K2["混合检索（关键词+向量+图扩展）"]
        K3["知识装配（对象/任务上下文）"]
        K4["质量评估与版本发布"]
    end

    subgraph ENG["运行引擎层 Engine"]
        E1["对象存储 / 图 / 索引"]
        E2["对象集查询与物化"]
        E3["函数运行时（规则/ML/LLM 编排）"]
        E4["Action 运行时（校验/审批/幂等/补偿）"]
        E5["Scenario 沙箱"]
    end

    subgraph LANG["本体语言层 Language"]
        L1["对象类型 / 属性 / 关系 / 接口"]
        L2["动作类型 / 函数契约"]
        L3["安全策略 / 知识绑定"]
        L4["版本 / 迁移 / 兼容性校验"]
    end

    subgraph ING["接入与同步层"]
        I1["连接器（DB/REST/文件/消息/IoT）"]
        I2["CDC / 调度 / 文档解析"]
        I3["字段映射与血缘"]
    end

    SRC["企业系统 Sources & Sinks<br/>ERP · CRM · MES · WMS · 文档 · IoT"]

    APP --> GOV
    APP --> ENG
    APP --> KB
    KB --> ENG
    KB --> LANG
    ENG --> LANG
    ENG --> ING
    ING --> SRC
    GOV -.-> LANG
    GOV -.-> ENG
    GOV -.-> KB
```

## 核心设计原则

1. **本体即代码**：对象、关系、动作、函数、安全策略与知识绑定都以可 diff、可评审、可回滚的声明式文件管理。
2. **确定性优先，LLM 负责理解与编排**：金额、库存、约束与合规判断由规则/函数计算；LLM 只做意图理解、解释与工具编排。
3. **四权分离**：能看见 ≠ 能推理 ≠ 能提交 ≠ 能写回，四类权限分别治理。
4. **行动闭环**：每个模型都要能落到受校验、可审批、幂等、可补偿、可审计的业务事务。
5. **知识-对象双向绑定**：知识不仅被检索，还要能挂到对象类型、属性、动作与任务上，并可追溯证据。
6. **最小闭环、按需生长**：从一个高价值决策反推最小模型，不做"永不变化的全局本体"。
7. **内容与代码同权治理**：行业包签名、版本、来源与授权声明与代码发布同等对待。
8. **离线优先、可平滑云化**：单机可运行是底线；授权、审计与协作能力按需升级为服务化。

## 快速开始（现有资产）

### 可执行本体起步套件

```powershell
cd enterprise-ontology-kit
python demo.py                 # 10 步闭环演示
python build_explorer.py       # 生成 out/explorer.html
python -m unittest discover -s tests -v
```

### 行业知识库框架

```powershell
cd industry-knowledge-framework
pip install cryptography
python app.py                  # 打开 http://127.0.0.1:8765
python -m unittest discover -s tests -p "test_*.py" -v
```

## 近期里程碑（详见路线图）

| 阶段 | 时间 | 主题 | 核心交付 |
|---|---|---|---|
| P0 | 第 1–2 周 | 基线整理 | 仓库结构、CI、文档与 ADR、测试基线 |
| P1 | 第 3–6 周 | 本体语言 v2 与引擎加固 | Schema 校验器、兼容性检查、可插拔存储、Action 运行时补强 |
| P2 | 第 7–10 周 | 知识库层 | 内容模型、混合检索、知识装配、质量评估、62 包导入 |
| P3 | 第 11–14 周 | Agent 接入 | MCP 工具网关、工具授权、上下文预算、审计 |
| P4 | 第 15–18 周 | 企业级治理 | 身份接入、策略引擎、在线授权、审计检索、部署与可观测 |
| P5 | 持续 | 规模化与生态 | 多租户、连接器生态、SDK、行业模板与认证 |

## 重要边界与提醒

- **演示密钥**：`industry-knowledge-framework/admin/keys/` 当前为演示密钥（口令见框架 README）。正式使用前必须重新生成；私钥已在 `.gitignore` 中排除，**不要提交或分发**。
- **内容版权**：`scenario-case-library/` 标注 WorkBuddy 来源与"虚构案例"声明，对外分发前请确认授权并保留来源与免责声明。
- **授权边界**：当前离线授权是治理锁，不是 DRM；开源客户端可被修改、本地状态可被删除。更强控制需按安全文档升级为在线授权服务或内容加密。
- **原型定位**：`enterprise-ontology-kit` 为教学原型，无真实连接器、真实身份认证与外部写回适配器；真实数据接入前请完成脱敏与合规评估。

## 参考

- [Executable Ontology Handbook](https://awch-d.github.io/Executable-Ontology-Handbook/)
- [Palantir Ontology 官方文档](https://www.palantir.com/docs/foundry/ontology/overview/)
- [Thomas R. Gruber (1993)](https://tomgruber.org/writing/ontolingua-kaj-1993/)

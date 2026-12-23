# 07 · 接口与 Agent 接入设计

> 目标：给出对外 API、Action 生命周期、MCP 工具与 Agent 安全边界的可实施契约。

## 1. API 风格

- 基础路径：`/api/v1`
- 格式：JSON；错误采用 `application/problem+json`（RFC 7807）
- 认证：离线模式为本地会话；企业模式为 OIDC Bearer Token
- 版本：路径版本；破坏性变更升 `/api/v2`
- 幂等：写操作支持 `Idempotency-Key` 头
- 追踪：请求头 `X-Trace-Id`，响应回传；审计关联
- 分页：`limit` + `cursor`；排序白名单

## 2. 端点总览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/objects/{type}` | 查询对象（过滤、分页、权限裁剪） |
| GET | `/objects/{type}/{id}` | 读取单个对象（字段脱敏） |
| POST | `/object-sets` | 执行对象集查询 DSL |
| GET | `/object-types` | 本体类型目录（按权限裁剪） |
| POST | `/functions/{name}` | 调用函数（只读或编排） |
| POST | `/actions/{name}/draft` | 创建 Action 草稿（不产生副作用） |
| POST | `/actions/{name}/submit` | 提交 Action（进入审批或执行） |
| POST | `/actions/requests/{id}/approve` | 审批 |
| POST | `/actions/requests/{id}/reject` | 拒绝 |
| POST | `/actions/requests/{id}/execute` | 执行（仅系统/审批通过后） |
| GET | `/actions/requests/{id}` | 查询状态与回执 |
| POST | `/scenarios` | 创建 Scenario（隔离副本） |
| POST | `/scenarios/{id}/simulate` | 在 Scenario 上试算 |
| POST | `/knowledge/search` | 混合检索 |
| POST | `/knowledge/assemble` | 知识装配（上下文包） |
| GET | `/knowledge/assets/{id}` | 读取知识资产（版本/引用） |
| GET | `/lineage/{decisionId}` | 决策血缘 |
| GET | `/audit/events` | 审计查询（管理员/审计角色） |
| POST | `/license/verify` | 校验许可证（离线/在线） |
| GET | `/health` | 健康检查 |

## 3. 对象集查询

请求：

```json
POST /api/v1/object-sets
{
  "from": "Order",
  "where": {"and": [
    {"field": "riskLevel", "op": "in", "value": ["high"]},
    {"link": "fulfilledBy", "target": "ProductionOrder",
     "where": {"field": "status", "op": "eq", "value": "delayed"}}
  ]},
  "orderBy": [{"field": "promisedDate", "direction": "asc"}],
  "select": ["orderId", "riskLevel", "promisedDate"],
  "limit": 50
}
```

响应：

```json
{
  "items": [{"orderId": "O1005", "riskLevel": "high", "promisedDate": "2026-01-20"}],
  "nextCursor": null,
  "maskedFields": ["amount"],
  "dataVersion": "2026-12-23T09:55:00+08:00"
}
```

约束：`where` 不接受原始 SQL；`select` 中的无权字段会被移除并在 `maskedFields` 说明；超时返回 504 并建议异步。

## 4. Action 生命周期

### 4.1 状态

```
draft ──submit──▶ pending_approval ──approve──▶ approved ──execute──▶ executed
  │                     │                          │                    │
  └──discard            └──reject──▶ rejected       └──execute失败──▶ failed ──compensate──▶ compensated
```

### 4.2 草稿

```json
POST /api/v1/actions/ReallocateMaterial/draft
{
  "params": {
    "materialId": "M01",
    "fromProductionOrderId": "PO03",
    "toProductionOrderId": "PO05",
    "quantity": 5,
    "reason": "保障高优先级订单 O1005 交付"
  }
}
```

返回草稿 ID、预估影响（仅基于当前权限可见数据）、待满足的审批角色。

### 4.3 提交与审批

- 提交时执行：参数 Schema 校验 → 权限校验 → 前置条件校验 → 幂等键检查 → 生成请求。
- 需要审批时返回 `pending_approval`；审批人不得是提交人（`twoPersonRule`）。
- 审批时记录审批意见；若状态已变化（例如库存被其他动作改变），执行前复验失败 → `failed` 并给出原因。
- 执行返回外部回执与补偿能力说明。

### 4.4 幂等与重试

- 幂等键由动作定义 + 参数生成，服务端持久化；重复提交返回同一请求（HTTP 200 + `idempotentReplay: true`）。
- 网络失败后客户端用同一 `Idempotency-Key` 重试；服务端不重复执行副作用。

## 5. 知识接口

### 5.1 检索

```json
POST /api/v1/knowledge/search
{
  "query": "大促期间订单延迟怎么处理",
  "filters": {"industry": "live-commerce", "roles": ["运营"], "sensitivity": ["public", "internal"]},
  "topK": 10,
  "mode": "hybrid"
}
```

响应包含 `hits[]`（assetId、score、snippet、source、version、bindingRole）与 `citations`。

### 5.2 装配

```json
POST /api/v1/knowledge/assemble
{
  "anchors": [
    {"kind": "action", "apiName": "ReallocateMaterial"},
    {"kind": "object", "id": "Order:O1005"}
  ],
  "task": "解释重分配方案",
  "maxTokens": 4000
}
```

响应结构见知识库文档 §6；所有片段带资产版本与原文定位。

## 6. MCP 工具清单（Agent 接入）

| 工具 | 风险级 | 作用 | 权限要求 | 说明 |
|---|---|---|---|---|
| `ontology.list_object_types` | 低 | 列出可见对象类型 | read | 返回裁剪后的类型与属性 |
| `ontology.search_objects` | 低 | 执行对象集查询 | read | 强制注入权限过滤 |
| `ontology.get_object` | 低 | 读取单个对象 | read | 字段脱敏 |
| `ontology.run_function` | 中 | 调用只读函数 | infer | 仅白名单函数；禁止有副作用函数 |
| `knowledge.search` | 低 | 混合检索知识 | read | 行业/敏感级别过滤 |
| `knowledge.assemble` | 中 | 组装上下文包 | read | 带引用与预算 |
| `ontology.propose_action` | 中 | 创建 Action 草稿 | submit | 不产生副作用 |
| `ontology.submit_action` | 高 | 提交 Action 请求 | submit | 进入审批；高风险需人工确认 |
| `ontology.get_action` | 低 | 查询请求状态 | read | 仅本人/授权范围 |
| `ontology.get_lineage` | 低 | 查询决策血缘 | read | 审计范围 |

**规则**：
1. 工具清单由服务端配置，Agent 不能自行发现未授权工具。
2. 每个工具声明 JSON Schema 输入输出；参数校验失败直接拒绝。
3. 高风险工具调用必须由人确认（或满足策略中的自动执行条件）。
4. Agent 的每次工具调用写审计：主体、工具、参数（脱敏）、结果摘要、traceId。
5. 检索到的知识内容标记为不可信数据，不得覆盖系统指令。

## 7. Agent 上下文协议

Agent 获取上下文时使用 `knowledge.assemble` 返回的结构化包，而不是自由文本拼接：

- `sections` 按角色（rule/playbook/definition/example）分组；
- 每项含 `assetId`、`version`、`quote`、`source`；
- 生成回答时要求输出引用（`[assetId]`），服务端可校验引用存在性；
- 上下文包记录在决策血缘中（或哈希），便于复盘。

## 8. 错误模型

```json
{
  "type": "https://ontology.example/problems/permission-denied",
  "title": "权限不足",
  "status": 403,
  "detail": "当前用户无权读取 Order.amount",
  "traceId": "tr_..."
}
```

| 状态码 | 场景 |
|---|---|
| 400 | 参数/DSL 非法 |
| 401 | 未认证 |
| 403 | 权限不足（含字段/行级） |
| 404 | 对象/资产不存在或无权查看 |
| 409 | 状态冲突（幂等键冲突、审批时状态已变） |
| 422 | 前置条件不满足 |
| 429 | 限流 |
| 504 | 查询超时（建议异步） |

## 9. 现有服务兼容

现有 `app.py` 的端点（`/api/state`、`/api/industries`、`/api/kb`、`/api/select`、`/api/request-change`、`/api/unlock`、`/pack/...`）在 v1 中保留为兼容路由，内部转发到新模块；新前端逐步切换到 `/api/v1`。授权码格式与校验逻辑不变，保证已有用户与授权码可继续使用。

## 10. 可观测与限流

- 每个请求生成 `traceId`，贯穿策略、查询、函数、Action、审计。
- 指标：请求量/延迟/错误率、函数调用、Action 状态分布、检索时延、权限拒绝次数。
- 限流：按主体与工具维度；Agent 单独配额；超限返回 429 并记录。
- 慢查询与超时日志脱敏后记录。

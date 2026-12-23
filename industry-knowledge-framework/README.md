# 行业知识库框架（选择 → 锁定 → 管理员授权变更）

> 基于《场景案例库综合包》构建的**通用行业知识库框架**：用户下载后按自己的行业选择一个行业库，立即锁定；再次变更行业需要管理员签发的授权码。
>
> 技术栈：Python 标准库 + `cryptography`（Ed25519 签名），无数据库、无外部服务，离线可运行。

![选择页](docs/screenshots/select.png)

![知识库页](docs/screenshots/kb.png)

---

## 1. 它能做什么

- **62 个行业场景库**（来自综合包：制造业与工业、信息技术、数字内容、消费零售、金融、医疗健康、教育科研、能源公用事业、交通物流、政务公共、建筑文旅农业、新行业案例库），共 **515 个场景**。
- 每个行业包包含：场景卡片、SOP、Prompt、预期输出、样例数据、工具页（如有）、工作台（如有）、Skill 文档、原始文件副本。
- 首次启动 → 选择行业 → 确认锁定；锁定后只展示该行业知识库，不能自行改选。
- 需要变更 → 生成申请码（REQ1）→ 管理员签发授权码（IKF1）→ 输入后切换并重新锁定。
- 授权码**绑定机器指纹、当前行业、目标行业、有效期、一次性 nonce**，Ed25519 签名防伪造，重放会被拒绝。
- 行业包带**摘要 + 管理员签名**，被改动会被检测；状态文件 HMAC + 多副本校验，篡改需管理员恢复码。
- 知识库支持：场景检索、角色筛选、SOP/Prompt/输出/工具/场景卡分页查看、打开工作台与工具页。

---

## 2. 快速开始

### 2.1 环境

- Python 3.9+
- 安装依赖（唯一第三方依赖，开源免费）：

```powershell
pip install cryptography
```

### 2.2 从综合包构建行业包（仅管理员/框架维护者做一次）

```powershell
# 1) 解压《场景案例库综合包》到任意目录，例如 ..\scenario-case-library\场景案例库综合包
# 2) 生成管理员密钥对（公钥自动复制到框架根目录 public_key.pem）
python admin\admin_tool.py keygen --out admin\keys --passphrase "你的强口令"

# 3) 构建并签名 62 个行业包（输出到 packs/）
python build_library.py --source "..\scenario-case-library\场景案例库综合包" `
  --sign-key admin\keys\admin_private.pem --passphrase "你的强口令"
```

> 已构建好的 `packs/` 已在本仓库中，可直接运行；换电脑/换密钥时重新构建即可。
> **私钥不要分发给用户**，`admin/` 目录不要进入客户端分发包。

### 2.3 启动框架

```powershell
python app.py
# 打开 http://127.0.0.1:8765
```

首次打开显示选择页：选择行业 → 确认锁定 → 进入该行业知识库。

### 2.4 变更行业（管理员流程）

1. 用户在页面点「变更行业（需授权码）」→ 选目标行业 → 「生成申请码」→ 复制 `REQ1...` 发给管理员。
2. 管理员签发（7 天有效）：

```powershell
python admin\admin_tool.py issue --request "REQ1..." --days 7
```

3. 管理员把输出的 `IKF1...` 发回用户；用户在弹窗粘贴 → 「验证并切换」。
4. 切换成功后会重新锁定到目标行业。

管理员也可手工签发（不依赖申请码）：

```powershell
python admin\admin_tool.py issue --machine <32位机器指纹> --from lib-aaa --to lib-bbb --days 7
```

查看机器指纹：页面顶栏状态或启动日志；或 `GET /api/state`。

### 2.5 异常恢复

若本地状态被修改/副本不一致，页面显示「锁定状态异常」：
1. 点「生成恢复申请码」；
2. 管理员签发 `--from "*" --to "*"` 的恢复码；
3. 用户输入后进入重新选择，选择后重新锁定。

---

## 3. 目录结构

```
industry-knowledge-framework/
├── app.py                  # 本地服务（127.0.0.1）+ API
├── license.py              # Ed25519 授权码、机器指纹、申请码
├── state_store.py          # 锁定状态 HMAC + 多副本 + 注册表
├── pack_utils.py           # 行业包摘要/签名消息
├── build_library.py        # 从综合包构建行业包
├── build_release.py        # 生成客户端分发包（排除 admin/keys 等）
├── public_key.pem          # 客户端内置公钥（由 keygen 生成）
├── web/                    # 前端（无外部依赖）
│   ├── index.html
│   ├── app.js
│   └── style.css
├── packs/                  # 62 个行业包 + index.json
├── admin/                  # 管理员工具与私钥（不要分发）
│   ├── admin_tool.py
│   └── keys/
├── docs/
│   ├── 授权机制设计.md      # 威胁模型、方案对比、实现细节、在线方案
│   └── 使用与分发说明.md
├── tests/
│   ├── test_license.py     # 12 项单元测试
│   └── live_check.py       # 14 步端到端联调
├── start.bat / start.sh    # 双击启动
├── LICENSE                 # MIT（代码）
└── README.md
```

---

## 4. 授权机制一页速览

```
用户申请码：REQ1.<b64url({"machine","from","to","iat","app"})>
授权码：    IKF1.<b64url(payload)>.<b64url(Ed25519签名)>
payload：   {v, typ, machine, from, to, iat, exp, nonce, note, iss}
```

- 私钥只在管理员手里；客户端只内置公钥 → **无法伪造授权码**。
- 机器指纹绑定 → **不能跨机使用**；`from` 绑定当前行业 → **不能拿旧码乱切**；`nonce` + 有效期 → **不能重放**。
- 状态 HMAC + 三副本 + 行业包摘要/签名 → **防篡改**。
- 诚实说明：开源客户端可被改、本地状态可被删、已解锁内容可被复制；要真正防绕过，请升级到文档中的**在线授权服务**或**内容加密**方案。

完整分析与对比见 [docs/授权机制设计.md](docs/授权机制设计.md)。

---

## 5. 分发

```powershell
python build_release.py
# 生成 dist/industry-knowledge-framework-1.0.0.zip（客户端版，不含 admin/、state/、out/）
```

分发包包含：`app.py`、`license.py`、`state_store.py`、`pack_utils.py`、`public_key.pem`、`web/`、`packs/`、`README.md`、`docs/`、`start.bat`、`start.sh`、`LICENSE`。
**不包含**：`admin/`（私钥与签发工具）、`state/`、`out/`、`tests/`。

用户拿到 zip 解压后：安装 Python 与 `cryptography` → 双击 `start.bat`（或 `python app.py`）→ 打开浏览器选择行业并锁定。

---

## 6. 测试

```powershell
python -m unittest discover -s tests -p "test_*.py" -v   # 12 项单元测试
python tests\live_check.py                                # 14 步端到端
```

---

## 7. 说明与边界

- 框架代码采用 MIT；`cryptography` 为 Apache-2.0/BSD；全部开源免费。
- 行业内容来自你提供的《场景案例库综合包》，其中标注了 WorkBuddy 来源与"虚构案例"声明。**对外分发前请确认内容分发/商用授权**，并保留来源与免责声明。
- 机器指纹为哈希值，不上传原始机器信息；无网络请求、无遥测。
- 本项目是本地工具框架，不是 DRM 产品；"锁定"首先是治理锁，配合管理员授权码与在线服务才能形成强控制。

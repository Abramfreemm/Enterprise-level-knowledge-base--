# 管理员目录（不要随客户端分发）

这里包含：

- `admin_tool.py`：生成密钥、签发/校验授权码。
- `keys/admin_private.pem`：管理员私钥（**最高机密**，不要提交 Git、不要发给用户、不要打进分发包）。
- `keys/public_key.pem`：公钥副本（客户端根目录也有一份 `public_key.pem`）。

## 快速命令

```powershell
# 生成密钥（公钥自动复制到客户端根目录）
python admin\admin_tool.py keygen --out admin\keys --passphrase "你的强口令"

# 按用户申请码签发变更授权码
python admin\admin_tool.py issue --request "REQ1..." --days 7

# 手工按机器指纹签发
python admin\admin_tool.py issue --machine <32位机器指纹> --from lib-aaa --to lib-bbb --days 7

# 放行自选（1 小时内有效）
python admin\admin_tool.py issue --machine <机器指纹> --from lib-aaa --to "*" --days 1

# 异常恢复（from=* to=*）
python admin\admin_tool.py issue --machine <机器指纹> --from "*" --to "*" --days 1

# 解析/校验
python admin\admin_tool.py decode --code "IKF1..."
python admin\admin_tool.py verify --code "IKF1..." --machine <机器指纹> --current lib-aaa
```

## 注意

1. 当前仓库里的演示密钥口令是 `ikf-admin-2026`；**正式分发前必须重新生成密钥并更换口令**。
2. 私钥离线备份两份，口令单独保存。
3. 每次签发建议记录：时间、申请人、机器指纹、当前行业、目标行业、有效期、原因。
4. 打包分发用 `python build_release.py`，它会排除整个 `admin/` 目录。
5. 离线方案的授权码无法即时吊销；需要吊销/审计/限设备时，升级到 `docs/授权机制设计.md` 第 5 节的在线授权服务。

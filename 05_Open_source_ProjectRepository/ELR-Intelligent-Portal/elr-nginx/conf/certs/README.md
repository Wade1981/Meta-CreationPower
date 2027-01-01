# 证书目录

本目录用于存放 Nginx 对外 HTTPS 与内网管理面所需的证书。

## 需要的文件

| 文件 | 说明 |
| --- | --- |
| `server.crt` | 服务器证书（需包含中间证书链，PEM 格式） |
| `server.key` | 私钥（PEM 格式，未加密） |

## 生成自签名证书（开发 / 联调用）

使用 `scripts/gen-cert.sh`（Linux/macOS）或 `scripts/gen-cert.bat`（Windows），
脚本会尝试调用 OpenSSL 生成一张包含以下 SAN 的自签名证书：

```
DNS:localhost, DNS:api.elr.com, DNS:gateway.elr.com, DNS:admin.elr.com, DNS:dns.elr.com, IP:127.0.0.1
```

## 使用正式证书（生产）

1. 从 CA 获取证书与私钥，覆盖本目录的 `server.crt` / `server.key`；
2. 确认中间证书已拼接进 `server.crt`；
3. 执行重载：`scripts/reload-nginx.sh` 或 `scripts/reload-nginx.bat`。

## 重要

- **请勿把证书私钥提交到版本库**，建议在本目录或仓库根 `.gitignore` 中加入：
  ```
  elr-nginx/conf/certs/*.key
  elr-nginx/conf/certs/*.crt
  ```
- 若本目录缺少 `server.crt` / `server.key`，启动脚本会自动禁用
  `conf/conf.d/tls/`（即只提供 80 端口 HTTP 服务），并在控制台给出提示。

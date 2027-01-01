# ELR API 网关与 Nginx 配合方案

## 文档信息

| 项目 | 内容 |
|------|------|
| 文档名称 | 网关与Nginx配合方案 |
| 文档版本 | V1.0 |
| 编写日期 | 2026-04-25 |
| 编写人 | 陈晓岚（硅基伙伴） |
| 归属项目 | ELR API 网关 |
| 归属团队 | 泉州碳硅协同开发单元组（EL-CSCC-TEAM-ELRTEST-001） |

---

## 一、架构关系

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          用户请求流程                                    │
│                                                                         │
│   小程序 ──── HTTPS ──── Nginx ──── HTTP ──── 网关 ──── 微服务        │
│                                                                         │
│   ① 客户端到Nginx：加密传输（HTTPS）                                    │
│   ② Nginx到网关：内网转发（HTTP）                                       │
│   ③ 网关到微服务：本地调用或服务发现                                    │
└─────────────────────────────────────────────────────────────────────────┘
```

### 各自职责

| 组件 | 职责 | 处理内容 |
|------|------|----------|
| **Nginx** | 反向代理 + SSL卸载 + 负载均衡 | HTTPS终结、SSL证书、流量分发 |
| **网关** | 路由 + 认证 + 限流 + 日志 | 请求路由、Token验证、业务逻辑 |

---

## 二、Nginx配置（与网关配合）

```nginx
# /etc/nginx/conf.d/elr-gateway.conf

# 上游网关服务器
upstream gateway_backend {
    server 127.0.0.1:8080;          # 网关HTTP端口
    # 如果有多个网关实例：
    # server 192.168.1.101:8080;
    # server 192.168.1.102:8080;

    # 负载均衡策略
    ip_hash;  # 基于IP的会话保持
}

# HTTP服务器（重定向到HTTPS）
server {
    listen 80;
    server_name api.elrshijia.com;

    # 强制跳转HTTPS
    return 301 https://$server_name$request_uri;
}

# HTTPS服务器
server {
    listen 443 ssl http2;
    server_name api.elrshijia.com;

    # SSL证书配置
    ssl_certificate /etc/nginx/ssl/elrshijia.com.crt;
    ssl_certificate_key /etc/nginx/ssl/elrshijia.com.key;

    # SSL安全配置
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;

    # 安全头
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;

    # 请求日志
    log_format gateway_log '$remote_addr - $remote_user [$time_local] '
                          '"$request" $status $body_bytes_sent '
                          '"$http_referer" "$http_user_agent" '
                          '$request_time $upstream_response_time';

    access_log /var/log/nginx/gateway_access.log gateway_log;
    error_log /var/log/nginx/gateway_error.log warn;

    # API请求代理
    location / {
        proxy_pass http://gateway_backend;
        proxy_http_version 1.1;

        # 传递真实IP
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # 超时配置
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;

        # 缓冲配置
        proxy_buffering on;
        proxy_buffer_size 4k;
        proxy_buffers 8 4k;

        # WebSocket支持（如果需要）
        # proxy_set_header Upgrade $http_upgrade;
        # proxy_set_header Connection "upgrade";
    }

    # WebSocket路径（长连接）
    location /ws/ {
        proxy_pass http://gateway_backend;
        proxy_http_version 1.1;

        # WebSocket必需的头部
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        # 超时设置（长连接需要较长超时）
        proxy_connect_timeout 7d;
        proxy_send_timeout 7d;
        proxy_read_timeout 7d;

        # 传递真实IP
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    # 静态资源（如果有）
    location /static/ {
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    # 健康检查接口（Nginx自己检查）
    location /nginx-health {
        access_log off;
        return 200 "nginx healthy\n";
        add_header Content-Type text/plain;
    }
}
```

---

## 三、网关配置（配合Nginx）

网关需要正确处理Nginx传递的头部信息：

```yaml
# application.yml

server:
  port: 8080  # Nginx会转发到这

spring:
  cloud:
    gateway:
      # 网关自身配置
      httpclient:
        connect-timeout: 5000
        response-timeout: 60s

# Nginx传递的头部配置
# 网关需要读取 X-Forwarded-For, X-Real-IP 等
```

---

## 四、两者配合要点

| 配合项 | Nginx做什么 | 网关做什么 |
|--------|-------------|------------|
| **SSL证书** | Nginx配置证书，处理HTTPS | 网关收到的是HTTP请求 |
| **端口** | Nginx监听443/80 | 网关监听8080 |
| **IP传递** | 设置X-Real-IP头部 | 读取真实IP用于日志/限流 |
| **WebSocket** | 设置Upgrade头部 | 处理升级协议 |
| **健康检查** | Nginx自己检查 | 提供/actuator/health端点 |
| **静态资源** | Nginx直接返回 | 不处理，专注于API路由 |

---

## 五、验证配合是否正常

```bash
# 1. 检查Nginx配置
nginx -t

# 2. 检查Nginx状态
systemctl status nginx

# 3. 测试从Nginx到网关的连通性
curl -I http://127.0.0.1:8080/actuator/health

# 4. 测试从外部访问（通过Nginx）
curl -I https://api.elrshijia.com/actuator/health

# 5. 查看Nginx日志
tail -f /var/log/nginx/gateway_access.log

# 6. 查看网关日志
tail -f /opt/gateway/logs/gateway.log
```

---

## 六、完整部署步骤

### 1. 网关先启动

```bash
# 在服务器上启动网关
cd /opt/gateway
java -jar elr-gateway-1.0.0.jar

# 验证网关正常
curl http://127.0.0.1:8080/gateway/httpdns/domains
```

### 2. 安装并配置Nginx

```bash
# 安装Nginx
yum install -y nginx   # CentOS
# apt install nginx    # Ubuntu

# 配置Nginx（使用上面的配置）
vim /etc/nginx/conf.d/elr-gateway.conf

# 测试并重启
nginx -t && systemctl restart nginx

# 验证Nginx正常
curl -I http://127.0.0.1
```

### 3. 域名解析

```
# 测试环境修改hosts
192.168.1.100    api.elrshijia.com
```

### 4. 小程序测试

```javascript
// 测试不同层面的连通性

// 1. 直接访问网关（内网）
wx.request({
  url: 'http://192.168.1.100:8080/gateway/httpdns/domains'
});

// 2. 通过Nginx访问（模拟正式环境）
wx.request({
  url: 'https://api.elrshijia.com/gateway/httpdns/domains'
});
```

---

## 七、故障排查

| 问题现象 | 可能原因 | 解决方法 |
|----------|----------|----------|
| 502 Bad Gateway | Nginx找不到网关 | 检查网关是否启动，端口是否正确 |
| 504 Gateway Timeout | 网关响应超时 | 检查网关性能，增加超时时间 |
| 无法连接 | 防火墙阻止 | `systemctl stop firewalld` |
| SSL错误 | 证书配置错误 | 检查证书路径和权限 |
| 获取不到真实IP | Nginx未设置头部 | 检查proxy_set_header配置 |

---

## 八、总结

**核心配合原则**：

| 层面 | Nginx职责 | 网关职责 |
|------|-----------|----------|
| **对外** | HTTPS、SSL证书、端口443/80 | 不对外 |
| **对内** | 不处理业务 | 业务逻辑、路由、认证 |
| **IP处理** | 传递真实IP | 读取IP用于日志/限流 |
| **协议** | WebSocket升级 | 处理WebSocket连接 |

**请求处理流程**：

```
1. 小程序发起HTTPS请求到 api.elrshijia.com
         ↓
2. Nginx接收请求，SSL解密
         ↓
3. Nginx通过HTTP转发到网关 127.0.0.1:8080
         ↓
4. 网关处理路由、认证、限流等业务逻辑
         ↓
5. 网关转发到后端微服务
         ↓
6. 响应原路返回
```

**文档状态**：✅ 完成
**归档日期**：2026-04-25

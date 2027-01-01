#!/usr/bin/env sh
# ============================================================================
# ELR-Nginx 启动（第二关）
# ============================================================================
set -e
. "$(dirname "$0")/_env.sh"

echo "============================================================"
echo "  ELR-Nginx 启动（第二关）"
echo "  prefix : $ELR_NGINX_PREFIX"
echo "  nginx  : $NGINX_BIN"
echo "============================================================"

if ! command -v "$NGINX_BIN" >/dev/null 2>&1 && [ ! -x "$NGINX_BIN" ]; then
    echo "[错误] 未找到 Nginx：$NGINX_BIN"
    echo "       请设置 NGINX_BIN 或 NGINX_HOME，或把 nginx 加入 PATH。"
    exit 1
fi

# ---------- 1. 准备运行目录 ----------
mkdir -p "$ELR_NGINX_PREFIX/logs" \
         "$ELR_NGINX_PREFIX/temp/client_body" \
         "$ELR_NGINX_PREFIX/temp/proxy" \
         "$ELR_NGINX_PREFIX/temp/fastcgi" \
         "$ELR_NGINX_PREFIX/temp/uwsgi" \
         "$ELR_NGINX_PREFIX/temp/scgi" \
         "$ELR_NGINX_CERTS"

# ---------- 2. 证书就绪则启用 TLS 分片，否则临时禁用 ----------
if [ -f "$ELR_NGINX_CERTS/server.crt" ] && [ -f "$ELR_NGINX_CERTS/server.key" ]; then
    if [ -d "$ELR_NGINX_TLS_DISABLED" ]; then
        mv "$ELR_NGINX_TLS_DISABLED" "$ELR_NGINX_TLS_DIR"
    fi
else
    echo "[警告] 未找到证书 $ELR_NGINX_CERTS/server.crt / server.key"
    echo "       本次仅启用 80 端口 HTTP；如需 HTTPS 请先执行 scripts/gen-cert.sh。"
    if [ -d "$ELR_NGINX_TLS_DIR" ]; then
        mv "$ELR_NGINX_TLS_DIR" "$ELR_NGINX_TLS_DISABLED"
    fi
fi

# ---------- 3. 配置校验 ----------
"$NGINX_BIN" -p "$ELR_NGINX_PREFIX/" -c "$ELR_NGINX_CONF" -t

# ---------- 4. 启动 / 重载 ----------
if pgrep -f "nginx: master" >/dev/null 2>&1; then
    echo "[信息] Nginx 已在运行，改为重载配置..."
    "$NGINX_BIN" -p "$ELR_NGINX_PREFIX/" -c "$ELR_NGINX_CONF" -s reload
    echo "[完成] 配置已重载。"
else
    "$NGINX_BIN" -p "$ELR_NGINX_PREFIX/" -c "$ELR_NGINX_CONF"
    echo "[完成] ELR-Nginx 已启动。"
fi

echo
echo "  业务入口 : http://$ELR_PUBLIC_HOST/          （301 跳转 HTTPS）"
echo "  浅探针   : http://$ELR_PUBLIC_HOST/healthz"
echo "  管理面   : https://$ELR_PUBLIC_HOST:8443/    （需证书，仅内网可达）"
echo "  上游网关 : $ELR_GATEWAY"
echo "  解析服务 : $ELR_DNS_API"
echo "  日志目录 : $ELR_NGINX_PREFIX/logs/"

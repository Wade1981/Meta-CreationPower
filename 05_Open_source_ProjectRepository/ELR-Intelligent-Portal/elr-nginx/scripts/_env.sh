#!/usr/bin/env sh
# ============================================================================
# ELR-Nginx 公共环境变量（由其他脚本 source 引入，请勿单独执行）
# 用法： . "$(dirname "$0")/_env.sh"
# ============================================================================

_ELR_SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
export ELR_NGINX_PREFIX="$(cd "$_ELR_SCRIPT_DIR/.." && pwd)"

# Nginx 可执行文件：优先 NGINX_BIN，其次 NGINX_HOME/sbin/nginx，最后取 PATH 中的 nginx
if [ -n "${NGINX_BIN:-}" ]; then
    :
elif [ -n "${NGINX_HOME:-}" ] && [ -x "$NGINX_HOME/sbin/nginx" ]; then
    NGINX_BIN="$NGINX_HOME/sbin/nginx"
else
    NGINX_BIN="nginx"
fi
export NGINX_BIN

export ELR_NGINX_CONF="conf/nginx.conf"
export ELR_NGINX_CERTS="$ELR_NGINX_PREFIX/conf/certs"
export ELR_NGINX_TLS_DIR="$ELR_NGINX_PREFIX/conf/conf.d/tls"
export ELR_NGINX_TLS_DISABLED="$ELR_NGINX_PREFIX/conf/conf.d/tls.disabled"

# 三关地址
export ELR_DNS_API="${ELR_DNS_API:-http://127.0.0.1:8082}"
export ELR_GATEWAY="${ELR_GATEWAY:-http://127.0.0.1:8080}"
export ELR_PUBLIC_HOST="${ELR_PUBLIC_HOST:-api.elr.com}"
export ELR_RESOLVE_DOMAIN="${ELR_RESOLVE_DOMAIN:-api.elr.com}"
export ELR_NGINX_PORT="${ELR_NGINX_PORT:-443}"

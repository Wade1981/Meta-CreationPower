#!/usr/bin/env sh
# ============================================================================
# ELR-Nginx 零中断重载（先校验，再 reload）
# ============================================================================
set -e
. "$(dirname "$0")/_env.sh"

echo "[ELR-Nginx] 校验配置..."
"$NGINX_BIN" -p "$ELR_NGINX_PREFIX/" -c "$ELR_NGINX_CONF" -t

echo "[ELR-Nginx] 零中断重载配置..."
"$NGINX_BIN" -p "$ELR_NGINX_PREFIX/" -c "$ELR_NGINX_CONF" -s reload
echo "[完成] 配置已重载，无需重启进程。"

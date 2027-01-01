#!/usr/bin/env sh
# ============================================================================
# ELR-Nginx 优雅停止
# ============================================================================
. "$(dirname "$0")/_env.sh"

if ! command -v "$NGINX_BIN" >/dev/null 2>&1 && [ ! -x "$NGINX_BIN" ]; then
    echo "[错误] 未找到 Nginx：$NGINX_BIN"
    exit 1
fi

echo "[ELR-Nginx] 正在优雅停止（等待现有请求处理完毕）..."
if "$NGINX_BIN" -p "$ELR_NGINX_PREFIX/" -c "$ELR_NGINX_CONF" -s quit; then
    echo "[完成] ELR-Nginx 已停止。"
else
    echo "[警告] 优雅停止失败（可能进程未运行），尝试强制停止..."
    pkill -f "nginx: master" >/dev/null 2>&1 || true
fi

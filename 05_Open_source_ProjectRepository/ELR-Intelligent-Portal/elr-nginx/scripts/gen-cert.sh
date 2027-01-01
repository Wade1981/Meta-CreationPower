#!/usr/bin/env sh
# ============================================================================
# 生成自签名证书（仅用于开发/联调；生产请使用 CA 签发的正式证书）
# ============================================================================
set -e
. "$(dirname "$0")/_env.sh"

if ! command -v openssl >/dev/null 2>&1; then
    echo "[错误] 未找到 openssl。请安装后重试，或直接把正式证书放到："
    echo "        $ELR_NGINX_CERTS/server.crt"
    echo "        $ELR_NGINX_CERTS/server.key"
    exit 1
fi

mkdir -p "$ELR_NGINX_CERTS"

DAYS="${1:-825}"

echo "[ELR-Nginx] 生成自签名证书（有效期 ${DAYS} 天）..."
openssl req -x509 -nodes -newkey rsa:2048 -days "$DAYS" \
  -keyout "$ELR_NGINX_CERTS/server.key" \
  -out    "$ELR_NGINX_CERTS/server.crt" \
  -subj   "/C=CN/ST=Fujian/L=Quanzhou/O=ELR/OU=ELR-Nginx/CN=$ELR_PUBLIC_HOST" \
  -addext "subjectAltName=DNS:localhost,DNS:$ELR_PUBLIC_HOST,DNS:gateway.elr.com,DNS:admin.elr.com,DNS:dns.elr.com,IP:127.0.0.1"

chmod 600 "$ELR_NGINX_CERTS/server.key" 2>/dev/null || true

echo "[完成] 证书已生成："
echo "       $ELR_NGINX_CERTS/server.crt"
echo "       $ELR_NGINX_CERTS/server.key"
echo "       执行 scripts/reload-nginx.sh 使 HTTPS 生效。"

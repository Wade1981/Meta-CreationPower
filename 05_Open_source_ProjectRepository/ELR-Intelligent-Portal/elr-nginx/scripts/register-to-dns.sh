#!/usr/bin/env sh
# ============================================================================
# 把本 Nginx 节点注册到第一关 elr-dns，使其参与 HttpDNS 加权解析。
#
# 用法：
#   ./register-to-dns.sh <节点IP> [权重] [域名]
# 示例：
#   ./register-to-dns.sh 10.0.1.10 50 api.elr.com
#
# 若 elr-dns 配置了 elr.dns.admin-api-key，请先导出：
#   export ELR_DNS_ADMIN_API_KEY=<你的密钥>
# ============================================================================
set -e
. "$(dirname "$0")/_env.sh"

NODE_IP="${1:-}"
WEIGHT="${2:-50}"
DOMAIN="${3:-$ELR_RESOLVE_DOMAIN}"

if [ -z "$NODE_IP" ]; then
    echo "[错误] 必须指定节点 IP。"
    echo "用法: ./register-to-dns.sh <节点IP> [权重] [域名]"
    exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
    echo "[错误] 未找到 curl。"
    exit 1
fi

AUTH_HEADER=""
if [ -n "${ELR_DNS_ADMIN_API_KEY:-}" ]; then
    AUTH_HEADER="X-API-Key: $ELR_DNS_ADMIN_API_KEY"
fi

if [ -n "$AUTH_HEADER" ]; then
    HDR=(-H "$AUTH_HEADER")
else
    HDR=()
fi

echo "[1/2] 注册域名 $DOMAIN ..."
curl -s -o /dev/null -w "  HTTP %{http_code}\n" -X POST "$ELR_DNS_API/api/dns/domains" \
    -H "Content-Type: application/json" "${HDR[@]}" \
    -d "{\"domain_name\":\"$DOMAIN\",\"ttl\":60}"

echo "[2/2] 注册 Nginx 节点 $NODE_IP:$ELR_NGINX_PORT（权重 $WEIGHT）..."
curl -s -o /dev/null -w "  HTTP %{http_code}\n" -X POST "$ELR_DNS_API/api/dns/instances" \
    -H "Content-Type: application/json" "${HDR[@]}" \
    -d "{\"domain_name\":\"$DOMAIN\",\"ip_address\":\"$NODE_IP\",\"port\":$ELR_NGINX_PORT,\"weight\":$WEIGHT,\"region\":\"default\"}"

echo
echo "[验证] 解析结果："
curl -s "$ELR_DNS_API/api/dns/resolve?domain=$DOMAIN"
echo

#!/usr/bin/env sh
# ============================================================================
# 三关协同冒烟测试（对应《三关协同完整方案》§8 的 1~6 条）
# 前置：elr-gateway(8080)、elr-dns(8082)、elr-nginx 均已启动。
# ============================================================================
. "$(dirname "$0")/_env.sh"

if ! command -v curl >/dev/null 2>&1; then
    echo "[错误] 未找到 curl。"
    exit 1
fi

echo "============================================================"
echo "  三关协同冒烟测试"
echo "============================================================"

echo
echo "[1] Nginx 浅探针（期望：elr-nginx-ok）"
curl -s -m 5 "http://$ELR_PUBLIC_HOST/healthz" || echo "  [失败] 无法访问"

echo
echo "[2] HTTP 跳转（期望 301 + Location: https://...）"
curl -s -o /dev/null -w "  HTTP %{http_code}  Location=%{redirect_url}\n" -m 5 "http://$ELR_PUBLIC_HOST/"

echo
echo "[3] 深探针（期望 200 + 网关健康 JSON）"
curl -sk -m 5 -w "\n  HTTP %{http_code}\n" "https://$ELR_PUBLIC_HOST/healthz"

echo
echo "[4] 管理端点防匿名（期望 401/403）"
curl -sk -m 5 -o /dev/null -w "  HTTP %{http_code}\n" "https://$ELR_PUBLIC_HOST/gateway/routes"

echo
echo "[5] HttpDNS 解析 $ELR_RESOLVE_DOMAIN （期望返回已注册 Nginx IP）"
curl -s -m 5 "$ELR_DNS_API/api/dns/resolve?domain=$ELR_RESOLVE_DOMAIN"

echo
echo "[6] 自转发残留检查（期望：未发现指向 127.0.0.1:8082 的 proxy_pass）"
if grep -R -n "proxy_pass" "$ELR_NGINX_PREFIX/conf" 2>/dev/null | grep -q "127.0.0.1:8082"; then
    echo "  [警告] 发现指向 127.0.0.1:8082 的 proxy_pass，请核对。"
else
    echo "  检查通过：无 elr-dns 自指代理。"
fi

echo
echo "============================================================"
echo "  冒烟测试执行完毕，请对照上面的期望值逐条确认。"
echo "============================================================"

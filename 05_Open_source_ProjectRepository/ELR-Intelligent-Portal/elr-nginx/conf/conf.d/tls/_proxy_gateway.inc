# ============================================================================
# 公共代理片段：转发到第三关网关（被 location 通过 include 引入）
# 使用 keepalive 上游时，必须 proxy_http_version 1.1 且清空 Connection 头，
# 否则上游长连接无法复用。
# ============================================================================
proxy_pass                http://elr_gateway;
proxy_http_version        1.1;
proxy_set_header Connection        "";
proxy_set_header Host              $host;
proxy_set_header X-Real-IP         $remote_addr;
proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-Host  $host;
proxy_set_header X-Forwarded-Port  $server_port;
proxy_set_header X-Request-Id      $request_id;

proxy_connect_timeout   3s;
proxy_send_timeout      30s;
proxy_read_timeout      60s;

proxy_buffering         on;
proxy_buffer_size       16k;
proxy_buffers           8 16k;
proxy_busy_buffers_size 32k;

# 上游故障时自动换一台，提升可用性
proxy_next_upstream     error timeout http_502 http_503 http_504;
proxy_next_upstream_tries 3;

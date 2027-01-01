#!/usr/bin/env bash
# ELR-Nginx 自研边缘网关启动脚本（Linux/macOS）
# 用法：./start-elr-nginx.sh [dev|prod]

set -e

PROFILE="${1:-dev}"
JAR="target/elr-nginx-1.0.0.jar"

if [ ! -f "$JAR" ]; then
    echo "未找到 $JAR，正在打包 ..."
    mvn -B -DskipTests package
fi

if [ "$PROFILE" == "prod" ]; then
    echo "启动生产模式：HTTPS 443 + HTTP 80"
    exec java -jar "$JAR" \
        --server.port=443 \
        --server.ssl.enabled=true \
        --server.ssl.key-store=file:config/keystore.p12 \
        --server.ssl.key-store-password=changeit \
        --elr.nginx.plain-http.enabled=true \
        --elr.nginx.plain-http.port=80 \
        --spring.profiles.active=prod
else
    echo "启动开发模式：HTTP 8081"
    exec java -jar "$JAR" --server.port=8081 --spring.profiles.active=dev
fi

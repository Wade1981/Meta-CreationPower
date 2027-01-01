FROM openjdk:17-jdk-slim

# 维护者信息
LABEL maintainer="elr <support@elr.com>"
LABEL description="ELRAPI网关"

# 设置工作目录
WORKDIR /app

# 复制构建产物
COPY target/elr-gateway-*.jar app.jar

# 设置环境变量
ENV JAVA_OPTS="-Xms256m -Xmx512m -XX:+UseG1GC -XX:+HeapDumpOnOutOfMemoryError"
ENV NACOS_HOST=127.0.0.1
ENV NACOS_PORT=8848
ENV REDIS_HOST=127.0.0.1
ENV REDIS_PORT=6379

# 暴露端口
EXPOSE 8080

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD wget -q --spider http://localhost:8080/actuator/health || exit 1

# 启动应用
ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar app.jar"]

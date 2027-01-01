package com.elr.gateway.service.cluster;

import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.utils.CoordinatorClient;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import lombok.extern.slf4j.Slf4j;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

/**
 * 基于自研协调服务的集群配置权威副本存储。
 *
 * <p>与 {@link RedisClusterConfigStore} 同构：把配置快照存为协调服务 Hash，
 * 字段为 {@code version} / {@code payload} / {@code timestamp}。
 * 广播退化为「发布版本号 + 周期对账」，实时性等于对账间隔。</p>
 */
@Slf4j
public class HttpClusterConfigStore implements ClusterConfigStore {

    private static final String FIELD_VERSION = "version";
    private static final String FIELD_PAYLOAD = "payload";
    private static final String FIELD_TIMESTAMP = "timestamp";

    private final CoordinatorClient client;
    private final String configKey;
    private final ObjectMapper objectMapper;

    public HttpClusterConfigStore(CoordinatorClient client, String configKey) {
        this.client = client;
        this.configKey = configKey;
        this.objectMapper = new ObjectMapper();
        this.objectMapper.registerModule(new JavaTimeModule());
        this.objectMapper.disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
        this.objectMapper.disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES);
    }

    @Override
    public String publish(List<GatewayRouteEntity> routes) {
        if (routes == null) {
            return null;
        }
        try {
            String version = buildVersion();
            String payload = objectMapper.writeValueAsString(routes);
            Map<String, String> fields = new LinkedHashMap<>();
            fields.put(FIELD_VERSION, version);
            fields.put(FIELD_PAYLOAD, payload);
            fields.put(FIELD_TIMESTAMP, String.valueOf(System.currentTimeMillis()));
            if (!client.putHash(configKey, fields)) {
                log.warn("发布集群配置权威副本失败（HTTP 非 2xx）: key={}", configKey);
                return null;
            }
            log.info("已发布集群配置权威副本: key={}, version={}, routes={}", configKey, version, routes.size());
            return version;
        } catch (Exception e) {
            log.warn("发布集群配置权威副本失败: {}", e.getMessage());
            return null;
        }
    }

    @Override
    public Optional<Snapshot> fetch() {
        try {
            Map<String, String> fields = client.getHash(configKey);
            String version = fields.get(FIELD_VERSION);
            String payload = fields.get(FIELD_PAYLOAD);
            if (version == null || payload == null) {
                return Optional.empty();
            }
            List<GatewayRouteEntity> routes = objectMapper.readValue(payload, new TypeReference<>() {
            });
            long timestamp = parseTimestamp(fields.get(FIELD_TIMESTAMP));
            return Optional.of(new Snapshot(version, timestamp, routes == null ? List.of() : routes));
        } catch (Exception e) {
            log.warn("拉取集群配置权威副本失败: {}", e.getMessage());
            return Optional.empty();
        }
    }

    @Override
    public Optional<String> currentVersion() {
        try {
            return client.getHashField(configKey, FIELD_VERSION);
        } catch (Exception e) {
            log.warn("读取集群配置版本号失败: {}", e.getMessage());
            return Optional.empty();
        }
    }

    @Override
    public String mode() {
        return "http";
    }

    private static String buildVersion() {
        return System.currentTimeMillis() + "-" + UUID.randomUUID().toString().substring(0, 8);
    }

    private static long parseTimestamp(String raw) {
        if (raw == null) {
            return 0L;
        }
        try {
            return Long.parseLong(raw);
        } catch (NumberFormatException e) {
            return 0L;
        }
    }
}

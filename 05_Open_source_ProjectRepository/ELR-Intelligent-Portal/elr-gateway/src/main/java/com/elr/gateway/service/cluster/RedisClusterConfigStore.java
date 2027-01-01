package com.elr.gateway.service.cluster;

import com.elr.gateway.entity.GatewayRouteEntity;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import lombok.extern.slf4j.Slf4j;
import org.springframework.data.redis.core.StringRedisTemplate;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

/**
 * 基于 Redis Hash 的集群配置权威副本存储。
 *
 * <p>键结构（{@code configKey} 默认 {@code elr:gw:cluster:config}）：</p>
 * <pre>
 *   elr:gw:cluster:config  Hash
 *       version   -&gt; 版本号（对账时只需 HGET 该字段，不必拉取全量内容）
 *       payload   -&gt; 配置 JSON
 *       timestamp -&gt; 发布时间
 * </pre>
 *
 * <p>用 Hash 而不是整串 String，是为了让<b>周期对账只读一个字段</b>：
 * 对账是每节点、每隔几十秒执行一次的常驻动作，不该每次都传输完整配置。</p>
 *
 * <p><b>不设置 TTL</b>：这是集群的权威配置副本。一旦过期丢失，新上线节点就只能
 * 退回各自的本地文件（而本地文件很可能正是落后的那份）。配置体积很小
 * （通常几十 KB），常驻内存没有压力。</p>
 *
 * <p>所有方法均为「尽力而为」：存储不可用时返回空值并记录警告，
 * 绝不向调用方抛异常——配置分发属于旁路能力，不能拖垮主流程。</p>
 */
@Slf4j
public class RedisClusterConfigStore implements ClusterConfigStore {

    private static final String FIELD_VERSION = "version";
    private static final String FIELD_PAYLOAD = "payload";
    private static final String FIELD_TIMESTAMP = "timestamp";

    private final StringRedisTemplate redis;
    private final String configKey;
    private final ObjectMapper objectMapper;

    public RedisClusterConfigStore(StringRedisTemplate redis, String configKey) {
        this.redis = redis;
        this.configKey = (configKey == null || configKey.isBlank())
                ? "elr:gw:cluster:config" : configKey;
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
            Map<String, String> fields = new LinkedHashMap<>();
            fields.put(FIELD_VERSION, version);
            fields.put(FIELD_PAYLOAD, objectMapper.writeValueAsString(routes));
            fields.put(FIELD_TIMESTAMP, String.valueOf(System.currentTimeMillis()));
            redis.opsForHash().putAll(configKey, fields);
            log.info("已发布集群配置权威副本: key={}, version={}, routes={}", configKey, version, routes.size());
            return version;
        } catch (Exception e) {
            log.warn("发布集群配置权威副本失败（本地配置已保存，不影响本次写入）: {}", e.getMessage());
            return null;
        }
    }

    @Override
    public Optional<Snapshot> fetch() {
        try {
            Object version = redis.opsForHash().get(configKey, FIELD_VERSION);
            Object payload = redis.opsForHash().get(configKey, FIELD_PAYLOAD);
            if (version == null || payload == null) {
                return Optional.empty();
            }
            List<GatewayRouteEntity> routes = objectMapper.readValue(
                    String.valueOf(payload), new TypeReference<List<GatewayRouteEntity>>() {
                    });
            long timestamp = parseTimestamp(redis.opsForHash().get(configKey, FIELD_TIMESTAMP));
            return Optional.of(new Snapshot(
                    String.valueOf(version), timestamp, routes == null ? List.of() : routes));
        } catch (Exception e) {
            log.warn("拉取集群配置权威副本失败: {}", e.getMessage());
            return Optional.empty();
        }
    }

    @Override
    public Optional<String> currentVersion() {
        try {
            Object version = redis.opsForHash().get(configKey, FIELD_VERSION);
            return version == null ? Optional.empty() : Optional.of(String.valueOf(version));
        } catch (Exception e) {
            log.warn("读取集群配置版本号失败: {}", e.getMessage());
            return Optional.empty();
        }
    }

    @Override
    public String mode() {
        return "redis";
    }

    /**
     * 生成版本号。
     *
     * <p>用「时间戳 + 随机后缀」而非纯自增：时间戳保证跨节点可比新旧的趋势，
     * 随机后缀避免同一毫秒内两次发布产生相同版本号而被对账误判为「无变化」。</p>
     */
    private static String buildVersion() {
        return System.currentTimeMillis() + "-" + UUID.randomUUID().toString().substring(0, 8);
    }

    private static long parseTimestamp(Object raw) {
        if (raw == null) {
            return 0L;
        }
        try {
            return Long.parseLong(String.valueOf(raw));
        } catch (NumberFormatException e) {
            return 0L;
        }
    }
}

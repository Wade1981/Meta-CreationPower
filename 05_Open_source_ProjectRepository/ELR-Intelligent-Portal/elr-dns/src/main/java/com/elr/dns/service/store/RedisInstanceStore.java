package com.elr.dns.service.store;

import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 基于 Redis 的域名 / 实例状态存储（集群模式）。
 *
 * <p>键结构（{@code keyPrefix} 默认 {@code elr:dns:}）：</p>
 * <pre>
 *   elr:dns:instances       Hash  id -&gt; 实例 JSON
 *   elr:dns:instance:index  Hash  "域名|IP|端口" -&gt; id      （业务幂等键索引）
 *   elr:dns:domains         Hash  domain -&gt; ttl
 *   elr:dns:instance:id     String  全局实例 ID 计数器
 * </pre>
 *
 * <p>关键点一：<b>实例 ID 由 Redis 统一递增分配</b>。若沿用各节点本地自增，
 * 多节点会生成重复 ID，导致健康状态更新串到别的实例上——这正是历史实现
 * “把 instanceId 当下标用”留下的隐患在集群下的放大版。</p>
 *
 * <p>关键点二：<b>新增业务幂等键索引</b>，让注册请求可以按「域名 + IP + 端口」做 upsert。
 * 升级前写入的实例没有索引记录，因此 {@link #findInstance} 在索引未命中时会扫描一次
 * {@code instances} 并补建索引（自愈），避免旧数据被重复注册成第二个实例。</p>
 */
public class RedisInstanceStore implements InstanceStore {

    private static final Logger log = LoggerFactory.getLogger(RedisInstanceStore.class);

    private static final int DEFAULT_TTL = 3600;

    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;

    private final String instancesKey;
    private final String indexKey;
    private final String domainsKey;
    private final String idCounterKey;

    public RedisInstanceStore(StringRedisTemplate redis, String keyPrefix) {
        this.redis = redis;
        String prefix = (keyPrefix == null || keyPrefix.isBlank()) ? "elr:dns:" : keyPrefix;
        this.instancesKey = prefix + "instances";
        this.indexKey = prefix + "instance:index";
        this.domainsKey = prefix + "domains";
        this.idCounterKey = prefix + "instance:id";
        this.objectMapper = new ObjectMapper();
        this.objectMapper.disable(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES);
    }

    @Override
    public long nextInstanceId() {
        Long value = redis.opsForValue().increment(idCounterKey);
        return value == null ? 1L : value;
    }

    @Override
    public Map<String, Integer> loadDomains() {
        Map<String, Integer> result = new HashMap<>();
        try {
            Map<Object, Object> entries = redis.opsForHash().entries(domainsKey);
            for (Map.Entry<Object, Object> entry : entries.entrySet()) {
                String domain = String.valueOf(entry.getKey());
                try {
                    result.put(domain, Integer.parseInt(String.valueOf(entry.getValue())));
                } catch (NumberFormatException e) {
                    result.put(domain, DEFAULT_TTL);
                }
            }
        } catch (Exception e) {
            log.warn("读取 Redis 域名配置失败: {}", e.getMessage());
        }
        return result;
    }

    @Override
    public void saveDomain(String domainName, int ttl) {
        redis.opsForHash().put(domainsKey, domainName, String.valueOf(ttl));
    }

    @Override
    public boolean deleteDomain(String domainName) {
        try {
            Long removed = redis.opsForHash().delete(domainsKey, domainName);
            return removed != null && removed > 0;
        } catch (Exception e) {
            log.warn("删除 Redis 域名配置失败: {}", e.getMessage());
            return false;
        }
    }

    @Override
    public List<ServiceInstanceRecord> listAll() {
        List<ServiceInstanceRecord> result = new ArrayList<>();
        try {
            for (Object json : redis.opsForHash().values(instancesKey)) {
                ServiceInstanceRecord record = parse(String.valueOf(json));
                if (record != null) {
                    result.add(record);
                }
            }
        } catch (Exception e) {
            log.warn("读取 Redis 实例列表失败: {}", e.getMessage());
        }
        return result;
    }

    @Override
    public List<ServiceInstanceRecord> listByDomain(String domainName) {
        List<ServiceInstanceRecord> result = new ArrayList<>();
        for (ServiceInstanceRecord record : listAll()) {
            if (record.domainName().equals(domainName)) {
                result.add(record);
            }
        }
        return result;
    }

    @Override
    public void saveInstance(ServiceInstanceRecord record) {
        try {
            Long previousId = readIndex(record.instanceKey());
            redis.opsForHash().put(instancesKey, String.valueOf(record.id()),
                    objectMapper.writeValueAsString(record));
            redis.opsForHash().put(indexKey, record.instanceKey(), String.valueOf(record.id()));
            // 同一业务键改绑到新 ID：清除旧记录，维持「一键一记录」
            if (previousId != null && previousId.longValue() != record.id()) {
                ServiceInstanceRecord previous = findInstanceById(previousId).orElse(null);
                if (previous != null && previous.instanceKey().equals(record.instanceKey())) {
                    redis.opsForHash().delete(instancesKey, String.valueOf(previousId));
                }
            }
        } catch (Exception e) {
            log.error("写入 Redis 实例失败: {}", e.getMessage());
            throw new IllegalStateException("实例存储不可用", e);
        }
    }

    @Override
    public Optional<ServiceInstanceRecord> findInstanceById(long instanceId) {
        try {
            Object json = redis.opsForHash().get(instancesKey, String.valueOf(instanceId));
            if (json == null) {
                return Optional.empty();
            }
            return Optional.ofNullable(parse(String.valueOf(json)));
        } catch (Exception e) {
            log.warn("按 ID 读取 Redis 实例失败: {}", e.getMessage());
            return Optional.empty();
        }
    }

    @Override
    public Optional<ServiceInstanceRecord> findInstance(String domainName, String ipAddress, int port) {
        String key = ServiceInstanceRecord.instanceKey(domainName, ipAddress, port);
        try {
            Long id = readIndex(key);
            if (id != null) {
                Optional<ServiceInstanceRecord> record = findInstanceById(id);
                if (record.isPresent()) {
                    return record;
                }
                // 索引指向已不存在的记录，顺手修正
                redis.opsForHash().delete(indexKey, key);
            }
            // 自愈：升级前的旧数据没有索引记录，扫描一次并补建
            for (ServiceInstanceRecord record : listAll()) {
                if (key.equals(record.instanceKey())) {
                    redis.opsForHash().put(indexKey, key, String.valueOf(record.id()));
                    return Optional.of(record);
                }
            }
        } catch (Exception e) {
            log.warn("按业务键读取 Redis 实例失败: {}", e.getMessage());
        }
        return Optional.empty();
    }

    @Override
    public boolean updateHealth(long instanceId, boolean healthy) {
        try {
            Object json = redis.opsForHash().get(instancesKey, String.valueOf(instanceId));
            if (json == null) {
                return false;
            }
            ServiceInstanceRecord existing = parse(String.valueOf(json));
            if (existing == null) {
                return false;
            }
            if (existing.healthy() == healthy) {
                return true;
            }
            saveInstance(existing.withHealthy(healthy));
            return true;
        } catch (Exception e) {
            log.warn("更新 Redis 实例健康状态失败: {}", e.getMessage());
            return false;
        }
    }

    @Override
    public boolean deleteInstance(long instanceId) {
        try {
            ServiceInstanceRecord existing = findInstanceById(instanceId).orElse(null);
            if (existing == null) {
                return false;
            }
            redis.opsForHash().delete(instancesKey, String.valueOf(instanceId));
            redis.opsForHash().delete(indexKey, existing.instanceKey());
            return true;
        } catch (Exception e) {
            log.warn("删除 Redis 实例失败: {}", e.getMessage());
            return false;
        }
    }

    @Override
    public int deleteInstancesByDomain(String domainName) {
        int removed = 0;
        for (ServiceInstanceRecord record : listByDomain(domainName)) {
            if (deleteInstance(record.id())) {
                removed++;
            }
        }
        return removed;
    }

    @Override
    public List<Long> evictStale(long lastSeenBeforeEpochMs) {
        List<Long> evicted = new ArrayList<>();
        for (ServiceInstanceRecord record : listAll()) {
            if (record.hasLastSeen()
                    && record.lastSeenEpochMs() < lastSeenBeforeEpochMs
                    && deleteInstance(record.id())) {
                evicted.add(record.id());
            }
        }
        return evicted;
    }

    @Override
    public String mode() {
        return "redis";
    }

    private Long readIndex(String instanceKey) {
        Object value = redis.opsForHash().get(indexKey, instanceKey);
        if (value == null) {
            return null;
        }
        try {
            return Long.parseLong(String.valueOf(value));
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private ServiceInstanceRecord parse(String json) {
        try {
            return objectMapper.readValue(json, ServiceInstanceRecord.class);
        } catch (Exception e) {
            log.warn("解析实例 JSON 失败: {}", e.getMessage());
            return null;
        }
    }
}

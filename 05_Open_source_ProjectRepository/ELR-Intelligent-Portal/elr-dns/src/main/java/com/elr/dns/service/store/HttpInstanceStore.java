package com.elr.dns.service.store;

import com.elr.dns.utils.CoordinatorClient;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 基于自研协调服务的域名 / 实例状态存储（集群模式）。
 *
 * <p>键结构（{@code keyPrefix} 默认 {@code elr:dns:}）：</p>
 * <pre>
 *   elr:dns:instances       Hash  id -&gt; 实例 JSON
 *   elr:dns:instance:index  Hash  "域名|IP|端口" -&gt; id      （业务幂等键索引）
 *   elr:dns:domains         Hash  domain -&gt; ttl
 *   elr:dns:instance:id     String  全局实例 ID 计数器
 * </pre>
 *
 * <p>与 {@link RedisInstanceStore} 同构：实例 ID 由协调服务统一递增分配，
 * 避免多节点生成重复 ID；并同样具备“索引未命中时扫描补建”的自愈能力。</p>
 */
public class HttpInstanceStore implements InstanceStore {

    private static final Logger log = LoggerFactory.getLogger(HttpInstanceStore.class);
    private static final int DEFAULT_TTL = 3600;

    private final CoordinatorClient client;
    private final ObjectMapper objectMapper;

    private final String instancesKey;
    private final String indexKey;
    private final String domainsKey;
    private final String idCounterKey;

    public HttpInstanceStore(CoordinatorClient client, String keyPrefix) {
        this.client = client;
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
        Optional<Long> value = client.incrCounter(idCounterKey, 1);
        return value.orElseThrow(() -> new IllegalStateException("实例 ID 分配不可用"));
    }

    @Override
    public Map<String, Integer> loadDomains() {
        Map<String, Integer> result = new HashMap<>();
        try {
            Map<String, String> entries = client.getHash(domainsKey);
            for (Map.Entry<String, String> entry : entries.entrySet()) {
                try {
                    result.put(entry.getKey(), Integer.parseInt(entry.getValue()));
                } catch (NumberFormatException e) {
                    result.put(entry.getKey(), DEFAULT_TTL);
                }
            }
        } catch (Exception e) {
            log.warn("读取协调服务域名配置失败: {}", e.getMessage());
        }
        return result;
    }

    @Override
    public void saveDomain(String domainName, int ttl) {
        if (!client.putHashField(domainsKey, domainName, String.valueOf(ttl))) {
            throw new IllegalStateException("域名存储不可用");
        }
    }

    @Override
    public boolean deleteDomain(String domainName) {
        try {
            return client.deleteHashField(domainsKey, domainName);
        } catch (Exception e) {
            log.warn("删除协调服务域名配置失败: {}", e.getMessage());
            return false;
        }
    }

    @Override
    public List<ServiceInstanceRecord> listAll() {
        List<ServiceInstanceRecord> result = new ArrayList<>();
        try {
            for (String json : client.getHash(instancesKey).values()) {
                ServiceInstanceRecord record = parse(json);
                if (record != null) {
                    result.add(record);
                }
            }
        } catch (Exception e) {
            log.warn("读取协调服务实例列表失败: {}", e.getMessage());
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
            String json = objectMapper.writeValueAsString(record);
            if (!client.putHashField(instancesKey, String.valueOf(record.id()), json)) {
                throw new IllegalStateException("实例存储不可用");
            }
            if (!client.putHashField(indexKey, record.instanceKey(), String.valueOf(record.id()))) {
                throw new IllegalStateException("实例索引存储不可用");
            }
            if (previousId != null && previousId.longValue() != record.id()) {
                ServiceInstanceRecord previous = findInstanceById(previousId).orElse(null);
                if (previous != null && previous.instanceKey().equals(record.instanceKey())) {
                    client.deleteHashField(instancesKey, String.valueOf(previousId));
                }
            }
        } catch (IllegalStateException e) {
            throw e;
        } catch (Exception e) {
            throw new IllegalStateException("实例存储不可用", e);
        }
    }

    @Override
    public Optional<ServiceInstanceRecord> findInstanceById(long instanceId) {
        try {
            Optional<String> json = client.getHashField(instancesKey, String.valueOf(instanceId));
            if (json.isEmpty()) {
                return Optional.empty();
            }
            return Optional.ofNullable(parse(json.get()));
        } catch (Exception e) {
            log.warn("按 ID 读取协调服务实例失败: {}", e.getMessage());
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
                client.deleteHashField(indexKey, key);
            }
            for (ServiceInstanceRecord record : listAll()) {
                if (key.equals(record.instanceKey())) {
                    client.putHashField(indexKey, key, String.valueOf(record.id()));
                    return Optional.of(record);
                }
            }
        } catch (Exception e) {
            log.warn("按业务键读取协调服务实例失败: {}", e.getMessage());
        }
        return Optional.empty();
    }

    @Override
    public boolean updateHealth(long instanceId, boolean healthy) {
        try {
            Optional<String> json = client.getHashField(instancesKey, String.valueOf(instanceId));
            if (json.isEmpty()) {
                return false;
            }
            ServiceInstanceRecord existing = parse(json.get());
            if (existing == null) {
                return false;
            }
            if (existing.healthy() == healthy) {
                return true;
            }
            saveInstance(existing.withHealthy(healthy));
            return true;
        } catch (Exception e) {
            log.warn("更新协调服务实例健康状态失败: {}", e.getMessage());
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
            client.deleteHashField(instancesKey, String.valueOf(instanceId));
            client.deleteHashField(indexKey, existing.instanceKey());
            return true;
        } catch (Exception e) {
            log.warn("删除协调服务实例失败: {}", e.getMessage());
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
        return "http";
    }

    private Long readIndex(String instanceKey) {
        try {
            Optional<String> value = client.getHashField(indexKey, instanceKey);
            return value.map(Long::parseLong).orElse(null);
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

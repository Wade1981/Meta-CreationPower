package com.elr.dns.service.store;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 单机内存存储（默认实现）。
 *
 * <p>行为与历史实现一致，但把并发安全细节收敛到存储层：
 * 实例表用 {@link ConcurrentHashMap}（键为稳定 ID，天然避免“用下标定位”的错位问题），
 * 写少读多，遍历时不会出现 {@code ConcurrentModificationException}。</p>
 *
 * <p>为支持按业务键做幂等 upsert，额外维护 {@code instanceIndex}（{@code 域名|IP|端口 -> id}）。
 * 索引与实例表之间没有事务，可能短暂不一致；因此 {@link #findInstance} 在索引未命中时会
 * 退化为线性扫描并顺手补建索引，保证语义正确（详见 {@link InstanceStore} 的约定）。</p>
 *
 * <p><b>注意：</b>仅单节点有效，多节点部署请切换 {@code elr.dns.store-mode=redis}。</p>
 */
public class InMemoryInstanceStore implements InstanceStore {

    private final Map<Long, ServiceInstanceRecord> instances = new ConcurrentHashMap<>();
    /** 业务幂等键 -> 实例 ID。 */
    private final Map<String, Long> instanceIndex = new ConcurrentHashMap<>();
    private final Map<String, Integer> domains = new ConcurrentHashMap<>();
    private final AtomicLong idGenerator = new AtomicLong(1L);

    @Override
    public long nextInstanceId() {
        return idGenerator.getAndIncrement();
    }

    @Override
    public Map<String, Integer> loadDomains() {
        // 返回副本，调用方无法篡改内部状态
        return new HashMap<>(domains);
    }

    @Override
    public void saveDomain(String domainName, int ttl) {
        domains.put(domainName, ttl);
    }

    @Override
    public boolean deleteDomain(String domainName) {
        return domains.remove(domainName) != null;
    }

    @Override
    public List<ServiceInstanceRecord> listAll() {
        return new ArrayList<>(instances.values());
    }

    @Override
    public List<ServiceInstanceRecord> listByDomain(String domainName) {
        List<ServiceInstanceRecord> result = new ArrayList<>();
        for (ServiceInstanceRecord record : instances.values()) {
            if (record.domainName().equals(domainName)) {
                result.add(record);
            }
        }
        return result;
    }

    @Override
    public void saveInstance(ServiceInstanceRecord record) {
        Long previousId = instanceIndex.put(record.instanceKey(), record.id());
        instances.put(record.id(), record);
        if (previousId != null && previousId.longValue() != record.id()) {
            // 同一业务键被改绑到新 ID：清除旧记录，维持「一键一记录」
            instances.computeIfPresent(previousId,
                    (key, value) -> value.instanceKey().equals(record.instanceKey()) ? null : value);
        }
    }

    @Override
    public Optional<ServiceInstanceRecord> findInstanceById(long instanceId) {
        return Optional.ofNullable(instances.get(instanceId));
    }

    @Override
    public Optional<ServiceInstanceRecord> findInstance(String domainName, String ipAddress, int port) {
        String key = ServiceInstanceRecord.instanceKey(domainName, ipAddress, port);
        Long id = instanceIndex.get(key);
        if (id != null) {
            ServiceInstanceRecord record = instances.get(id);
            if (record != null) {
                return Optional.of(record);
            }
            // 索引指向已被删除的记录，顺手修正
            instanceIndex.remove(key, id);
        }
        // 索引缺失时线性扫描，保证幂等语义不依赖索引完整性
        for (ServiceInstanceRecord record : instances.values()) {
            if (record.domainName().equals(domainName)
                    && record.ipAddress().equals(ipAddress)
                    && record.port() == port) {
                instanceIndex.put(key, record.id());
                return Optional.of(record);
            }
        }
        return Optional.empty();
    }

    @Override
    public boolean updateHealth(long instanceId, boolean healthy) {
        ServiceInstanceRecord existing = instances.get(instanceId);
        if (existing == null) {
            return false;
        }
        if (existing.healthy() == healthy) {
            return true;
        }
        instances.put(instanceId, existing.withHealthy(healthy));
        return true;
    }

    @Override
    public boolean deleteInstance(long instanceId) {
        ServiceInstanceRecord removed = instances.remove(instanceId);
        if (removed == null) {
            return false;
        }
        instanceIndex.remove(removed.instanceKey(), removed.id());
        return true;
    }

    @Override
    public int deleteInstancesByDomain(String domainName) {
        int removed = 0;
        for (ServiceInstanceRecord record : new ArrayList<>(instances.values())) {
            if (record.domainName().equals(domainName) && deleteInstance(record.id())) {
                removed++;
            }
        }
        return removed;
    }

    @Override
    public List<Long> evictStale(long lastSeenBeforeEpochMs) {
        List<Long> evicted = new ArrayList<>();
        for (ServiceInstanceRecord record : new ArrayList<>(instances.values())) {
            // hasLastSeen()==false（历史数据）永不清理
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
        return "memory";
    }
}

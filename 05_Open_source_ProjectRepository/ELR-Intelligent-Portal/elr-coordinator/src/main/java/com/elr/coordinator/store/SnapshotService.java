package com.elr.coordinator.store;

import com.elr.coordinator.config.CoordinatorProperties;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.annotation.PostConstruct;
import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;

/**
 * 协调服务快照持久化。
 *
 * <p>默认关闭，属于 MVP 中 "可砍" 的能力。开启后通过原子写（temp + rename）
 * 降低宕机时快照损坏的概率。</p>
 */
@Service
public class SnapshotService {

    private static final Logger log = LoggerFactory.getLogger(SnapshotService.class);

    private final CoordinatorStore store;
    private final CoordinatorProperties properties;
    private final ObjectMapper objectMapper;

    public SnapshotService(CoordinatorStore store,
                           CoordinatorProperties properties,
                           ObjectMapper objectMapper) {
        this.store = store;
        this.properties = properties;
        this.objectMapper = objectMapper;
    }

    @PostConstruct
    public void load() {
        if (!properties.getPersistence().isEnabled()) {
            return;
        }
        Path path = Paths.get(properties.getPersistence().getPath());
        if (!Files.exists(path)) {
            return;
        }
        try {
            CoordinatorStore.Snapshot snapshot = objectMapper.readValue(path.toFile(), CoordinatorStore.Snapshot.class);
            store.restore(snapshot);
            log.info("已从快照恢复: kv={}, hashes={}, counters={}",
                    store.kvSize(), store.hashSize(), store.counterSize());
        } catch (Exception e) {
            log.warn("加载快照失败: {}", e.getMessage());
        }
    }

    @PreDestroy
    public void dumpOnShutdown() {
        if (!properties.getPersistence().isEnabled()) {
            return;
        }
        dump();
    }

    @Scheduled(fixedDelayString = "${elr.coordinator.persistence.interval-ms:60000}")
    public void dump() {
        if (!properties.getPersistence().isEnabled()) {
            return;
        }
        Path path = Paths.get(properties.getPersistence().getPath());
        Path tmp = path.resolveSibling(path.getFileName() + ".tmp");
        try {
            if (path.getParent() != null) {
                Files.createDirectories(path.getParent());
            }
            objectMapper.writerWithDefaultPrettyPrinter()
                    .writeValue(tmp.toFile(), store.snapshot());
            Files.move(tmp, path, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            log.debug("快照已保存: {}", path);
        } catch (Exception e) {
            log.warn("保存快照失败: {}", e.getMessage());
            try {
                Files.deleteIfExists(tmp);
            } catch (Exception ignored) {
            }
        }
    }

    @Scheduled(fixedDelayString = "${elr.coordinator.sweep-interval-ms:60000}")
    public void sweep() {
        int count = store.sweepExpired();
        if (count > 0) {
            log.debug("清理过期键: {}", count);
        }
    }
}

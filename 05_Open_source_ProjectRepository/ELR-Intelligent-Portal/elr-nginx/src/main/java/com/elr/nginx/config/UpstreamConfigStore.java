package com.elr.nginx.config;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 动态配置的加载、校验与热重载。
 *
 * <p><b>为什么需要它：</b>第二关最频繁的运维动作是「加/减网关节点、调权重、改限流」。
 * 若每次都要改文件 + 重启进程，可用性无从谈起。本类让这些变更在不重启的前提下生效。</p>
 *
 * <p><b>原子性：</b>{@link #current()} 返回不可变对象，重载时整体替换引用。
 * 读方永远看到「某一个完整版本」，不会看到半更新状态。</p>
 */
@Component
public class UpstreamConfigStore {

    private static final Logger log = LoggerFactory.getLogger(UpstreamConfigStore.class);

    private final ElrNginxProperties properties;
    private final ObjectMapper mapper;
    private final AtomicLong revision = new AtomicLong();

    /** 当前生效配置（不可变，整体替换）。 */
    private volatile EdgeConfig current;

    /** 上次读取到的文件修改时间，用于变更检测。 */
    private volatile FileTime lastModified;
    private volatile long lastFileSize = -1;

    public UpstreamConfigStore(ElrNginxProperties properties) {
        this.properties = properties;
        this.mapper = new ObjectMapper()
                .configure(DeserializationFeature.FAIL_ON_UNKNOWN_PROPERTIES, false);
    }

    /**
     * 首次加载：文件优先，缺失则回退到 application.yml。
     * 加载后立即校验，非法配置直接抛异常阻止启动。
     */
    public EdgeConfig loadInitial() {
        EdgeConfig config = readFromSource();
        config.validate();
        this.current = config;
        this.revision.set(config.getVersion());
        log.info("动态配置已加载：source={}, version={}, upstreams={}, routes={}, wsPaths={}",
                config.getSource(), config.getVersion(), config.getUpstreams().size(),
                config.getRoutes().size(), config.getWsPaths());
        return config;
    }

    /**
     * 热重载。校验通过才替换；校验失败保留旧配置并抛错（调用方决定是 4xx 还是仅告警）。
     */
    public synchronized EdgeConfig reload() {
        EdgeConfig config = readFromSource();
        config.validate();
        this.current = config;
        this.revision.set(config.getVersion());
        log.info("动态配置热重载成功：source={}, version={}", config.getSource(), config.getVersion());
        return config;
    }

    /**
     * 文件是否发生变化（供定时 watcher 调用，避免每次都反序列化）。
     */
    public boolean fileChanged() {
        Path path = resolveConfigPath();
        if (path == null || !Files.isRegularFile(path)) {
            return false;
        }
        try {
            FileTime modified = Files.getLastModifiedTime(path);
            long size = Files.size(path);
            FileTime previous = lastModified;
            if (previous == null || !previous.equals(modified) || size != lastFileSize) {
                lastModified = modified;
                lastFileSize = size;
                return previous != null;
            }
        } catch (IOException e) {
            log.warn("读取配置文件的元信息失败: path={}, error={}", path, e.getMessage());
        }
        return false;
    }

    public EdgeConfig current() {
        return current;
    }

    public long revision() {
        return revision.get();
    }

    // ------------------------------------------------------------------
    // 内部实现
    // ------------------------------------------------------------------

    private EdgeConfig readFromSource() {
        Path path = resolveConfigPath();
        if (path != null && Files.isRegularFile(path)) {
            try {
                byte[] bytes = Files.readAllBytes(path);
                FileModel model = mapper.readValue(bytes, FileModel.class);
                // 记录元信息，避免刚启动就被 watcher 判定为"已变更"而重复重载
                try {
                    lastModified = Files.getLastModifiedTime(path);
                    lastFileSize = bytes.length;
                } catch (IOException ignored) {
                    // 元信息读取失败不影响配置加载
                }
                return new EdgeConfig(
                        model.version,
                        model.defaultUpstream == null ? properties.getDefaultUpstream() : model.defaultUpstream,
                        model.wsPaths == null ? properties.getWs().getPaths() : model.wsPaths,
                        model.routes == null ? List.of() : model.routes,
                        model.upstreams == null ? List.of() : new ArrayList<>(model.upstreams),
                        path.toString());
            } catch (IOException e) {
                throw new IllegalStateException("解析动态配置文件失败: " + path + " —— " + e.getMessage(), e);
            }
        }
        return new EdgeConfig(
                0L,
                properties.getDefaultUpstream(),
                properties.getWs().getPaths(),
                List.of(),
                new ArrayList<>(properties.getUpstreams()),
                "application.yml");
    }

    private Path resolveConfigPath() {
        String file = properties.getConfigFile();
        if (file == null || file.isBlank()) {
            return null;
        }
        return Path.of(file).toAbsolutePath().normalize();
    }

    /** 配置文件原始结构（仅用于 Jackson 反序列化）。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class FileModel {
        public long version;
        public String defaultUpstream;
        public List<String> wsPaths;
        public List<EdgeConfig.Route> routes;
        public List<ElrNginxProperties.UpstreamDef> upstreams;
    }
}

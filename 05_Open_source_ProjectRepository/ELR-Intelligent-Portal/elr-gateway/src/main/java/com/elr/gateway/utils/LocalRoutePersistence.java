package com.elr.gateway.utils;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import com.elr.gateway.config.ElrGatewayProperties;
import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.event.RouteConfigChangedEvent;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.stereotype.Component;

import jakarta.annotation.PostConstruct;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * 本地路由文件持久化管理器
 * 负责路由配置的加密存储和读取
 */
@Component
public class LocalRoutePersistence {

    private static final Logger log = LoggerFactory.getLogger(LocalRoutePersistence.class);

    private final ObjectMapper objectMapper;

    @Autowired
    private ElrGatewayProperties gatewayProperties;

    /**
     * 用于在配置落盘后发布变更事件。
     * 集群模式下由 {@code ConfigChangeBroadcaster} 监听并广播给其他节点，实现配置秒级分发。
     */
    @Autowired
    private ApplicationEventPublisher eventPublisher;

    private String localFilePath;
    private boolean encryptEnabled;

    /**
     * 路由解析缓存。
     * loadRoutes() 被鉴权过滤器（白名单重建）、自动路由同步器、错误处理器（每次 404）、
     * 管理 API 反复调用，每次都“读盘 + 解密 + JSON 反序列化”开销很大。
     * 这里用「文件最后修改时间 + 文件大小」作为版本号做失效判断。
     */
    private volatile List<GatewayRouteEntity> cachedRoutes;
    private volatile long cachedFileTime = -1L;
    private volatile long cachedFileSize = -1L;

    public LocalRoutePersistence() {
        this.objectMapper = new ObjectMapper();
        this.objectMapper.registerModule(new JavaTimeModule());
        this.objectMapper.disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS);
        this.objectMapper.enable(SerializationFeature.INDENT_OUTPUT);
    }

    @PostConstruct
    public void init() {
        this.localFilePath = gatewayProperties.getRoute().getLocalFilePath();
        this.encryptEnabled = gatewayProperties.getRoute().isEncryptEnabled();
        log.info("LocalRoutePersistence初始化: localFilePath={}, encryptEnabled={}", localFilePath, encryptEnabled);

        if (localFilePath != null) {
            try {
                Path path = Paths.get(localFilePath);
                Path parent = path.getParent();
                if (parent != null && !Files.exists(parent)) {
                    Files.createDirectories(parent);
                    log.info("创建路由配置目录: {}", parent);
                }
            } catch (IOException e) {
                log.error("创建路由配置目录失败: {}", e.getMessage());
            }
        }
    }

    public void setLocalFilePath(String localFilePath) {
        this.localFilePath = localFilePath;
        // 路径变化后旧缓存不再适用
        invalidateCache();
    }

    public void setEncryptEnabled(boolean encryptEnabled) {
        this.encryptEnabled = encryptEnabled;
    }

    /**
     * 保存路由列表到本地文件（可选加密）
     */
    public void saveRoutes(List<GatewayRouteEntity> routes) {
        if (localFilePath == null || localFilePath.isEmpty()) {
            log.warn("本地文件路径未配置，跳过保存");
            return;
        }

        try {
            Path path = Paths.get(localFilePath);
            writeRoutesToFile(path, routes);

            log.info("路由配置已保存到: {}, 共 {} 条", localFilePath, routes.size());

            // 写入成功后同步刷新缓存，保证随后的 loadRoutes() 立即可见最新配置
            refreshCacheAfterWrite(path, routes);

            // 通知集群：本节点配置已变更，其他节点需失效本地缓存并重建路由
            publishRouteChanged("saveRoutes");

        } catch (JsonProcessingException e) {
            log.error("路由配置序列化失败: {}", e.getMessage());
            throw new RuntimeException("路由配置序列化失败", e);
        } catch (IOException e) {
            log.error("保存路由配置到文件失败: {}", e.getMessage());
            throw new RuntimeException("保存路由配置失败", e);
        }
    }

    /**
     * 把路由列表序列化（可选加密）后写入指定文件。
     */
    private void writeRoutesToFile(Path path, List<GatewayRouteEntity> routes)
            throws IOException, JsonProcessingException {
        String json = objectMapper.writeValueAsString(routes);

        String content;
        if (encryptEnabled) {
            content = GatewayEncryptUtil.encrypt(json);
            log.debug("路由配置已加密保存");
        } else {
            content = json;
        }

        Files.writeString(path, content, StandardCharsets.UTF_8);
    }

    /**
     * 写入成功后刷新解析缓存，使随后的 {@link #loadRoutes()} 立即命中最新内容。
     */
    private void refreshCacheAfterWrite(Path path, List<GatewayRouteEntity> routes) {
        cachedRoutes = routes == null ? new ArrayList<>() : new ArrayList<>(routes);
        try {
            cachedFileTime = Files.getLastModifiedTime(path).toMillis();
            cachedFileSize = Files.size(path);
        } catch (IOException e) {
            invalidateCache();
        }
    }

    /**
     * 取当前配置快照，用于发布为集群权威副本。
     *
     * <p>{@link #loadRoutes()} 返回的已是副本，调用方可安全改动。</p>
     */
    public List<GatewayRouteEntity> snapshot() {
        return loadRoutes();
    }

    /**
     * 应用来自集群其他节点的配置。
     *
     * <p>与 {@link #saveRoutes(List)} 的关键区别：<b>不发布变更事件</b>。
     * 该配置本来就源自集群，再广播一次会形成跨节点回环。</p>
     *
     * <p>落盘是必要的——只更新内存缓存的话，节点重启后又会退回旧文件，
     * 重新变成不一致状态。</p>
     *
     * @return {@code true} 表示已成功落盘并刷新缓存；
     *         {@code false} 表示本地文件不可写（调用方应退化为「失效 + 重建」）
     */
    public boolean applyRemoteRoutes(List<GatewayRouteEntity> routes) {
        if (routes == null) {
            return false;
        }
        if (localFilePath == null || localFilePath.isEmpty()) {
            log.warn("本地文件路径未配置，无法应用集群配置");
            return false;
        }

        try {
            Path path = Paths.get(localFilePath);
            writeRoutesToFile(path, routes);
            refreshCacheAfterWrite(path, routes);
            log.info("已应用集群配置到本地: {} 条", routes.size());
            return true;
        } catch (Exception e) {
            log.warn("应用集群配置到本地文件失败: {}", e.getMessage());
            return false;
        }
    }

    /**
     * 从本地文件加载路由列表
     */
    public List<GatewayRouteEntity> loadRoutes() {
        if (localFilePath == null || localFilePath.isEmpty()) {
            log.warn("本地文件路径未配置，返回空列表");
            return new ArrayList<>();
        }

        Path path = Paths.get(localFilePath);
        if (!Files.exists(path)) {
            log.info("本地路由配置文件不存在，将使用默认路由");
            invalidateCache();
            return new ArrayList<>();
        }

        try {
            // 以「最后修改时间 + 文件大小」作为版本号，命中缓存时跳过读盘 / 解密 / 反序列化
            long fileTime = Files.getLastModifiedTime(path).toMillis();
            long fileSize = Files.size(path);

            List<GatewayRouteEntity> cached = cachedRoutes;
            if (cached != null && fileTime == cachedFileTime && fileSize == cachedFileSize) {
                // 返回副本，调用方可安全增删，不会污染缓存
                return new ArrayList<>(cached);
            }

            List<GatewayRouteEntity> routes = readRoutesFromFile(path);
            cachedRoutes = routes;
            cachedFileTime = fileTime;
            cachedFileSize = fileSize;
            return new ArrayList<>(routes);

        } catch (Exception e) {
            log.error("加载路由配置失败: {}", e.getMessage());
            return new ArrayList<>();
        }
    }

    /**
     * 真正从磁盘读取并解析路由配置（仅在缓存失效时调用）。
     */
    private List<GatewayRouteEntity> readRoutesFromFile(Path path) throws IOException {
        String content = Files.readString(path, StandardCharsets.UTF_8);
        if (content == null || content.trim().isEmpty()) {
            log.warn("本地路由配置文件为空");
            return new ArrayList<>();
        }

        // 判断是否为加密内容（加密内容通常包含特殊字符）
        String json;
        if (encryptEnabled && isEncryptedContent(content)) {
            try {
                json = GatewayEncryptUtil.decrypt(content);
                log.debug("路由配置已解密加载");
            } catch (Exception e) {
                // 解密失败，可能是未加密的JSON
                log.warn("解密失败，尝试作为普通JSON解析: {}", e.getMessage());
                json = content;
            }
        } else {
            json = content;
        }

        try {
            return objectMapper.readValue(json,
                objectMapper.getTypeFactory().constructCollectionType(List.class, GatewayRouteEntity.class));
        } catch (JsonProcessingException e) {
            log.error("路由配置反序列化失败: {}", e.getMessage());
            return new ArrayList<>();
        }
    }

    /**
     * 使解析缓存失效（文件被外部修改或写入失败时调用）。
     */
    public void invalidateCache() {
        cachedRoutes = null;
        cachedFileTime = -1L;
        cachedFileSize = -1L;
    }

    /**
     * 发布路由配置变更事件。
     *
     * <p>事件失败不影响本地保存结果，仅记录日志——配置已经落盘成功。</p>
     */
    private void publishRouteChanged(String reason) {
        if (eventPublisher == null) {
            return;
        }
        try {
            eventPublisher.publishEvent(new RouteConfigChangedEvent(reason, ClusterInstance.id()));
        } catch (Exception e) {
            log.warn("发布路由配置变更事件失败: {}", e.getMessage());
        }
    }

    /**
     * 判断内容是否加密
     */
    private boolean isEncryptedContent(String content) {
        // 简单判断：加密后的Base64通常较长且包含特殊字符
        // 如果内容看起来像JSON数组，直接认为是未加密
        String trimmed = content.trim();
        return !trimmed.startsWith("[") && !trimmed.startsWith("{");
    }

    /**
     * 检查本地文件是否存在
     */
    public boolean exists() {
        if (localFilePath == null || localFilePath.isEmpty()) {
            return false;
        }
        return Files.exists(Paths.get(localFilePath));
    }

    /**
     * 删除本地文件
     */
    public void delete() {
        if (localFilePath == null || localFilePath.isEmpty()) {
            return;
        }

        try {
            Path path = Paths.get(localFilePath);
            if (Files.exists(path)) {
                Files.delete(path);
                log.info("已删除本地路由配置文件: {}", localFilePath);
            }
            invalidateCache();
        } catch (IOException e) {
            log.error("删除路由配置文件失败: {}", e.getMessage());
        }
    }

    /**
     * 获取文件路径
     */
    public String getFilePath() {
        return localFilePath;
    }
}

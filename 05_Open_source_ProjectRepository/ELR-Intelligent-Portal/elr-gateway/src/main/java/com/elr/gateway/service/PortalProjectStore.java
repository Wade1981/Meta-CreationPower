package com.elr.gateway.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.time.Instant;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.locks.ReentrantReadWriteLock;

/**
 * 新增：ELR 智能门户 · 项目档案持久化存储。
 *
 * <p><b>纯新增能力，不改变原有功能：</b>仅读写独立的 {@code config/portal-projects.json}，
 * 不触碰既有 {@code config/gateway-routes.json}、数据库表与管理端点。
 * 文件采用临时文件 + 原子替换写入，读写全程加锁，避免运行态并发配置互相覆盖。</p>
 *
 * <p>文档契约 {@code elr.portal.project/v1}：</p>
 * <pre>
 * {
 *   "schema": "elr.portal.project/v1",
 *   "activeProjectId": "elr",
 *   "updatedAt": "2026-12-31T...Z",
 *   "projects": {
 *     "elr": { "projectId": "elr", "category": "ELR_INTERNAL", ... }
 *   },
 *   "note": "合作项目档案由运行态管理 API 动态注册，不预置在出厂配置中"
 * }
 * </pre>
 */
@Component
public class PortalProjectStore {

    public static final String SCHEMA = "elr.portal.project/v1";
    private static final Logger log = LoggerFactory.getLogger(PortalProjectStore.class);
    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final int AUDIT_LIMIT = 200;

    private final Path file;
    private final ReentrantReadWriteLock lock = new ReentrantReadWriteLock();
    private final Deque<Map<String, Object>> audit = new ArrayDeque<>();

    public PortalProjectStore(
            @Value("${gateway.portal.projects-file:config/portal-projects.json}") String projectsFile) {
        this.file = resolvePath(projectsFile);
    }

    static Path resolvePath(String configured) {
        Path p = Paths.get(configured == null || configured.isBlank()
                ? "config/portal-projects.json" : configured);
        return p.isAbsolute() ? p : Paths.get("").toAbsolutePath().resolve(p).normalize();
    }

    public Path file() {
        return file;
    }

    /** 读取整份配置；文件不存在时返回内置默认（仅 ELR 自有门户，合作项目由运行态 API 注册）。 */
    public synchronized Map<String, Object> load() {
        lock.readLock().lock();
        try {
            if (Files.isRegularFile(file)) {
                String text = Files.readString(file, StandardCharsets.UTF_8);
                Map<String, Object> doc = MAPPER.readValue(text, new TypeReference<>() {});
                if (doc != null && SCHEMA.equals(doc.get("schema")) && doc.get("projects") instanceof Map) {
                    return normalize(doc);
                }
                log.warn("项目门户配置文件 schema 不匹配，回退内置默认: {}", file);
            }
        } catch (IOException e) {
            log.warn("读取项目门户配置失败，回退内置默认: {}", e.getMessage());
        } finally {
            lock.readLock().unlock();
        }
        return defaults();
    }

    /** 原子保存整份配置。 */
    public synchronized void save(Map<String, Object> doc) {
        Map<String, Object> normalized = normalize(doc);
        normalized.put("updatedAt", Instant.now().toString());
        lock.writeLock().lock();
        try {
            Path parent = file.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            Path tmp = Files.createTempFile(parent == null ? Paths.get("") : parent, "portal-projects-", ".tmp");
            try {
                Files.writeString(tmp, MAPPER.writerWithDefaultPrettyPrinter().writeValueAsString(normalized),
                        StandardCharsets.UTF_8);
                try {
                    Files.move(tmp, file, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
                } catch (AtomicMoveNotSupportedException e) {
                    Files.move(tmp, file, StandardCopyOption.REPLACE_EXISTING);
                }
            } finally {
                Files.deleteIfExists(tmp);
            }
        } catch (IOException e) {
            throw new IllegalStateException("保存项目门户配置失败: " + e.getMessage(), e);
        } finally {
            lock.writeLock().unlock();
        }
    }

    /** 追加一条不可篡改的运行配置审计事件（仅保留最近 AUDIT_LIMIT 条）。 */
    public synchronized void audit(String projectId, String action, String operator, String detail) {
        Map<String, Object> event = new LinkedHashMap<>();
        event.put("at", Instant.now().toString());
        event.put("projectId", projectId == null ? "-" : projectId);
        event.put("action", action);
        event.put("operator", operator == null ? "unknown" : operator);
        event.put("detail", detail == null ? "" : detail);
        lock.writeLock().lock();
        try {
            audit.addFirst(event);
            while (audit.size() > AUDIT_LIMIT) {
                audit.removeLast();
            }
        } finally {
            lock.writeLock().unlock();
        }
    }

    public synchronized List<Map<String, Object>> audit(int limit) {
        int n = Math.max(1, Math.min(AUDIT_LIMIT, limit));
        lock.readLock().lock();
        try {
            return new ArrayList<>(audit).subList(0, Math.min(n, audit.size()));
        } finally {
            lock.readLock().unlock();
        }
    }

    private static Map<String, Object> normalize(Map<String, Object> raw) {
        Map<String, Object> doc = new LinkedHashMap<>();
        doc.put("schema", SCHEMA);
        Object active = raw.get("activeProjectId");
        doc.put("activeProjectId", active == null ? "elr" : String.valueOf(active));
        if (raw.get("updatedAt") != null) doc.put("updatedAt", raw.get("updatedAt"));
        Map<String, Object> projects = new LinkedHashMap<>();
        if (raw.get("projects") instanceof Map<?, ?> map) {
            for (Map.Entry<?, ?> e : map.entrySet()) {
                if (e.getValue() instanceof Map<?, ?> p) {
                    @SuppressWarnings("unchecked")
                    Map<String, Object> pm = (Map<String, Object>) p;
                    projects.put(String.valueOf(e.getKey()), pm);
                }
            }
        }
        doc.put("projects", projects);
        return doc;
    }

    /** 首次启动仅内置 ELR 自有门户；合作项目档案由运行态管理 API 按需注册。 */
    public static Map<String, Object> defaults() {
        Map<String, Object> doc = new LinkedHashMap<>();
        doc.put("schema", SCHEMA);
        doc.put("activeProjectId", "elr");
        doc.put("updatedAt", Instant.now().toString());

        Map<String, Object> projects = new LinkedHashMap<>();
        projects.put("elr", baseProject("elr", "ELR 智能门户",
                "ELR 体系自有智能门户，管理三关网关、微服务与运行报告", "ELR_INTERNAL",
                "ELR 起源团", "elr", "/gateway/admin/**", 30));

        doc.put("projects", projects);
        return doc;
    }

    private static Map<String, Object> baseProject(String id, String displayName, String description,
                                                   String category, String owner,
                                                   String routePrefix, String apiPrefix, int refreshSeconds) {
        Map<String, Object> p = new LinkedHashMap<>();
        p.put("projectId", id);
        p.put("displayName", displayName);
        p.put("description", description);
        p.put("category", category);
        p.put("owner", owner);
        p.put("status", "ACTIVE");
        p.put("domain", "https://<待碳基确认的统一域名>");

        Map<String, Object> gateway = new LinkedHashMap<>();
        gateway.put("routeIdPrefix", "route-" + routePrefix + "-");
        gateway.put("apiPrefix", apiPrefix);
        gateway.put("frontendPermissions", List.of("ui-config:read"));
        gateway.put("routes", new ArrayList<Map<String, Object>>());
        p.put("gateway", gateway);

        Map<String, Object> portal = new LinkedHashMap<>();
        portal.put("pageTitle", displayName + " · 运行总览");
        portal.put("welcomeText", "登录后可查看本项目的网关、接口、令牌与最近配置变更");
        portal.put("refreshSeconds", refreshSeconds);
        portal.put("reportCards", List.of("gateway", "routes", "services", "tokens", "audit"));
        p.put("portal", portal);

        p.put("updatedAt", Instant.now().toString());
        p.put("updatedBy", "system");
        return p;
    }
}

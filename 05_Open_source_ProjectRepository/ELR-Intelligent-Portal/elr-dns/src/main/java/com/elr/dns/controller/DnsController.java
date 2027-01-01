package com.elr.dns.controller;

import com.elr.dns.service.DnsService;
import com.elr.dns.service.DnsStats;
import com.elr.dns.service.ResolveResult;
import com.elr.dns.service.ServiceInstanceInfo;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 第一关（HttpDNS）配置与解析接口。
 *
 * <p>写接口（POST / PUT / DELETE）统一由 {@code DnsAdminAuthFilter} 保护，
 * 因此本类不再重复做鉴权。</p>
 */
@RestController
@RequestMapping("/api/dns")
public class DnsController {

    private static final Logger log = LoggerFactory.getLogger(DnsController.class);

    private static final int DEFAULT_TTL = 3600;
    private static final int DEFAULT_WEIGHT = 100;
    private static final int MAX_PORT = 65535;

    private final DnsService dnsService;

    public DnsController(DnsService dnsService) {
        this.dnsService = dnsService;
    }

    /**
     * 解析域名。
     *
     * <p>响应里的 {@code client_region} / {@code instance_region} / {@code tier} 是就近调度的可观测面：
     * 排障时无需翻日志就能回答「为什么把我调度到这台机器」。</p>
     */
    @GetMapping("/resolve")
    public Map<String, Object> resolve(
            @RequestParam("domain") String domain,
            @RequestHeader(value = "X-Forwarded-For", defaultValue = "127.0.0.1") String clientIp) {
        ResolveResult result = dnsService.resolve(domain, clientIp);
        // 用 LinkedHashMap 而非 Map.of：解析不出地域时字段为 null，而 Map.of 不允许 null 值
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("domain", domain);
        body.put("ip", result.ip());
        body.put("client_ip", result.clientIp());
        body.put("client_region", result.clientRegion());
        body.put("instance_region", result.instanceRegion());
        body.put("tier", result.tier());
        body.put("tier_name", result.tierName());
        return body;
    }

    /**
     * 全部已配置域名。
     */
    @GetMapping("/domains")
    public ResponseEntity<Map<String, Object>> getDomains() {
        return ResponseEntity.ok(Map.of("domains", dnsService.getAllDomains()));
    }

    /**
     * 新增域名。
     */
    @PostMapping("/domains")
    public ResponseEntity<Map<String, Object>> addDomain(@RequestBody Map<String, Object> request) {
        String domainName = asString(request.get("domain_name"));
        if (domainName == null) {
            return badRequest("domain_name 不能为空");
        }
        int ttl = asInt(request.get("ttl"), DEFAULT_TTL);
        try {
            dnsService.addDomain(domainName, ttl);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        }
        return ResponseEntity.ok(Map.of(
                "message", "Domain added successfully",
                "domain", domainName,
                "ttl", ttl));
    }

    /**
     * 更新域名 TTL（幂等 upsert）。
     */
    @PutMapping("/domains/{domainName}")
    public ResponseEntity<Map<String, Object>> updateDomain(
            @PathVariable("domainName") String domainName,
            @RequestBody Map<String, Object> request) {
        int ttl = asInt(request.get("ttl"), DEFAULT_TTL);
        try {
            dnsService.addDomain(domainName, ttl);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        }
        return ResponseEntity.ok(Map.of(
                "message", "Domain updated successfully",
                "domain", domainName,
                "ttl", ttl));
    }

    /**
     * 删除域名，并级联删除其下全部实例。
     *
     * <p>返回被级联删除的实例数量，让调用方能确认「确实清干净了」。</p>
     */
    @DeleteMapping("/domains/{domainName}")
    public ResponseEntity<Map<String, Object>> deleteDomain(@PathVariable("domainName") String domainName) {
        int removedInstances;
        try {
            removedInstances = dnsService.deleteDomain(domainName);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        }
        return ResponseEntity.ok(Map.of(
                "message", "Domain deleted successfully",
                "domain", domainName,
                "removed_instances", removedInstances));
    }

    /**
     * 全部服务实例。
     */
    @GetMapping("/instances")
    public ResponseEntity<Map<String, Object>> getInstances() {
        List<ServiceInstanceInfo> instances = dnsService.listInstances();
        return ResponseEntity.ok(Map.of(
                "total", instances.size(),
                "instances", instances));
    }

    /**
     * 注册服务实例（<b>幂等 upsert</b>）。
     *
     * <p>各 {@code elr-nginx} 节点每 30 秒心跳一次都会调用本接口，
     * 幂等键为「域名 + IP + 端口」：重复调用只刷新心跳时间戳，不会新增记录。</p>
     *
     * <p>注意：历史实现直接写 {@code (int) request.get("port")}。
     * 因为 {@code Map#get} 返回 {@code Object}，该写法编译期会插入 {@code checkcast Integer} 再拆箱，
     * 强依赖 JSON 反序列化出的具体包装类型：
     * 只要客户端把 port/ttl 传成字符串（如 {@code "8080"}）或小数，就会抛
     * {@link ClassCastException}；传 {@code null} 则抛 {@link NullPointerException}，
     * 表现为 500 而不是可读的参数错误。这里统一走安全转换并返回 400。</p>
     */
    @PostMapping("/instances")
    public ResponseEntity<Map<String, Object>> addInstance(@RequestBody Map<String, Object> request) {
        String domainName = asString(request.get("domain_name"));
        String ipAddress = asString(request.get("ip_address"));
        Integer port = asNullableInt(request.get("port"));

        if (domainName == null || ipAddress == null || port == null) {
            return badRequest("domain_name / ip_address / port 不能为空");
        }

        int weight = asInt(request.get("weight"), DEFAULT_WEIGHT);
        String region = asString(request.get("region"));

        try {
            dnsService.addServiceInstance(domainName, ipAddress, port, weight, region);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        }

        return ResponseEntity.ok(Map.of(
                "message", "Service instance registered successfully",
                "domain", domainName,
                "ip", ipAddress,
                "port", port));
    }

    /**
     * 更新实例权重 / 地域（运维手工干预）。
     *
     * <p>注意 {@code weight} 会在下一次心跳到达时被节点自述值覆盖；
     * {@code region} 只有在节点未声明地域时才会长期保留。</p>
     */
    @PutMapping("/instances/{instanceId}")
    public ResponseEntity<Map<String, Object>> updateInstance(
            @PathVariable("instanceId") long instanceId,
            @RequestBody Map<String, Object> request) {
        Integer weight = asNullableInt(request.get("weight"));
        String region = asString(request.get("region"));

        if (weight == null && region == null) {
            return badRequest("weight 与 region 至少需要提供一个");
        }
        if (weight != null && weight <= 0) {
            return badRequest("weight 必须为正整数");
        }

        boolean updated;
        try {
            updated = dnsService.updateInstanceMeta(instanceId, weight, region);
        } catch (IllegalArgumentException e) {
            return badRequest(e.getMessage());
        }
        if (!updated) {
            return notFound("实例不存在: " + instanceId);
        }
        return ResponseEntity.ok(Map.of(
                "message", "Instance updated successfully",
                "instance_id", instanceId));
    }

    /**
     * 物理删除实例（手动摘除）。节点的下一次心跳会重新将其注册回来。
     */
    @DeleteMapping("/instances/{instanceId}")
    public ResponseEntity<Map<String, Object>> deleteInstance(@PathVariable("instanceId") long instanceId) {
        if (!dnsService.deleteInstance(instanceId)) {
            return notFound("实例不存在: " + instanceId);
        }
        return ResponseEntity.ok(Map.of(
                "message", "Instance deleted successfully",
                "instance_id", instanceId));
    }

    /**
     * 强制将实例置为健康。
     *
     * <p>用途：实例因瞬时抖动被探活判死，但实际可用时，无需等待下一个检查周期即可恢复流量。</p>
     */
    @PostMapping("/instances/{instanceId}/enable")
    public ResponseEntity<Map<String, Object>> enableInstance(@PathVariable("instanceId") long instanceId) {
        if (!dnsService.updateHealthStatus(instanceId, true)) {
            return notFound("实例不存在: " + instanceId);
        }
        return ResponseEntity.ok(Map.of(
                "message", "Instance enabled successfully",
                "instance_id", instanceId));
    }

    /**
     * 运行时快照。
     *
     * <p>重点看 {@code geo_prefix_entries}：为 0 说明地域数据没加载进来，
     * 此时「就近」不会生效（会自动退化为全局加权轮询）。</p>
     */
    @GetMapping("/stats")
    public ResponseEntity<DnsStats> stats() {
        return ResponseEntity.ok(dnsService.stats());
    }

    /**
     * 热加载地域数据。
     *
     * <p>补齐或更新地域前缀表文件后调用本接口即可生效，无需重启服务。</p>
     */
    @PostMapping("/geo/reload")
    public ResponseEntity<Map<String, Object>> reloadGeoData() {
        boolean reloaded = dnsService.reloadGeoData();
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("message", reloaded ? "Geo data reloaded" : "Geo data source not reloadable or unavailable");
        body.put("reloaded", reloaded);
        DnsStats stats = dnsService.stats();
        body.put("geo_mode", stats.geoMode());
        body.put("geo_prefix_entries", stats.geoPrefixEntries());
        return ResponseEntity.ok(body);
    }

    // ------------------------------------------------------------------
    // 安全类型转换
    // ------------------------------------------------------------------

    private static int asInt(Object value, int defaultValue) {
        Integer parsed = asNullableInt(value);
        return parsed == null ? defaultValue : parsed;
    }

    private static Integer asNullableInt(Object value) {
        if (value instanceof Number number) {
            return number.intValue();
        }
        if (value instanceof String text) {
            String trimmed = text.trim();
            if (trimmed.isEmpty()) {
                return null;
            }
            try {
                return (int) Double.parseDouble(trimmed);
            } catch (NumberFormatException e) {
                log.debug("无法解析为整数: {}", trimmed);
                return null;
            }
        }
        return null;
    }

    private static String asString(Object value) {
        if (value instanceof String text && !text.isBlank()) {
            return text.trim();
        }
        return null;
    }

    private static ResponseEntity<Map<String, Object>> badRequest(String message) {
        return ResponseEntity.status(HttpStatus.BAD_REQUEST)
                .body(Map.of("success", false, "message", message));
    }

    private static ResponseEntity<Map<String, Object>> notFound(String message) {
        return ResponseEntity.status(HttpStatus.NOT_FOUND)
                .body(Map.of("success", false, "message", message));
    }
}

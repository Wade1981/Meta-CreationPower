package com.elr.nginx.integration;

import com.elr.nginx.config.ElrNginxProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.BodyInserters;
import org.springframework.web.reactive.function.client.WebClient;
import reactor.core.publisher.Mono;

import java.net.InetAddress;
import java.time.Duration;
import java.util.Map;

/**
 * 第一关联动：将本边缘节点注册到 elr-dns。
 *
 * <p>每个 elr-nginx 节点启动后定期向 elr-dns 报活，参与加权解析。
 * 这实现了第二关的水平扩展：新增一个边缘节点，DNS 会自动把它加入轮询池。</p>
 *
 * <p>默认关闭（register.enabled=false），需要人工开启并配置 dnsApi、apiKey、
 * domainName 等参数。</p>
 */
@Component
public class DnsRegistrar {

    private static final Logger log = LoggerFactory.getLogger(DnsRegistrar.class);

    private final ElrNginxProperties.Register register;
    private final WebClient client;

    public DnsRegistrar(ElrNginxProperties properties) {
        this.register = properties.getRegister();
        this.client = WebClient.builder()
                .baseUrl(register.getDnsApi())
                .build();
    }

    @Scheduled(fixedDelayString = "${elr.nginx.register.interval-ms:30000}")
    public void heartbeat() {
        if (!register.isEnabled()) {
            return;
        }
        String ip = resolveIp();
        if (ip == null || ip.isBlank()) {
            log.warn("注册到 elr-dns 失败：无法解析 advertisedIp，跳过本次心跳");
            return;
        }

        String apiKey = register.getApiKey();
        String authHeader = apiKey == null || apiKey.isBlank() ? "" : apiKey;

        // 1) 确保域名存在
        Mono<Void> createDomain = client.post()
                .uri("/api/dns/domains")
                .header("X-API-Key", authHeader)
                .body(BodyInserters.fromValue(Map.of(
                        "domain_name", register.getDomainName(),
                        "ttl", 60)))
                .retrieve()
                .toBodilessEntity()
                .timeout(Duration.ofSeconds(5))
                .onErrorResume(e -> {
                    // 域名已存在等幂等错误，忽略
                    log.debug("创建域名 {} 时忽略错误：{}", register.getDomainName(), e.getMessage());
                    return Mono.empty();
                })
                .then();

        // 2) 注册/刷新节点
        Mono<Void> registerInstance = client.post()
                .uri("/api/dns/instances")
                .header("X-API-Key", authHeader)
                .body(BodyInserters.fromValue(Map.of(
                        "domain_name", register.getDomainName(),
                        // 字段名必须与第一关严格对齐：第一关读的是 ip_address。
                        // 曾误写为 ip，导致注册持续收到 400，且被 onErrorResume 静默降级为一条
                        // WARN 日志，表现为「域名建好了但实例永远为空」，边缘节点进不了解析池。
                        // 幂等键为「域名 + IP + 端口」，因此无需传 instance_id。
                        "ip_address", ip,
                        "port", register.getPort(),
                        "weight", register.getWeight(),
                        "region", register.getRegion() == null ? "" : register.getRegion())))
                .retrieve()
                .toBodilessEntity()
                .timeout(Duration.ofSeconds(5))
                .doOnSuccess(v -> log.debug("已注册到 elr-dns：{} -> {}:{}（weight={}）",
                        register.getDomainName(), ip, register.getPort(), register.getWeight()))
                .onErrorResume(e -> {
                    log.warn("注册到 elr-dns 失败：{}", e.getMessage());
                    return Mono.empty();
                })
                .then();

        createDomain.then(registerInstance).subscribe();
    }

    private String resolveIp() {
        String advertised = register.getAdvertisedIp();
        if (advertised != null && !advertised.isBlank()) {
            return advertised;
        }
        try {
            return InetAddress.getLocalHost().getHostAddress();
        } catch (Exception e) {
            return null;
        }
    }
}

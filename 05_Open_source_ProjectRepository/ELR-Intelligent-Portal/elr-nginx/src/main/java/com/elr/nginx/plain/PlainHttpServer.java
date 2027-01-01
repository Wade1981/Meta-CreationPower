package com.elr.nginx.plain;

import com.elr.nginx.config.ElrNginxProperties;
import com.elr.nginx.upstream.UpstreamRegistry;
import io.netty.handler.codec.http.HttpHeaderNames;
import jakarta.annotation.PostConstruct;
import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import reactor.netty.DisposableServer;
import reactor.netty.http.server.HttpServer;
import reactor.netty.http.server.HttpServerRoutes;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.function.Consumer;

/**
 * 明文端口服务（默认 80）。
 *
 * <p>职责单一：ACME HTTP-01 挑战、节点存活探针、301 跳转 HTTPS。
 * 不处理业务流量，因此即使 80 端口因权限问题无法启动，也不影响 443 业务。</p>
 *
 * <p><b>启动失败不致命：</b>很多运行环境（Windows 开发机、Docker rootless）不允许绑定 80。
 * 这里捕获并记录异常，主业务服务器继续运行。</p>
 */
@Component
public class PlainHttpServer {

    private static final Logger log = LoggerFactory.getLogger(PlainHttpServer.class);

    private final ElrNginxProperties properties;
    private final UpstreamRegistry registry;

    private volatile DisposableServer server;

    public PlainHttpServer(ElrNginxProperties properties, UpstreamRegistry registry) {
        this.properties = properties;
        this.registry = registry;
    }

    @PostConstruct
    public void start() {
        if (!properties.getPlainHttp().isEnabled()) {
            log.info("明文端口已关闭（elr.nginx.plain-http.enabled=false）");
            return;
        }
        int port = properties.getPlainHttp().getPort();
        try {
            this.server = HttpServer.create()
                    .port(port)
                    .route(routes())
                    .bindNow();
            log.info("明文端口已启动：port={}，负责 ACME/探针/301", port);
        } catch (Exception e) {
            log.warn("明文端口启动失败（不影响主业务）：port={}, error={}", port, e.getMessage());
        }
    }

    @PreDestroy
    public void stop() {
        if (server != null) {
            try {
                server.disposeNow(java.time.Duration.ofSeconds(3));
                log.info("明文端口已停止");
            } catch (Exception e) {
                log.debug("明文端口停止异常（忽略）：{}", e.getMessage());
            }
        }
    }

    private Consumer<HttpServerRoutes> routes() {
        return routes -> {
            routes.get(properties.getPlainHttp().getHealthPath(), (req, res) -> {
                res.status(200);
                res.header(HttpHeaderNames.CONTENT_TYPE, "application/json");
                String json = "{\"service\":\"elr-nginx\",\"status\":\"UP\",\"version\":" + registry.getVersion() + "}";
                return res.sendString(reactor.core.publisher.Mono.just(json));
            });

            routes.get("/.well-known/acme-challenge/{token}", (req, res) -> {
                String token = req.param("token");
                if (token == null || token.contains("..") || token.contains("/") || token.contains("\\")) {
                    res.status(403);
                    return res.sendString(reactor.core.publisher.Mono.just("invalid token"));
                }
                Path webroot = Path.of(properties.getPlainHttp().getAcmeWebroot()).toAbsolutePath().normalize();
                Path file = webroot.resolve(token).normalize();
                if (!file.startsWith(webroot) || !Files.isRegularFile(file)) {
                    res.status(404);
                    return res.sendString(reactor.core.publisher.Mono.just("challenge not found"));
                }
                res.status(200);
                res.header(HttpHeaderNames.CONTENT_TYPE, "text/plain");
                return res.sendByteArray(reactor.core.publisher.Mono.fromCallable(() -> Files.readAllBytes(file)));
            });

            // 兜底：其他请求 301 到 HTTPS 或返回 404
            routes.route(req -> true, (req, res) -> {
                if (properties.getPlainHttp().isRedirectToHttps()) {
                    String host = req.requestHeaders().get(HttpHeaderNames.HOST);
                    if (host == null || host.isBlank()) {
                        host = "localhost";
                    }
                    String location = "https://" + host + req.uri();
                    res.status(301);
                    res.header(HttpHeaderNames.LOCATION, location);
                    return res.sendString(reactor.core.publisher.Mono.just("Moved Permanently"));
                } else {
                    res.status(404);
                    return res.sendString(reactor.core.publisher.Mono.just("Not Found"));
                }
            });
        };
    }
}

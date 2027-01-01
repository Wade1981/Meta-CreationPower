package com.elr.nginx.local;

import com.elr.nginx.config.ElrNginxProperties;
import com.elr.nginx.upstream.UpstreamRegistry;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 本机服务接口（不依赖上游）。
 *
 * <p>这些路径由 {@link UpstreamRegistry#isLocalPath} 识别并跳过反向代理，
 * 直接由本 Controller 处理。</p>
 */
@RestController
public class LocalController {

    private final ElrNginxProperties properties;
    private final UpstreamRegistry registry;

    public LocalController(ElrNginxProperties properties, UpstreamRegistry registry) {
        this.properties = properties;
        this.registry = registry;
    }

    @GetMapping("/healthz")
    public ResponseEntity<Map<String, Object>> healthz() {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("service", "elr-nginx");
        body.put("status", "UP");
        body.put("version", registry.getVersion());
        body.put("source", registry.getSource());
        return ResponseEntity.ok(body);
    }

    @GetMapping("/edge/ping")
    public ResponseEntity<String> ping() {
        return ResponseEntity.ok("pong");
    }

    @RequestMapping("/actuator/health")
    public ResponseEntity<Map<String, Object>> actuatorHealth() {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("status", "UP");
        return ResponseEntity.ok(body);
    }

    /**
     * ACME HTTP-01 挑战响应（在 TLS 主端口上兜底，也用于明文端口）。
     */
    @GetMapping("/.well-known/acme-challenge/{token}")
    public ResponseEntity<?> acmeChallenge(@PathVariable String token) throws IOException {
        if (token == null || token.isBlank() || token.contains("..") || token.contains("/") || token.contains("\\")) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body("invalid token");
        }
        Path webroot = Path.of(properties.getPlainHttp().getAcmeWebroot()).toAbsolutePath().normalize();
        Path file = webroot.resolve(token).normalize();
        if (!file.startsWith(webroot)) {
            return ResponseEntity.status(HttpStatus.FORBIDDEN).body("invalid token");
        }
        if (!Files.isRegularFile(file)) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body("challenge not found");
        }
        Resource resource = new FileSystemResource(file);
        return ResponseEntity.ok()
                .contentType(MediaType.valueOf("text/plain"))
                .body(resource);
    }
}

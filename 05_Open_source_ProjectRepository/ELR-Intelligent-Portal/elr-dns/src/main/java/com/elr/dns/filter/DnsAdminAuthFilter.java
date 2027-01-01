package com.elr.dns.filter;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Set;

/**
 * 第一关（elr-dns）写接口鉴权过滤器。
 *
 * <p><b>为什么需要它：</b>{@code /api/dns/**} 中的写操作（新增域名、新增服务实例）会直接改变
 * 整个集群的解析结果。若匿名可写，攻击者只要能把 {@code api.elr.com} 指向自己的服务器，
 * 就能完成全量流量劫持。此前的实现对这些接口完全开放。</p>
 *
 * <p><b>策略（默认安全，且零配置可运行）：</b></p>
 * <ol>
 *   <li>配置了 {@code elr.dns.admin-api-key} → 写接口必须携带匹配的 {@code X-API-Key} 头，否则 401；</li>
 *   <li>未配置密钥 → 写接口只允许**回环地址**调用（本机运维/脚本），其余一律 403。</li>
 * </ol>
 *
 * <p>读接口（{@code GET /api/dns/resolve}、{@code GET /api/dns/domains}）保持匿名，
 * 因为解析是高频读且不修改任何状态。</p>
 *
 * <p>说明：本工程刻意不引入 {@code spring-boot-starter-security}
 * （该 starter 会自动开启 HTTP Basic，导致接口不可用），因此这里使用原生 Servlet 过滤器实现。</p>
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 10)
public class DnsAdminAuthFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(DnsAdminAuthFilter.class);

    /** 会被视为「写操作」的 HTTP 方法。 */
    private static final Set<String> WRITE_METHODS = Set.of("POST", "PUT", "PATCH", "DELETE");

    private static final String API_KEY_HEADER = "X-API-Key";
    private static final String PROTECTED_PREFIX = "/api/dns";

    /** 写接口访问令牌。留空表示「未配置」，此时写接口仅允许回环来源。 */
    @Value("${elr.dns.admin-api-key:}")
    private String adminApiKey = "";

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        String path = request.getRequestURI();
        if (path == null || !path.startsWith(PROTECTED_PREFIX)) {
            return true;
        }
        String method = request.getMethod();
        return method == null || !WRITE_METHODS.contains(method.toUpperCase());
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request,
                                    HttpServletResponse response,
                                    FilterChain filterChain) throws ServletException, IOException {
        String configuredKey = adminApiKey == null ? "" : adminApiKey.trim();

        if (!configuredKey.isEmpty()) {
            String provided = request.getHeader(API_KEY_HEADER);
            if (!constantTimeEquals(configuredKey, provided)) {
                log.warn("elr-dns 写接口鉴权失败（令牌缺失或不匹配）: method={}, path={}, remote={}",
                        request.getMethod(), request.getRequestURI(), request.getRemoteAddr());
                reject(response, HttpServletResponse.SC_UNAUTHORIZED, "无效或缺失的 X-API-Key");
                return;
            }
            filterChain.doFilter(request, response);
            return;
        }

        if (!isLoopback(request.getRemoteAddr())) {
            log.warn("elr-dns 写接口被拒绝（未配置令牌且来源非回环）: method={}, path={}, remote={}",
                    request.getMethod(), request.getRequestURI(), request.getRemoteAddr());
            reject(response, HttpServletResponse.SC_FORBIDDEN,
                    "写接口仅允许回环地址调用；跨机写入请配置 elr.dns.admin-api-key 并携带 X-API-Key");
            return;
        }

        filterChain.doFilter(request, response);
    }

    /**
     * 定长时间比较，避免通过响应时间差逐字节猜测令牌。
     */
    private static boolean constantTimeEquals(String expected, String actual) {
        if (actual == null) {
            return false;
        }
        return MessageDigest.isEqual(
                expected.getBytes(StandardCharsets.UTF_8),
                actual.trim().getBytes(StandardCharsets.UTF_8));
    }

    private static boolean isLoopback(String remoteAddr) {
        if (remoteAddr == null) {
            return false;
        }
        return "127.0.0.1".equals(remoteAddr)
                || "::1".equals(remoteAddr)
                || "0:0:0:0:0:0:0:1".equals(remoteAddr)
                || remoteAddr.startsWith("127.");
    }

    private static void reject(HttpServletResponse response, int status, String message) throws IOException {
        response.setStatus(status);
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write("{\"success\":false,\"message\":\"" + message + "\"}");
    }
}

package com.elr.gateway.filter;

import org.springframework.core.io.buffer.DataBuffer;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.server.reactive.ServerHttpResponse;
import reactor.core.publisher.Mono;

import java.nio.charset.StandardCharsets;

/**
 * 过滤器层统一的 JSON 响应输出。
 * <p>过滤器工作在 WebFlux 之上，无法使用 {@code @RestController} 的返回值序列化，
 * 因此这里集中处理状态码、Content-Type 与 JSON 转义，避免各过滤器各自拼字符串导致响应格式不一致。</p>
 */
public final class WebResponses {

    private WebResponses() {
    }

    public static Mono<Void> unauthorized(ServerHttpResponse response, String message) {
        return write(response, HttpStatus.UNAUTHORIZED, 401, message);
    }

    public static Mono<Void> forbidden(ServerHttpResponse response, String message) {
        return write(response, HttpStatus.FORBIDDEN, 403, message);
    }

    public static Mono<Void> badRequest(ServerHttpResponse response, String message) {
        return write(response, HttpStatus.BAD_REQUEST, 400, message);
    }

    public static Mono<Void> write(ServerHttpResponse response, HttpStatus status, int code, String message) {
        response.setStatusCode(status);
        response.getHeaders().setContentType(MediaType.APPLICATION_JSON);

        String body = "{\"code\":" + code + ",\"message\":\"" + escape(message) + "\"}";
        DataBuffer buffer = response.bufferFactory().wrap(body.getBytes(StandardCharsets.UTF_8));
        return response.writeWith(Mono.just(buffer));
    }

    /**
     * 最小 JSON 字符串转义，防止消息内容破坏 JSON 结构或注入响应头。
     */
    private static String escape(String text) {
        if (text == null) {
            return "";
        }
        StringBuilder sb = new StringBuilder(text.length() + 8);
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            switch (c) {
                case '"':
                    sb.append("\\\"");
                    break;
                case '\\':
                    sb.append("\\\\");
                    break;
                case '\n':
                    sb.append("\\n");
                    break;
                case '\r':
                    sb.append("\\r");
                    break;
                case '\t':
                    sb.append("\\t");
                    break;
                default:
                    if (c < 0x20) {
                        sb.append(String.format("\\u%04x", (int) c));
                    } else {
                        sb.append(c);
                    }
            }
        }
        return sb.toString();
    }
}

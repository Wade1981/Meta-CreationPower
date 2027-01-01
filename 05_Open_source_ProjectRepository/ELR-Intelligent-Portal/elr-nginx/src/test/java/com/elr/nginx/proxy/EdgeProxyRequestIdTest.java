package com.elr.nginx.proxy;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@code X-Request-Id} 兜底逻辑的回归测试。
 *
 * <p>回归背景：该头原先只从客户端读取、未做兜底。客户端（浏览器、curl、普通小程序请求）通常不会
 * 携带它，于是 {@code null} 被直接写入上游请求头，Netty 抛
 * {@code NullPointerException: value}，表现为**所有**代理请求 502。
 * 由于该路径没有测试覆盖，构建与既有用例依旧全绿。</p>
 *
 * <p>设计语义：请求ID由「首个入口」生成并全链路透传，而第二关通常就是首个入口，
 * 因此缺失时必须自己生成，而不是把 null 传下去。</p>
 */
class EdgeProxyRequestIdTest {

    private static final int MAX_LENGTH = 64;

    private static String sanitize(String raw) throws Exception {
        Method method = EdgeProxyWebFilter.class.getDeclaredMethod("sanitizeRequestId", String.class);
        method.setAccessible(true);
        try {
            return (String) method.invoke(null, raw);
        } catch (InvocationTargetException e) {
            Throwable cause = e.getCause();
            throw cause instanceof Exception ? (Exception) cause : new IllegalStateException(cause);
        }
    }

    @Test
    @DisplayName("缺失时兜底生成 32 位十六进制（与 Nginx $request_id 对齐）")
    void generatesWhenMissing() throws Exception {
        String generated = sanitize(null);
        assertNotNull(generated);
        assertFalse(generated.isBlank());
        assertEquals(32, generated.length());
        assertTrue(generated.matches("[0-9a-f]{32}"), "实际值：" + generated);
    }

    @Test
    @DisplayName("全空白或全非法字符同样兜底生成")
    void generatesWhenBlankOrIllegal() throws Exception {
        assertTrue(sanitize("   ").matches("[0-9a-f]{32}"));
        assertTrue(sanitize("\r\n").matches("[0-9a-f]{32}"));
        assertTrue(sanitize("\u0001\u0002").matches("[0-9a-f]{32}"));
    }

    @Test
    @DisplayName("合法的外部请求ID原样沿用")
    void keepsValidIncoming() throws Exception {
        assertEquals("trace-abc-123", sanitize("trace-abc-123"));
    }

    @Test
    @DisplayName("CR/LF 等控制字符被剥离，杜绝头注入")
    void stripsControlCharacters() throws Exception {
        String cleaned = sanitize("abc\r\nX-Injected: 1");
        assertFalse(cleaned.contains("\r"));
        assertFalse(cleaned.contains("\n"));
        assertEquals("abcX-Injected:1", cleaned);
    }

    @Test
    @DisplayName("超长请求ID被截断到上限，避免头与日志被撑爆")
    void truncatesOverlong() throws Exception {
        String cleaned = sanitize("a".repeat(500));
        assertEquals(MAX_LENGTH, cleaned.length());
    }
}

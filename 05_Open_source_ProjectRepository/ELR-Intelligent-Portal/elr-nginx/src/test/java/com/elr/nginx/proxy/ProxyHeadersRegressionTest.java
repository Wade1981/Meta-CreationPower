package com.elr.nginx.proxy;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.HashSet;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * {@link ProxyHeaders} 的回归测试。
 *
 * <p>本类补的是「类注释声明要配单元测试、但实际长期缺测」的空白。缺失的代价已经真实发生过：
 * {@code INTERNAL_IDENTITY} 曾用 {@code Set.of} 承载重复元素，类初始化直接抛
 * {@code ExceptionInInitializerError}；由于没有任何测试触碰该类，构建与既有用例全绿，
 * 直到真实代理请求进来才暴露——表现为所有转发请求连接被关闭。</p>
 */
class ProxyHeadersRegressionTest {

    @Test
    @DisplayName("身份头集合必须能完成类初始化（Set.of 遇重复元素会直接抛异常）")
    void internalIdentityInitializes() {
        Set<String> identity = ProxyHeaders.INTERNAL_IDENTITY;
        assertNotNull(identity);
        assertFalse(identity.isEmpty());
    }

    @Test
    @DisplayName("身份头集合不得含重复元素")
    void internalIdentityHasNoDuplicates() {
        Set<String> identity = ProxyHeaders.INTERNAL_IDENTITY;
        // Set.of 本身已保证不重复；此处防止将来被改成 List 或手工构造而退化
        assertEquals(new HashSet<>(identity).size(), identity.size());
    }

    @Test
    @DisplayName("必须覆盖会被下游无条件信任的身份头")
    void coversTrustedIdentityHeaders() {
        assertTrue(ProxyHeaders.isInternalIdentity("X-User-Id"));
        assertTrue(ProxyHeaders.isInternalIdentity("X-User-Role"));
        assertTrue(ProxyHeaders.isInternalIdentity("X-Service-Id"));
        assertTrue(ProxyHeaders.isInternalIdentity("X-Gateway-Auth-Mode"));
        assertTrue(ProxyHeaders.isInternalIdentity("X-Authenticated-User"));
    }

    @Test
    @DisplayName("身份头与跳接口头判定均大小写不敏感")
    void matchingIsCaseInsensitive() {
        assertTrue(ProxyHeaders.isInternalIdentity("x-user-id"));
        assertTrue(ProxyHeaders.isInternalIdentity("X-USER-ID"));
        assertTrue(ProxyHeaders.isHopByHop("Connection"));
        assertTrue(ProxyHeaders.isHopByHop("TRANSFER-ENCODING"));
        assertFalse(ProxyHeaders.isInternalIdentity(null));
        assertFalse(ProxyHeaders.isHopByHop(null));
    }

    @Test
    @DisplayName("身份头与跳接口头一律不可转发，普通业务头可转发")
    void forwardableExcludesSensitiveHeaders() {
        assertFalse(ProxyHeaders.forwardable("X-User-Id"));
        assertFalse(ProxyHeaders.forwardable("X-Service-Id"));
        assertFalse(ProxyHeaders.forwardable("Connection"));
        assertFalse(ProxyHeaders.forwardable("Keep-Alive"));
        assertFalse(ProxyHeaders.forwardable(null));
        assertFalse(ProxyHeaders.forwardable(""));

        assertTrue(ProxyHeaders.forwardable("Accept"));
        assertTrue(ProxyHeaders.forwardable("Authorization"));
    }

    @Test
    @DisplayName("直连对端不可信时必须丢弃客户端伪造的 X-Forwarded-For")
    void dropsForwardedForFromUntrustedPeer() {
        assertNull(ProxyHeaders.usableForwardedForPrefix(false, "1.2.3.4"));
        assertNull(ProxyHeaders.usableForwardedForPrefix(false, "1.2.3.4, 5.6.7.8"));
    }

    @Test
    @DisplayName("直连对端可信时才沿用 X-Forwarded-For，并补齐结尾逗号")
    void keepsForwardedForFromTrustedPeer() {
        assertEquals("1.2.3.4,", ProxyHeaders.usableForwardedForPrefix(true, "1.2.3.4"));
        assertEquals("1.2.3.4,", ProxyHeaders.usableForwardedForPrefix(true, "1.2.3.4,"));
        assertEquals("1.2.3.4,5.6.7.8,", ProxyHeaders.usableForwardedForPrefix(true, " 1.2.3.4,5.6.7.8 "));
    }

    @Test
    @DisplayName("缺失或空白的 X-Forwarded-For 不沿用")
    void ignoresBlankForwardedFor() {
        assertNull(ProxyHeaders.usableForwardedForPrefix(true, null));
        assertNull(ProxyHeaders.usableForwardedForPrefix(true, ""));
        assertNull(ProxyHeaders.usableForwardedForPrefix(true, "   "));
    }
}

package com.elr.nginx.support;

import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class IpSupportTest {

    @Test
    void exactMatch() {
        List<String> rules = List.of("127.0.0.1", "::1");
        assertTrue(IpSupport.matches("127.0.0.1", rules));
        assertTrue(IpSupport.matches("::1", rules));
        assertFalse(IpSupport.matches("192.168.1.1", rules));
    }

    @Test
    void ipv4MappedNormalizes() {
        List<String> rules = List.of("127.0.0.1");
        assertTrue(IpSupport.matches("::ffff:127.0.0.1", rules));
    }

    @Test
    void cidrMatch() {
        List<String> rules = List.of("10.0.0.0/8", "192.168.0.0/16");
        assertTrue(IpSupport.matches("10.10.10.10", rules));
        assertTrue(IpSupport.matches("192.168.1.1", rules));
        assertFalse(IpSupport.matches("172.16.0.1", rules));
    }

    @Test
    void wildcardMatch() {
        assertTrue(IpSupport.matches("1.2.3.4", List.of("*")));
    }

    @Test
    void wildcardMatchesAnyLiteral() {
        assertTrue(IpSupport.matches("not-an-ip", List.of("*")));
        assertFalse(IpSupport.matches(null, List.of("*")));
        assertFalse(IpSupport.matches("1.2.3.4", List.of()));
    }
}

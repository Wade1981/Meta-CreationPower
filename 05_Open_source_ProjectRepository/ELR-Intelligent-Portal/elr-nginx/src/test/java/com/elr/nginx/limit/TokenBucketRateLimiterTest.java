package com.elr.nginx.limit;

import com.elr.nginx.config.ElrNginxProperties;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TokenBucketRateLimiterTest {

    private TokenBucketRateLimiter limiter;

    @BeforeEach
    void setUp() {
        ElrNginxProperties props = new ElrNginxProperties();
        props.setLimits(new ElrNginxProperties.Limits());
        props.getLimits().setRate(new ElrNginxProperties.Limits.Rate());
        props.getLimits().getRate().setMaxTrackedIps(100);
        limiter = new TokenBucketRateLimiter(props);
    }

    @Test
    void allowsUpToBurst() {
        assertTrue(limiter.tryAcquire("ip1", 10, 5));
        assertTrue(limiter.tryAcquire("ip1", 10, 5));
        assertTrue(limiter.tryAcquire("ip1", 10, 5));
        assertTrue(limiter.tryAcquire("ip1", 10, 5));
        assertTrue(limiter.tryAcquire("ip1", 10, 5));
        assertFalse(limiter.tryAcquire("ip1", 10, 5));
    }

    @Test
    void disabledWhenRpsZeroOrNegative() {
        assertTrue(limiter.tryAcquire("ip2", 0, 5));
        assertTrue(limiter.tryAcquire("ip2", 0, 5));
        assertTrue(limiter.tryAcquire("ip2", -1, 5));
    }

    @Test
    void differentKeysAreIndependent() {
        assertTrue(limiter.tryAcquire("ip3", 1, 1));
        assertFalse(limiter.tryAcquire("ip3", 1, 1));
        assertTrue(limiter.tryAcquire("ip4", 1, 1));
    }

    @Test
    void strictPathMatchExact() {
        ElrNginxProperties.Limits.StrictPath sp = new ElrNginxProperties.Limits.StrictPath();
        sp.setPath("/api/login");
        sp.setRps(5);
        sp.setBurst(10);

        ElrNginxProperties props = new ElrNginxProperties();
        props.setLimits(new ElrNginxProperties.Limits());
        props.getLimits().setRate(new ElrNginxProperties.Limits.Rate());
        props.getLimits().getRate().setStrictPaths(List.of(sp));
        TokenBucketRateLimiter pathLimiter = new TokenBucketRateLimiter(props);

        assertTrue(pathLimiter.matchStrictPath("/api/login") != null);
        assertTrue(pathLimiter.matchStrictPath("/api/login/") == null);
        assertTrue(pathLimiter.matchStrictPath("/api/logout") == null);
    }
}

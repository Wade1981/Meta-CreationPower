package com.elr.nginx.cache;

import com.elr.nginx.config.ElrNginxProperties;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.http.server.reactive.MockServerHttpRequest;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class StaticCacheServiceTest {

    private StaticCacheService cache;

    @BeforeEach
    void setUp() {
        ElrNginxProperties props = new ElrNginxProperties();
        props.setCache(new ElrNginxProperties.Cache());
        props.getCache().setEnabled(true);
        props.getCache().setMaxEntries(10);
        props.getCache().setMaxEntryBytes(1024);
        props.getCache().setMaxTotalBytes(4096);
        props.getCache().setTtlSeconds(60);
        props.getCache().setExtensions(List.of(".js", ".css"));
        cache = new StaticCacheService(props);
    }

    @Test
    void cacheableByExtension() {
        assertTrue(cache.cacheableRequest(request("/app.js")));
        assertTrue(cache.cacheableRequest(request("/style.css")));
    }

    @Test
    void notCacheableForNonStatic() {
        assertFalse(cache.cacheableRequest(request("/api/user")));
    }

    @Test
    void putAndGet() {
        byte[] body = "console.log(1)".getBytes();
        cache.put("/app.js", "application/javascript", body);

        StaticCacheService.Entry entry = cache.get("/app.js");
        assertNotNull(entry);
        assertArrayEquals(body, entry.body());
        assertEquals("application/javascript", entry.contentType());
        assertNotNull(entry.etag());
    }

    @Test
    void etag304() {
        byte[] body = "console.log(1)".getBytes();
        cache.put("/app.js", "application/javascript", body);
        StaticCacheService.Entry entry = cache.get("/app.js");

        MockServerHttpRequest reqIfNone = MockServerHttpRequest.get("/app.js")
                .header("If-None-Match", entry.etag())
                .build();
        assertTrue(cache.etagMatches(reqIfNone, entry));
    }

    @Test
    void expiredEntryRemoved() throws InterruptedException {
        ElrNginxProperties props = new ElrNginxProperties();
        props.setCache(new ElrNginxProperties.Cache());
        props.getCache().setEnabled(true);
        props.getCache().setMaxEntries(10);
        props.getCache().setMaxEntryBytes(1024);
        props.getCache().setMaxTotalBytes(4096);
        props.getCache().setTtlSeconds(1);
        props.getCache().setExtensions(List.of(".js"));
        StaticCacheService shortCache = new StaticCacheService(props);

        shortCache.put("/a.js", "application/javascript", "x".getBytes());
        assertNotNull(shortCache.get("/a.js"));
        Thread.sleep(1100);
        assertNull(shortCache.get("/a.js"));
    }

    private static org.springframework.mock.http.server.reactive.MockServerHttpRequest request(String path) {
        return MockServerHttpRequest.get(path).build();
    }
}

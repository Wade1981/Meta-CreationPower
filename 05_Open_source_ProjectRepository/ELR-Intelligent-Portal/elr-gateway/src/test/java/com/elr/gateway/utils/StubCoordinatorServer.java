package com.elr.gateway.utils;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * 测试用的协调服务桩。
 *
 * <p>在进程内起一个真实 HTTP 服务，用于校验 {@link CoordinatorClient} 发出的方法 / 路径 /
 * 请求体，并模拟 KV / Hash / Counter / keys 行为。不依赖外部网络，测试执行快且稳定。</p>
 */
public class StubCoordinatorServer implements AutoCloseable {

    public record Recorded(String method, String path, String query, String body, String token) {
    }

    private final HttpServer server;
    private final ObjectMapper mapper = new ObjectMapper();
    private final List<Recorded> recorded = new CopyOnWriteArrayList<>();
    private final Map<String, String> kv = new ConcurrentHashMap<>();
    private final Map<String, Map<String, String>> hashes = new ConcurrentHashMap<>();
    private final Map<String, Long> counters = new ConcurrentHashMap<>();
    private volatile Integer forcedStatus;
    private volatile String requiredToken;

    public StubCoordinatorServer() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", this::handle);
        server.start();
    }

    public String baseUrl() {
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    public List<Recorded> recorded() {
        return recorded;
    }

    public Recorded last() {
        return recorded.get(recorded.size() - 1);
    }

    public void clearRecorded() {
        recorded.clear();
    }

    public void forceStatus(int status) {
        this.forcedStatus = status;
    }

    public void reset() {
        this.forcedStatus = null;
    }

    public void requireToken(String token) {
        this.requiredToken = token;
    }

    public Map<String, String> kv() {
        return kv;
    }

    public Map<String, Map<String, String>> hashes() {
        return hashes;
    }

    public Map<String, Long> counters() {
        return counters;
    }

    @Override
    public void close() {
        server.stop(0);
    }

    private void handle(HttpExchange ex) throws IOException {
        String method = ex.getRequestMethod();
        String path = ex.getRequestURI().getPath();
        String query = ex.getRequestURI().getQuery();
        String body = new String(ex.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
        String token = ex.getRequestHeaders().getFirst("X-ELR-Token");
        recorded.add(new Recorded(method, path, query, body, token));

        if (requiredToken != null && !requiredToken.equals(token)) {
            respond(ex, 401, "{}");
            return;
        }
        if (forcedStatus != null) {
            respond(ex, forcedStatus, "{}");
            return;
        }

        try {
            route(method, path, query, body, ex);
        } catch (Exception e) {
            respond(ex, 500, "{\"error\":\"" + e.getMessage().replace("\"", "\\\"") + "\"}");
        }
    }

    private void route(String method, String path, String query, String body, HttpExchange ex) throws IOException {
        String[] seg = path.split("/");
        if (seg.length < 3 || !"api".equals(seg[1])) {
            respond(ex, 404, "{}");
            return;
        }
        String type = seg[2];

        if ("health".equals(type) && "GET".equals(method)) {
            respond(ex, 200, "{\"status\":\"UP\"}");
            return;
        }

        if ("kv".equals(type)) {
            handleKv(method, path, query, body, ex, seg);
            return;
        }
        if ("hash".equals(type)) {
            handleHash(method, path, body, ex, seg);
            return;
        }
        if ("counter".equals(type)) {
            handleCounter(method, path, body, ex, seg);
            return;
        }

        respond(ex, 404, "{}");
    }

    private void handleKv(String method, String path, String query, String body,
                          HttpExchange ex, String[] seg) throws IOException {
        if (seg.length == 3 && "GET".equals(method)) {
            String prefix = extractParam(query, "prefix");
            List<String> keys = new ArrayList<>();
            for (String k : kv.keySet()) {
                if (prefix == null || prefix.isBlank() || k.startsWith(prefix)) {
                    keys.add(k);
                }
            }
            respond(ex, 200, "{\"keys\":" + mapper.writeValueAsString(keys) + "}");
            return;
        }
        if (seg.length != 4) {
            respond(ex, 404, "{}");
            return;
        }
        String key = seg[3];
        switch (method) {
            case "GET" -> {
                String v = kv.get(key);
                respond(ex, v == null ? 404 : 200,
                        v == null ? "{}" : "{\"value\":" + mapper.writeValueAsString(v) + "}");
            }
            case "HEAD" -> respond(ex, kv.containsKey(key) ? 200 : 404, "{}");
            case "PUT" -> {
                JsonNode node = mapper.readTree(body);
                if (node.hasNonNull("value")) {
                    kv.put(key, node.get("value").asText());
                    respond(ex, 200, "{}");
                } else {
                    respond(ex, 400, "{}");
                }
            }
            case "DELETE" -> {
                kv.remove(key);
                respond(ex, 200, "{}");
            }
            default -> respond(ex, 405, "{}");
        }
    }

    private void handleHash(String method, String path, String body,
                            HttpExchange ex, String[] seg) throws IOException {
        if (seg.length < 4) {
            respond(ex, 404, "{}");
            return;
        }
        String key = seg[3];
        if (seg.length == 4) {
            switch (method) {
                case "GET" -> {
                    Map<String, String> h = hashes.getOrDefault(key, Map.of());
                    respond(ex, 200, "{\"fields\":" + mapper.writeValueAsString(h) + "}");
                }
                case "PUT" -> {
                    JsonNode node = mapper.readTree(body);
                    Map<String, String> fields = new HashMap<>();
                    node.get("fields").fields().forEachRemaining(e ->
                            fields.put(e.getKey(), e.getValue().asText()));
                    hashes.computeIfAbsent(key, k -> new ConcurrentHashMap<>()).putAll(fields);
                    respond(ex, 200, "{}");
                }
                default -> respond(ex, 405, "{}");
            }
            return;
        }
        if (seg.length == 5) {
            String field = seg[4];
            switch (method) {
                case "GET" -> {
                    Map<String, String> h = hashes.getOrDefault(key, Map.of());
                    String v = h.get(field);
                    respond(ex, v == null ? 404 : 200,
                            v == null ? "{}" : "{\"value\":" + mapper.writeValueAsString(v) + "}");
                }
                case "PUT" -> {
                    JsonNode node = mapper.readTree(body);
                    String value = node.get("value").asText();
                    hashes.computeIfAbsent(key, k -> new ConcurrentHashMap<>()).put(field, value);
                    respond(ex, 200, "{}");
                }
                case "DELETE" -> {
                    Map<String, String> h = hashes.get(key);
                    if (h != null) {
                        h.remove(field);
                    }
                    respond(ex, 200, "{}");
                }
                default -> respond(ex, 405, "{}");
            }
            return;
        }
        if (seg.length == 6 && "incr".equals(seg[5]) && "POST".equals(method)) {
            String field = seg[4];
            long delta = parseDelta(body);
            Map<String, String> h = hashes.computeIfAbsent(key, k -> new ConcurrentHashMap<>());
            long base = 0;
            try {
                base = Long.parseLong(h.getOrDefault(field, "0"));
            } catch (NumberFormatException ignored) {
            }
            long next = base + delta;
            h.put(field, String.valueOf(next));
            respond(ex, 200, "{\"value\":" + next + "}");
            return;
        }
        respond(ex, 404, "{}");
    }

    private void handleCounter(String method, String path, String body,
                               HttpExchange ex, String[] seg) throws IOException {
        if (seg.length == 5 && "incr".equals(seg[4]) && "POST".equals(method)) {
            String key = seg[3];
            long delta = parseDelta(body);
            long next = counters.merge(key, delta, Long::sum);
            respond(ex, 200, "{\"value\":" + next + "}");
            return;
        }
        respond(ex, 404, "{}");
    }

    private long parseDelta(String body) {
        if (body == null || body.isBlank()) {
            return 1L;
        }
        try {
            JsonNode node = mapper.readTree(body);
            JsonNode d = node.get("delta");
            return d == null || !d.canConvertToLong() ? 1L : d.asLong();
        } catch (Exception e) {
            return 1L;
        }
    }

    private String extractParam(String query, String name) {
        if (query == null) {
            return null;
        }
        for (String part : query.split("&")) {
            int idx = part.indexOf('=');
            if (idx > 0 && part.substring(0, idx).equals(name)) {
                return part.substring(idx + 1);
            }
        }
        return null;
    }

    private void respond(HttpExchange ex, int status, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().set("Content-Type", "application/json");
        ex.sendResponseHeaders(status, bytes.length);
        try (OutputStream os = ex.getResponseBody()) {
            os.write(bytes);
        }
    }
}

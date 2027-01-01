package com.elr.coordinator.web;

import com.elr.coordinator.store.CoordinatorStore;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

import java.util.List;
import java.util.Map;
import java.util.Optional;

@RestController
@RequestMapping("/api")
public class CoordinatorController {

    private final CoordinatorStore store;
    private final ObjectMapper objectMapper;

    public CoordinatorController(CoordinatorStore store, ObjectMapper objectMapper) {
        this.store = store;
        this.objectMapper = objectMapper;
    }

    // ===================== KV =====================

    @GetMapping("/kv/{key}")
    public ResponseEntity<KvResponse> kvGet(@PathVariable String key) {
        Optional<String> value = store.get(key);
        return value.map(v -> ResponseEntity.ok(new KvResponse(v)))
                .orElse(ResponseEntity.notFound().build());
    }

    @PutMapping("/kv/{key}")
    public ResponseEntity<Void> kvPut(@PathVariable String key,
                                      @RequestBody KvPutRequest request) {
        if (request == null || request.value() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "value 不能为空");
        }
        store.set(key, request.value(), request.ttlSeconds());
        return ResponseEntity.ok().build();
    }

    @DeleteMapping("/kv/{key}")
    public ResponseEntity<Void> kvDelete(@PathVariable String key) {
        store.delete(key);
        return ResponseEntity.ok().build();
    }

    @RequestMapping(value = "/kv/{key}", method = RequestMethod.HEAD)
    public ResponseEntity<Void> kvHead(@PathVariable String key) {
        return store.exists(key) ? ResponseEntity.ok().build()
                : ResponseEntity.notFound().build();
    }

    @GetMapping("/kv")
    public KeysResponse kvKeys(@RequestParam(required = false) String prefix) {
        return new KeysResponse(store.keys(prefix));
    }

    // ===================== Hash =====================

    @GetMapping("/hash/{key}")
    public HashResponse hashGetAll(@PathVariable String key) {
        return new HashResponse(store.hashAll(key));
    }

    @GetMapping("/hash/{key}/{field}")
    public ResponseEntity<HashFieldResponse> hashGet(@PathVariable String key,
                                                     @PathVariable String field) {
        Optional<String> value = store.hashGet(key, field);
        return value.map(v -> ResponseEntity.ok(new HashFieldResponse(v)))
                .orElse(ResponseEntity.notFound().build());
    }

    @PutMapping("/hash/{key}")
    public ResponseEntity<Void> hashPutAll(@PathVariable String key,
                                           @RequestBody HashPutRequest request) {
        if (request == null || request.fields() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "fields 不能为空");
        }
        store.hashPutAll(key, request.fields());
        return ResponseEntity.ok().build();
    }

    @PutMapping("/hash/{key}/{field}")
    public ResponseEntity<Void> hashPut(@PathVariable String key,
                                        @PathVariable String field,
                                        @RequestBody HashFieldRequest request) {
        if (request == null || request.value() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "value 不能为空");
        }
        store.hashPut(key, field, request.value());
        return ResponseEntity.ok().build();
    }

    @DeleteMapping("/hash/{key}/{field}")
    public ResponseEntity<Void> hashDeleteField(@PathVariable String key,
                                                @PathVariable String field) {
        store.hashDelete(key, field);
        return ResponseEntity.ok().build();
    }

    @DeleteMapping("/hash/{key}")
    public ResponseEntity<Void> hashDeleteAll(@PathVariable String key) {
        store.hashDeleteAll(key);
        return ResponseEntity.ok().build();
    }

    @PostMapping("/hash/{key}/{field}/incr")
    public CounterResponse hashIncr(@PathVariable String key,
                                    @PathVariable String field,
                                    @RequestBody(required = false) String body) {
        return new CounterResponse(store.hashIncr(key, field, parseDelta(body)));
    }

    // ===================== Counter =====================

    @PostMapping("/counter/{key}/incr")
    public CounterResponse counterIncr(@PathVariable String key,
                                       @RequestBody(required = false) String body) {
        return new CounterResponse(store.incr(key, parseDelta(body)));
    }

    /**
     * 解析递增步长。
     *
     * <p>刻意用 String 接收原始请求体：{@code StringHttpMessageConverter} 支持所有媒体类型，
     * 因此即使客户端不发送 {@code Content-Type}（或发成表单类型）也不会返回 415；
     * 请求体缺失时默认步长为 1。</p>
     */
    private long parseDelta(String body) {
        if (body == null || body.isBlank()) {
            return 1L;
        }
        try {
            JsonNode delta = objectMapper.readTree(body).get("delta");
            return delta == null || !delta.canConvertToLong() ? 1L : delta.asLong();
        } catch (Exception e) {
            return 1L;
        }
    }

    // ===================== Ops =====================

    @GetMapping("/health")
    public Map<String, String> health() {
        return Map.of("status", "UP", "service", "elr-coordinator");
    }

    @GetMapping("/stats")
    public StatsResponse stats() {
        return new StatsResponse(
                store.kvSize(),
                store.hashSize(),
                store.hashFieldCount(),
                store.counterSize());
    }

    // ===================== DTOs =====================

    public record KvPutRequest(String value, long ttlSeconds) {
    }

    public record KvResponse(String value) {
    }

    public record KeysResponse(List<String> keys) {
    }

    public record HashPutRequest(Map<String, String> fields) {
    }

    public record HashFieldRequest(String value) {
    }

    public record HashResponse(Map<String, String> fields) {
    }

    public record HashFieldResponse(String value) {
    }

    public record CounterResponse(long value) {
    }

    public record StatsResponse(int kvEntries, int hashEntries, int hashFields, int counters) {
    }
}

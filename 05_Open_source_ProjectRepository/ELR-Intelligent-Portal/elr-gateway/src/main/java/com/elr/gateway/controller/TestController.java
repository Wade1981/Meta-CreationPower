package com.elr.gateway.controller;

import com.elr.gateway.utils.SensitiveDataMasker;
import lombok.extern.slf4j.Slf4j;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;
import java.util.HashMap;
import java.util.Map;

/**
 * 测试控制器
 * 用于测试调用对象通过网关路由到微服务API的功能
 */
@RestController
@Slf4j
@RequestMapping({"/", "/elr-gateway-test/", "/elr-gateway-service/"})
public class TestController {
    
    /**
     * 根路径测试
     */
    @RequestMapping(value = "/test/ping", method = {RequestMethod.GET, RequestMethod.HEAD})
    public ResponseEntity<Map<String, Object>> rootPing() {
        log.info("收到测试请求：/test/ping");
        
        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "Root test API is working");
        response.put("data", "Hello from root test API");
        response.put("timestamp", System.currentTimeMillis());
        
        return ResponseEntity.ok(response);
    }
    
    /**
     * API路径测试
     */
    @RequestMapping(value = "/api/test/ping", method = {RequestMethod.GET, RequestMethod.HEAD})
    public ResponseEntity<Map<String, Object>> apiPing() {
        log.info("收到测试请求：/api/test/ping");
        
        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "API test is working");
        response.put("data", "Hello from API test");
        response.put("timestamp", System.currentTimeMillis());
        
        return ResponseEntity.ok(response);
    }
    
    /**
     * 测试接口
     * 用于验证调用对象是否能通过网关路由到微服务API
     */
    @RequestMapping(value = "/ping", method = {RequestMethod.GET, RequestMethod.HEAD})
    public ResponseEntity<Map<String, Object>> testPing() {
        log.info("收到测试请求：/ping");
        
        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "Test API is working");
        response.put("data", "Hello from Test API");
        response.put("timestamp", System.currentTimeMillis());
        
        return ResponseEntity.ok(response);
    }
    
    /**
     * 测试带参数的GET请求
     */
    @GetMapping("/echo")
    public ResponseEntity<Map<String, Object>> testEcho(
            @RequestParam(value = "message", defaultValue = "Hello") String message) {
        log.info("收到测试请求：/api/test/echo, message={}", message);
        
        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "Echo test successful");
        response.put("data", "Echo: " + message);
        response.put("timestamp", System.currentTimeMillis());
        
        return ResponseEntity.ok(response);
    }
    
    /**
     * 测试POST请求
     */
    @PostMapping("/post")
    public ResponseEntity<Map<String, Object>> testPost(
            @RequestBody Map<String, Object> request) {
        // 安全：请求体可能包含凭据，禁止打印内容，只记录字段名
        log.info("收到测试请求：/api/test/post, requestKeys={}",
                request == null ? "[]" : request.keySet());
        
        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "POST test successful");
        response.put("data", request);
        response.put("timestamp", System.currentTimeMillis());
        
        return ResponseEntity.ok(response);
    }
    
    /**
     * 测试认证信息
     */
    @GetMapping("/auth")
    public ResponseEntity<Map<String, Object>> testAuth(
            @RequestHeader(value = "Authorization", required = false) String authorization,
            @RequestHeader(value = "X-API-Key", required = false) String apiKey) {
        // 安全：Authorization / X-API-Key 属于凭据，只记录不可逆指纹
        log.info("收到测试请求：/api/test/auth, Authorization={}, X-API-Key={}",
                SensitiveDataMasker.fingerprint(authorization),
                SensitiveDataMasker.fingerprint(apiKey));
        
        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "Auth test successful");
        response.put("data", Map.of(
            "hasAuthorization", authorization != null,
            "hasApiKey", apiKey != null,
            "timestamp", System.currentTimeMillis()
        ));
        
        return ResponseEntity.ok(response);
    }
    
    /**
     * 公开测试接口
     * 用于测试公开路由，不需要认证
     */
    @RequestMapping(value = "/api/test/public/ping", method = {RequestMethod.GET, RequestMethod.HEAD})
    public ResponseEntity<Map<String, Object>> publicPing() {
        log.info("收到测试请求：/api/test/public/ping");
        
        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "Public test API is working");
        response.put("data", "Hello from public test API");
        response.put("timestamp", System.currentTimeMillis());
        response.put("authRequired", false);
        
        return ResponseEntity.ok(response);
    }
    
    /**
     * 认证测试接口
     * 用于测试需要认证的路由
     */
    @RequestMapping(value = "/api/test/protected/ping", method = {RequestMethod.GET, RequestMethod.HEAD})
    public ResponseEntity<Map<String, Object>> protectedPing() {
        log.info("收到测试请求：/api/test/protected/ping");
        
        Map<String, Object> response = new HashMap<>();
        response.put("success", true);
        response.put("message", "Protected test API is working");
        response.put("data", "Hello from protected test API");
        response.put("timestamp", System.currentTimeMillis());
        response.put("authRequired", true);
        
        return ResponseEntity.ok(response);
    }
}

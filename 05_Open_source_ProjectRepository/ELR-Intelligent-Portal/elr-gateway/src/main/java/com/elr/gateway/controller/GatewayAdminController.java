package com.elr.gateway.controller;

import com.elr.gateway.entity.ServiceInstance;
import com.elr.gateway.service.DynamicRouteService;
import com.elr.gateway.service.ServiceRegistry;
import com.elr.gateway.utils.ServiceManagerUtil;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;
import reactor.core.publisher.Mono;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;

/**
 * 网关路由管理控制器
 * 提供路由的手动刷新和管理接口
 */
@RestController
@RequestMapping("/gateway/admin")
@RequiredArgsConstructor
public class GatewayAdminController {

    private final DynamicRouteService dynamicRouteService;
    private final ServiceRegistry serviceRegistry;

    /**
     * 手动刷新所有路由
     */
    @PostMapping("/routes/refresh")
    public Mono<Map<String, Object>> refreshRoutes() {
        long startTime = System.currentTimeMillis();
        dynamicRouteService.refreshRoutes();
        long duration = System.currentTimeMillis() - startTime;

        Map<String, Object> result = new HashMap<>();
        result.put("success", true);
        result.put("message", "路由刷新成功");
        result.put("routeCount", dynamicRouteService.getRouteCount());
        result.put("duration", duration + "ms");
        return Mono.just(result);
    }

    /**
     * 获取当前路由状态
     */
    @GetMapping("/routes/status")
    public Mono<Map<String, Object>> getRouteStatus() {
        Map<String, Object> result = new HashMap<>();
        result.put("routeCount", dynamicRouteService.getRouteCount());
        result.put("refreshInterval", dynamicRouteService.getRefreshInterval());
        result.put("status", "RUNNING");
        return Mono.just(result);
    }

    /**
     * 健康检查
     */
    @GetMapping("/health")
    public Mono<Map<String, Object>> health() {
        Map<String, Object> result = new HashMap<>();
        result.put("status", "UP");
        result.put("service", "elr-gateway");
        result.put("routeCount", dynamicRouteService.getRouteCount());
        return Mono.just(result);
    }
    
    /**
     * 管理员添加微服务
     */
    @PostMapping(value = "/services/add", consumes = MediaType.APPLICATION_JSON_VALUE, produces = MediaType.APPLICATION_JSON_VALUE)
    public Mono<Map<String, Object>> addService(@RequestBody Map<String, Object> request) {
        try {
            // 获取管理员输入的服务ID前缀
            String adminInput = (String) request.get("serviceId");
            if (adminInput == null || adminInput.isEmpty()) {
                Map<String, Object> error = new HashMap<>();
                error.put("success", false);
                error.put("message", "微服务ID输入不能为空");
                return Mono.just(error);
            }
            
            // 生成完整的微服务ID
            String serviceId = ServiceManagerUtil.generateServiceId(adminInput);
            
            // 创建服务实例
            ServiceInstance instance = new ServiceInstance();
            instance.setServiceId(serviceId);
            instance.setServiceName((String) request.get("serviceName"));
            instance.setIp((String) request.get("ip"));
            instance.setPort((Integer) request.get("port"));
            instance.setHealthCheckUrl((String) request.get("healthCheckUrl"));
            instance.setMaxAccessCount((Integer) request.get("maxAccessCount"));
            instance.setConcurrency((Integer) request.get("concurrency"));
            instance.setLastHeartbeat(System.currentTimeMillis());
            instance.setHealthy(true);
            instance.setRegisterTime(System.currentTimeMillis());
            
            // 注册服务
            serviceRegistry.register(instance);
            
            // 生成加密的服务ID（给调用对象使用）
            String encryptedServiceId = ServiceManagerUtil.encryptServiceId(serviceId);
            
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "微服务添加成功");
            result.put("serviceId", serviceId);
            result.put("encryptedServiceId", encryptedServiceId);
            result.put("serviceName", instance.getServiceName());
            return Mono.just(result);
        } catch (Exception e) {
            Map<String, Object> error = new HashMap<>();
            error.put("success", false);
            error.put("message", "添加微服务失败: " + e.getMessage());
            return Mono.just(error);
        }
    }
    
    /**
     * 根据服务名称查找微服务ID
     */
    @GetMapping("/services/find-by-name")
    public Mono<Map<String, Object>> findServicesByName(@RequestParam String serviceName) {
        try {
            // 这里应该从数据库或服务注册表中根据服务名称查找服务ID
            // 暂时返回模拟数据
            List<Map<String, String>> services = new ArrayList<>();
            services.add(Map.of("serviceId", "user-service-XG-20260422180000-0001", "serviceName", "用户服务"));
            services.add(Map.of("serviceId", "order-service-XG-20260422180100-0002", "serviceName", "订单服务"));
            services.add(Map.of("serviceId", "product-service-XG-20260422180200-0003", "serviceName", "产品服务"));
            
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("services", services);
            return Mono.just(result);
        } catch (Exception e) {
            Map<String, Object> error = new HashMap<>();
            error.put("success", false);
            error.put("message", "查找微服务失败: " + e.getMessage());
            return Mono.just(error);
        }
    }
    
    /**
     * 启动服务实例
     */
    @PostMapping("/services/{serviceId}/start")
    public Mono<Map<String, Object>> startService(@PathVariable String serviceId) {
        try {
            // 这里应该实现启动服务实例的逻辑
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "服务实例启动成功");
            result.put("serviceId", serviceId);
            return Mono.just(result);
        } catch (Exception e) {
            Map<String, Object> error = new HashMap<>();
            error.put("success", false);
            error.put("message", "启动服务实例失败: " + e.getMessage());
            return Mono.just(error);
        }
    }
    
    /**
     * 停止服务实例
     */
    @PostMapping("/services/{serviceId}/stop")
    public Mono<Map<String, Object>> stopService(@PathVariable String serviceId) {
        try {
            // 这里应该实现停止服务实例的逻辑
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "服务实例停止成功");
            result.put("serviceId", serviceId);
            return Mono.just(result);
        } catch (Exception e) {
            Map<String, Object> error = new HashMap<>();
            error.put("success", false);
            error.put("message", "停止服务实例失败: " + e.getMessage());
            return Mono.just(error);
        }
    }
    
    /**
     * 获取服务实例的访问最大数量和并发性配置
     */
    @GetMapping("/services/{serviceId}/config")
    public Mono<Map<String, Object>> getServiceConfig(@PathVariable String serviceId) {
        try {
            Map<String, Object> config = new HashMap<>();
            config.put("maxAccessCount", 1000);
            config.put("concurrency", 100);
            
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("config", config);
            result.put("serviceId", serviceId);
            return Mono.just(result);
        } catch (Exception e) {
            Map<String, Object> error = new HashMap<>();
            error.put("success", false);
            error.put("message", "获取服务配置失败: " + e.getMessage());
            return Mono.just(error);
        }
    }
    
    /**
     * 更新服务实例的访问最大数量和并发性配置
     */
    @PutMapping("/services/{serviceId}/config")
    public Mono<Map<String, Object>> updateServiceConfig(@PathVariable String serviceId, @RequestBody Map<String, Object> request) {
        try {
            Integer maxAccessCount = (Integer) request.get("maxAccessCount");
            Integer concurrency = (Integer) request.get("concurrency");
            
            // 这里应该实现更新服务配置的逻辑
            Map<String, Object> result = new HashMap<>();
            result.put("success", true);
            result.put("message", "服务配置更新成功");
            result.put("serviceId", serviceId);
            result.put("config", request);
            return Mono.just(result);
        } catch (Exception e) {
            Map<String, Object> error = new HashMap<>();
            error.put("success", false);
            error.put("message", "更新服务配置失败: " + e.getMessage());
            return Mono.just(error);
        }
    }
    
    /**
     * 管理员删除微服务
     */
    @DeleteMapping("/services/remove")
    public Mono<Map<String, Object>> removeService(@RequestParam String serviceId, @RequestParam String serviceName) {
        // 检查是否可以删除
        if (!serviceRegistry.canDeleteService(serviceId)) {
            Map<String, Object> error = new HashMap<>();
            error.put("success", false);
            error.put("message", "微服务删除失败：该服务还有注册的实例或不允许删除");
            return Mono.just(error);
        }
        
        serviceRegistry.unregister(serviceId, serviceName);
        
        Map<String, Object> result = new HashMap<>();
        result.put("success", true);
        result.put("message", "微服务删除成功");
        return Mono.just(result);
    }
    
    /**
     * 获取所有微服务
     */
    @GetMapping("/services")
    public Mono<ResponseEntity<Map<String, Object>>> getServices() {
        Map<String, Object> result = new HashMap<>();
        try {
            // 过滤掉隐藏性服务（gateway-admin-service）
            List<String> serviceIds = serviceRegistry.getServiceNames().stream()
                    .filter(serviceId -> !serviceId.contains("gateway-admin-service"))
                    .collect(Collectors.toList());
            
            // 构建详细的服务信息列表
            List<Map<String, Object>> services = new ArrayList<>();
            for (String serviceId : serviceIds) {
                List<?> instances = serviceRegistry.getInstances(serviceId);
                if (!instances.isEmpty()) {
                    Map<String, Object> service = new HashMap<>();
                    
                    // 从实例中获取服务信息
                    if (!instances.isEmpty() && instances.get(0) instanceof ServiceInstance) {
                        ServiceInstance instance = (ServiceInstance) instances.get(0);
                        service.put("id", instance.getServiceId());
                        service.put("name", instance.getServiceName());
                        service.put("description", "微服务: " + instance.getServiceName());
                        service.put("address", instance.getIp());
                        service.put("port", instance.getPort());
                        service.put("gateway", "lb://" + instance.getServiceName());
                        service.put("clientsCount", 0); // 暂时硬编码，实际应该从数据库获取
                        service.put("protocol", "HTTP"); // 暂时硬编码，实际应该从数据库获取
                    } else {
                        // 如果实例为空或类型转换失败，使用服务ID构建服务信息
                        service.put("id", serviceId);
                        service.put("name", serviceId);
                        service.put("description", "微服务: " + serviceId);
                        service.put("address", "localhost");
                        service.put("port", 8080);
                        service.put("gateway", "lb://" + serviceId);
                        service.put("clientsCount", 0);
                        service.put("protocol", "HTTP");
                    }
                    services.add(service);
                }
            }
            
            result.put("success", true);
            result.put("services", services);
        } catch (Exception e) {
            e.printStackTrace();
            result.put("success", false);
            result.put("message", "获取服务列表失败: " + e.getMessage());
        }
        
        // 显式设置Content-Type为UTF-8
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON_UTF8);
        return Mono.just(ResponseEntity.ok().headers(headers).body(result));
    }
    
    /**
     * 获取微服务实例
     */
    @GetMapping("/services/{serviceId}/instances")
    public Mono<Map<String, Object>> getServiceInstances(@PathVariable String serviceId) {
        // 不允许访问隐藏性服务的实例
        if (serviceId.contains("gateway-admin-service")) {
            Map<String, Object> error = new HashMap<>();
            error.put("success", false);
            error.put("message", "无权访问该服务的实例");
            return Mono.just(error);
        }
        
        Map<String, Object> result = new HashMap<>();
        result.put("success", true);
        result.put("instances", serviceRegistry.getInstances(serviceId));
        return Mono.just(result);
    }
}

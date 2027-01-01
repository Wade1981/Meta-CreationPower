package com.elr.gateway.controller;

import com.elr.gateway.config.NacosDetector;
import com.elr.gateway.entity.ClientInstance;
import com.elr.gateway.entity.RegistryConfig;
import com.elr.gateway.entity.ServiceInstance;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.service.RegistryFactory;
import com.elr.gateway.service.ServiceRegistry;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

@RestController
@RequestMapping({"/api/register", "/admin/api/register"})
public class RegistryController {

    private final RegistryFactory registryFactory;
    private final NacosDetector nacosDetector;
    private final ConcurrentHashMap<String, ClientInstance> clientMap = new ConcurrentHashMap<>();
    private RegistryConfig registryConfig = new RegistryConfig();

    @Autowired
    public RegistryController(RegistryFactory registryFactory, NacosDetector nacosDetector) {
        this.registryFactory = registryFactory;
        this.nacosDetector = nacosDetector;
        // 初始化默认配置
        registryConfig.setId("1");
        registryConfig.setRegistryType("LIGHTWEIGHT");
        registryConfig.setEnabled(true);
    }

    // 服务注册端点
    @PostMapping("/service")
    public ResponseEntity<Map<String, Object>> registerService(@RequestBody ServiceInstance instance) {
        ServiceRegistry registry = registryFactory.getServiceRegistry();
        registry.register(instance);

        // 同时更新数据库中的服务信息
        updateServiceInDatabase(instance, "REGISTERED");

        return ResponseEntity.ok(Map.of(
            "success", true,
            "message", "服务注册成功",
            "data", Map.of(
                "serviceId", instance.getServiceId(),
                "serviceName", instance.getServiceName(),
                "registerTime", System.currentTimeMillis()
            )
        ));
    }

    // 服务注销端点
    @DeleteMapping("/service/{serviceId}")
    public ResponseEntity<Map<String, Object>> unregisterService(@PathVariable String serviceId, @RequestParam String serviceName) {
        ServiceRegistry registry = registryFactory.getServiceRegistry();
        registry.unregister(serviceId, serviceName);

        // 同时更新数据库中的服务状态
        updateServiceStatusInDatabase(serviceId, "UNREGISTERED");

        return ResponseEntity.ok(Map.of(
            "success", true,
            "message", "服务注销成功"
        ));
    }

    private void updateServiceInDatabase(ServiceInstance instance, String status) {
        try {
            String checkSql = "SELECT COUNT(*) FROM gateway_services WHERE service_id = ?";
            boolean exists;
            try (var rs = DatabaseManager.executeQuery(checkSql, instance.getServiceId())) {
                exists = rs.next() && rs.getInt(1) > 0;
            }

            if (exists) {
                String updateSql = "UPDATE gateway_services SET service_name = ?, service_desc = ?, service_url = ?, service_port = ?, status = ?, update_time = CURRENT_TIMESTAMP WHERE service_id = ?";
                DatabaseManager.executeUpdate(updateSql,
                        instance.getServiceName(),
                        "服务实例: " + instance.getServiceId(),
                        instance.getIp() + ":" + instance.getPort(),
                        instance.getPort(),
                        status,
                        instance.getServiceId());
            } else {
                String insertSql = "INSERT INTO gateway_services (service_id, service_name, service_desc, service_url, service_port, protocol, status, create_time, update_time) VALUES (?, ?, ?, ?, ?, 'HTTP', ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)";
                DatabaseManager.executeUpdate(insertSql,
                        instance.getServiceId(),
                        instance.getServiceName(),
                        "服务实例: " + instance.getServiceId(),
                        instance.getIp() + ":" + instance.getPort(),
                        instance.getPort(),
                        status);
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    private void updateServiceStatusInDatabase(String serviceId, String status) {
        try {
            String updateSql = "UPDATE gateway_services SET status = ?, update_time = CURRENT_TIMESTAMP WHERE service_id = ?";
            DatabaseManager.executeUpdate(updateSql, status, serviceId);
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    // 服务心跳端点
    @PostMapping("/heartbeat")
    public ResponseEntity<Map<String, Object>> heartbeat(@RequestBody Map<String, String> request) {
        String serviceId = request.get("serviceId");
        String serviceName = request.get("serviceName");

        ServiceRegistry registry = registryFactory.getServiceRegistry();
        registry.heartbeat(serviceId, serviceName);

        return ResponseEntity.ok(Map.of(
            "success", true,
            "message", "心跳成功",
            "data", Map.of(
                "serviceId", serviceId,
                "lastHeartbeat", System.currentTimeMillis()
            )
        ));
    }

    // 获取服务列表
    @GetMapping("/services")
    public ResponseEntity<Map<String, Object>> getServices() {
        ServiceRegistry registry = registryFactory.getServiceRegistry();
        // 过滤掉隐藏性服务（gateway-admin-service）
        java.util.List<String> services = registry.getServiceNames().stream()
                .filter(serviceName -> !"gateway-admin-service".equals(serviceName))
                .collect(java.util.stream.Collectors.toList());
        return ResponseEntity.ok(Map.of(
            "success", true,
            "data", Map.of(
                "services", services
            )
        ));
    }

    // 获取服务实例
    @GetMapping("/services/{serviceName}/instances")
    public ResponseEntity<Map<String, Object>> getServiceInstances(@PathVariable String serviceName) {
        // 不允许访问隐藏性服务的实例
        if ("gateway-admin-service".equals(serviceName)) {
            return ResponseEntity.ok(Map.of(
                "success", false,
                "message", "无权访问该服务的实例"
            ));
        }
        
        ServiceRegistry registry = registryFactory.getServiceRegistry();
        return ResponseEntity.ok(Map.of(
            "success", true,
            "data", Map.of(
                "instances", registry.getInstances(serviceName)
            )
        ));
    }

    // 调用对象注册端点
    @PostMapping("/client")
    public ResponseEntity<Map<String, Object>> registerClient(@RequestBody ClientInstance client) {
        clientMap.put(client.getClientId(), client);

        return ResponseEntity.ok(Map.of(
            "success", true,
            "message", "调用对象注册成功",
            "data", Map.of(
                "clientId", client.getClientId(),
                "clientName", client.getClientName(),
                "registerTime", System.currentTimeMillis()
            )
        ));
    }

    // 获取调用对象列表
    @GetMapping("/clients")
    public ResponseEntity<Map<String, Object>> getClients() {
        return ResponseEntity.ok(Map.of(
            "success", true,
            "data", Map.of(
                "clients", new ArrayList<>(clientMap.values())
            )
        ));
    }

    // 获取单个调用对象
    @GetMapping("/clients/{clientId}")
    public ResponseEntity<Map<String, Object>> getClient(@PathVariable String clientId) {
        ClientInstance client = clientMap.get(clientId);
        if (client == null) {
            return ResponseEntity.ok(Map.of(
                "success", false,
                "message", "调用对象不存在"
            ));
        }
        return ResponseEntity.ok(Map.of(
            "success", true,
            "data", client
        ));
    }

    // 删除调用对象
    @DeleteMapping("/clients/{clientId}")
    public ResponseEntity<Map<String, Object>> deleteClient(@PathVariable String clientId) {
        clientMap.remove(clientId);
        return ResponseEntity.ok(Map.of(
            "success", true,
            "message", "调用对象删除成功"
        ));
    }

    // Nacos状态检测
    @GetMapping("/nacos-status")
    public ResponseEntity<Map<String, Object>> getNacosStatus() {
        boolean available = false;
        String url = null;
        if (nacosDetector != null) {
            available = nacosDetector.isNacosAvailable();
            url = nacosDetector.getNacosUrl();
        }
        // 使用 HashMap 避免 Map.of() 不允许 null 值的问题
        Map<String, Object> response = new java.util.HashMap<>();
        response.put("success", true);
        response.put("available", available);
        response.put("url", url);
        return ResponseEntity.ok(response);
    }

    // 获取服务注册配置
    @GetMapping("/config")
    public ResponseEntity<Map<String, Object>> getRegistryConfig() {
        return ResponseEntity.ok(Map.of(
            "success", true,
            "config", registryConfig
        ));
    }

    // 保存服务注册配置
    @PostMapping("/config")
    public ResponseEntity<Map<String, Object>> saveRegistryConfig(@RequestBody Map<String, Object> config) {
        String registryType = (String) config.get("registryType");
        String nacosUrl = (String) config.get("nacosUrl");

        registryConfig.setRegistryType(registryType);
        registryConfig.setNacosUrl(nacosUrl);

        // 切换服务注册方案
        registryFactory.switchRegistry(registryType, nacosUrl);

        return ResponseEntity.ok(Map.of(
            "success", true,
            "message", "配置保存成功"
        ));
    }
}
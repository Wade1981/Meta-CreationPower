package com.elr.gateway.controller;

import com.elr.gateway.entity.HttpdnsDomainConfig;
import com.elr.gateway.entity.HttpdnsServiceInstance;
import com.elr.gateway.service.HttpdnsService;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/gateway/httpdns")
@Slf4j
public class HttpdnsController {

    @Autowired
    private HttpdnsService httpdnsService;

    @GetMapping("/domains")
    public ResponseEntity<Map<String, Object>> getAllDomains() {
        Map<String, Object> result = new HashMap<>();
        try {
            List<HttpdnsDomainConfig> domains = httpdnsService.getAllDomainConfigs();
            result.put("success", true);
            result.put("data", domains);
            result.put("total", domains.size());
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("获取域名列表失败", e);
            result.put("success", false);
            result.put("message", "获取域名列表失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @GetMapping("/domains/{id}")
    public ResponseEntity<Map<String, Object>> getDomainById(@PathVariable Long id) {
        Map<String, Object> result = new HashMap<>();
        try {
            HttpdnsDomainConfig config = httpdnsService.getDomainConfigById(id);
            if (config == null) {
                result.put("success", false);
                result.put("message", "域名配置不存在");
                return ResponseEntity.ok(result);
            }
            result.put("success", true);
            result.put("data", config);
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("获取域名配置失败", e);
            result.put("success", false);
            result.put("message", "获取域名配置失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @GetMapping("/domains/domain/{domain}")
    public ResponseEntity<Map<String, Object>> getDomainByDomain(@PathVariable String domain) {
        Map<String, Object> result = new HashMap<>();
        try {
            HttpdnsDomainConfig config = httpdnsService.getDomainConfigByDomain(domain);
            if (config == null) {
                result.put("success", false);
                result.put("message", "域名配置不存在");
                return ResponseEntity.ok(result);
            }
            result.put("success", true);
            result.put("data", config);
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("获取域名配置失败", e);
            result.put("success", false);
            result.put("message", "获取域名配置失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @PostMapping("/domains")
    public ResponseEntity<Map<String, Object>> addDomain(@RequestBody HttpdnsDomainConfig config) {
        Map<String, Object> result = new HashMap<>();
        try {
            if (config.getDomain() == null || config.getDomain().isEmpty()) {
                result.put("success", false);
                result.put("message", "域名不能为空");
                return ResponseEntity.ok(result);
            }
            if (httpdnsService.getDomainConfigByDomain(config.getDomain()) != null) {
                result.put("success", false);
                result.put("message", "域名已存在");
                return ResponseEntity.ok(result);
            }
            boolean success = httpdnsService.addDomainConfig(config);
            result.put("success", success);
            result.put("message", success ? "域名配置添加成功" : "域名配置添加失败");
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("添加域名配置失败", e);
            result.put("success", false);
            result.put("message", "添加域名配置失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @PutMapping("/domains/{id}")
    public ResponseEntity<Map<String, Object>> updateDomain(@PathVariable Long id, @RequestBody HttpdnsDomainConfig config) {
        Map<String, Object> result = new HashMap<>();
        try {
            HttpdnsDomainConfig existing = httpdnsService.getDomainConfigById(id);
            if (existing == null) {
                result.put("success", false);
                result.put("message", "域名配置不存在");
                return ResponseEntity.ok(result);
            }
            config.setId(id);
            boolean success = httpdnsService.updateDomainConfig(config);
            result.put("success", success);
            result.put("message", success ? "域名配置更新成功" : "域名配置更新失败");
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("更新域名配置失败", e);
            result.put("success", false);
            result.put("message", "更新域名配置失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @DeleteMapping("/domains/{id}")
    public ResponseEntity<Map<String, Object>> deleteDomain(@PathVariable Long id) {
        Map<String, Object> result = new HashMap<>();
        try {
            HttpdnsDomainConfig existing = httpdnsService.getDomainConfigById(id);
            if (existing == null) {
                result.put("success", false);
                result.put("message", "域名配置不存在");
                return ResponseEntity.ok(result);
            }
            boolean success = httpdnsService.deleteDomainConfig(id, "admin");
            result.put("success", success);
            result.put("message", success ? "域名配置删除成功" : "域名配置删除失败");
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("删除域名配置失败", e);
            result.put("success", false);
            result.put("message", "删除域名配置失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @GetMapping("/instances")
    public ResponseEntity<Map<String, Object>> getAllInstances() {
        Map<String, Object> result = new HashMap<>();
        try {
            List<HttpdnsDomainConfig> domains = httpdnsService.getAllDomainConfigs();
            List<Map<String, Object>> allInstances = new java.util.ArrayList<>();
            for (HttpdnsDomainConfig domain : domains) {
                List<HttpdnsServiceInstance> instances = httpdnsService.getInstancesByDomainId(domain.getId());
                for (HttpdnsServiceInstance instance : instances) {
                    Map<String, Object> item = new HashMap<>();
                    item.put("domain", domain.getDomain());
                    item.put("instance", instance);
                    allInstances.add(item);
                }
            }
            result.put("success", true);
            result.put("data", allInstances);
            result.put("total", allInstances.size());
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("获取服务实例列表失败", e);
            result.put("success", false);
            result.put("message", "获取服务实例列表失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @GetMapping("/instances/domain/{domain}")
    public ResponseEntity<Map<String, Object>> getInstancesByDomain(@PathVariable String domain) {
        Map<String, Object> result = new HashMap<>();
        try {
            List<HttpdnsServiceInstance> instances = httpdnsService.getInstancesByDomain(domain);
            result.put("success", true);
            result.put("data", instances);
            result.put("total", instances.size());
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("获取服务实例列表失败", e);
            result.put("success", false);
            result.put("message", "获取服务实例列表失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @GetMapping("/instances/{id}")
    public ResponseEntity<Map<String, Object>> getInstanceById(@PathVariable Long id) {
        Map<String, Object> result = new HashMap<>();
        try {
            HttpdnsServiceInstance instance = httpdnsService.getInstanceById(id);
            if (instance == null) {
                result.put("success", false);
                result.put("message", "服务实例不存在");
                return ResponseEntity.ok(result);
            }
            result.put("success", true);
            result.put("data", instance);
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("获取服务实例失败", e);
            result.put("success", false);
            result.put("message", "获取服务实例失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @PostMapping("/instances")
    public ResponseEntity<Map<String, Object>> addInstance(@RequestBody Map<String, Object> request) {
        Map<String, Object> result = new HashMap<>();
        try {
            String domain = (String) request.get("domain");
            if (domain == null || domain.isEmpty()) {
                result.put("success", false);
                result.put("message", "域名不能为空");
                return ResponseEntity.ok(result);
            }

            HttpdnsDomainConfig domainConfig = httpdnsService.getDomainConfigByDomain(domain);
            if (domainConfig == null) {
                result.put("success", false);
                result.put("message", "域名配置不存在");
                return ResponseEntity.ok(result);
            }

            HttpdnsServiceInstance instance = new HttpdnsServiceInstance();
            instance.setDomainId(domainConfig.getId());
            instance.setServiceName(domainConfig.getServiceName());
            instance.setInstanceId((String) request.get("instanceId"));
            instance.setIp((String) request.get("ip"));
            instance.setPort((Integer) request.get("port"));

            Object weightObj = request.get("weight");
            if (weightObj instanceof Integer) {
                instance.setWeight((Integer) weightObj);
            } else {
                instance.setWeight(100);
            }

            Object statusObj = request.get("status");
            if (statusObj instanceof String) {
                instance.setStatus((String) statusObj);
            } else {
                instance.setStatus("HEALTHY");
            }

            Object metadataObj = request.get("metadata");
            if (metadataObj instanceof String) {
                instance.setMetadata((String) metadataObj);
            }

            boolean success = httpdnsService.addServiceInstance(instance);
            result.put("success", success);
            result.put("message", success ? "服务实例添加成功" : "服务实例添加失败");
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("添加服务实例失败", e);
            result.put("success", false);
            result.put("message", "添加服务实例失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @PutMapping("/instances/{instanceId}")
    public ResponseEntity<Map<String, Object>> updateInstance(@PathVariable String instanceId, @RequestBody HttpdnsServiceInstance instance) {
        Map<String, Object> result = new HashMap<>();
        try {
            HttpdnsServiceInstance existing = httpdnsService.getInstanceByInstanceId(instanceId);
            if (existing == null) {
                result.put("success", false);
                result.put("message", "服务实例不存在");
                return ResponseEntity.ok(result);
            }
            instance.setInstanceId(instanceId);
            boolean success = httpdnsService.updateServiceInstance(instance);
            result.put("success", success);
            result.put("message", success ? "服务实例更新成功" : "服务实例更新失败");
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("更新服务实例失败", e);
            result.put("success", false);
            result.put("message", "更新服务实例失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @PutMapping("/instances/{instanceId}/health")
    public ResponseEntity<Map<String, Object>> updateInstanceHealth(@PathVariable String instanceId, @RequestBody Map<String, Object> request) {
        Map<String, Object> result = new HashMap<>();
        try {
            String status = (String) request.get("status");
            Integer responseCode = (Integer) request.get("responseCode");

            HttpdnsServiceInstance existing = httpdnsService.getInstanceByInstanceId(instanceId);
            if (existing == null) {
                result.put("success", false);
                result.put("message", "服务实例不存在");
                return ResponseEntity.ok(result);
            }

            boolean success = httpdnsService.updateInstanceHealth(instanceId, status, responseCode);
            result.put("success", success);
            result.put("message", success ? "健康状态更新成功" : "健康状态更新失败");
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("更新服务实例健康状态失败", e);
            result.put("success", false);
            result.put("message", "更新健康状态失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @DeleteMapping("/instances/{instanceId}")
    public ResponseEntity<Map<String, Object>> deleteInstance(@PathVariable String instanceId) {
        Map<String, Object> result = new HashMap<>();
        try {
            HttpdnsServiceInstance existing = httpdnsService.getInstanceByInstanceId(instanceId);
            if (existing == null) {
                result.put("success", false);
                result.put("message", "服务实例不存在");
                return ResponseEntity.ok(result);
            }
            boolean success = httpdnsService.deleteServiceInstance(instanceId);
            result.put("success", success);
            result.put("message", success ? "服务实例删除成功" : "服务实例删除失败");
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("删除服务实例失败", e);
            result.put("success", false);
            result.put("message", "删除服务实例失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }

    @GetMapping("/resolve/{domain}")
    public ResponseEntity<Map<String, Object>> resolveDomain(@PathVariable String domain) {
        Map<String, Object> result = new HashMap<>();
        try {
            String resolved = httpdnsService.resolveDomain(domain);
            if (resolved == null) {
                result.put("success", false);
                result.put("message", "域名解析失败或没有可用实例");
                return ResponseEntity.ok(result);
            }
            result.put("success", true);
            result.put("domain", domain);
            result.put("resolved", resolved);
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            log.error("域名解析失败", e);
            result.put("success", false);
            result.put("message", "域名解析失败: " + e.getMessage());
            return ResponseEntity.internalServerError().body(result);
        }
    }
}
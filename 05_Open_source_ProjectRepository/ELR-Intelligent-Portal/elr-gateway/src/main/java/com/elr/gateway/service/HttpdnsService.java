package com.elr.gateway.service;

import com.elr.gateway.entity.HttpdnsDomainConfig;
import com.elr.gateway.entity.HttpdnsServiceInstance;
import com.elr.gateway.persistence.DatabaseManager;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;

@Service
public class HttpdnsService {

    private static final Logger log = LoggerFactory.getLogger(HttpdnsService.class);
    private static final DateTimeFormatter SQLITE_DATETIME_FORMAT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

    public List<HttpdnsDomainConfig> getAllDomainConfigs() {
        List<HttpdnsDomainConfig> configs = new ArrayList<>();
        try {
            String sql = "SELECT * FROM httpdns_domain_config WHERE deleted = 0 ORDER BY created_at DESC";
            ResultSet rs = DatabaseManager.executeQuery(sql);
            while (rs.next()) {
                configs.add(extractDomainConfig(rs));
            }
        } catch (SQLException e) {
            log.error("查询域名配置失败: {}", e.getMessage());
        }
        return configs;
    }

    public HttpdnsDomainConfig getDomainConfigByDomain(String domain) {
        try {
            String sql = "SELECT * FROM httpdns_domain_config WHERE domain = ? AND deleted = 0";
            ResultSet rs = DatabaseManager.executeQuery(sql, domain);
            if (rs.next()) {
                return extractDomainConfig(rs);
            }
        } catch (SQLException e) {
            log.error("查询域名配置失败: {}", e.getMessage());
        }
        return null;
    }

    public HttpdnsDomainConfig getDomainConfigById(Long id) {
        try {
            String sql = "SELECT * FROM httpdns_domain_config WHERE id = ? AND deleted = 0";
            ResultSet rs = DatabaseManager.executeQuery(sql, id);
            if (rs.next()) {
                return extractDomainConfig(rs);
            }
        } catch (SQLException e) {
            log.error("查询域名配置失败: {}", e.getMessage());
        }
        return null;
    }

    public List<HttpdnsDomainConfig> getDomainConfigsByServiceId(String serviceId) {
        List<HttpdnsDomainConfig> configs = new ArrayList<>();
        try {
            String sql = "SELECT * FROM httpdns_domain_config WHERE service_id = ? AND deleted = 0 ORDER BY created_at DESC";
            ResultSet rs = DatabaseManager.executeQuery(sql, serviceId);
            while (rs.next()) {
                configs.add(extractDomainConfig(rs));
            }
        } catch (SQLException e) {
            log.error("查询域名配置失败: {}", e.getMessage());
        }
        return configs;
    }

    public boolean addDomainConfig(HttpdnsDomainConfig config) {
        try {
            String sql = "INSERT INTO httpdns_domain_config " +
                "(domain, service_name, service_id, route_pattern, health_check_url, health_check_interval, " +
                "dns_servers, ttl, load_balance_strategy, status, created_by, updated_by, deleted) " +
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)";
            int rows = DatabaseManager.executeUpdate(sql,
                    config.getDomain(),
                    config.getServiceName(),
                    config.getServiceId(),
                    config.getRoutePattern(),
                    config.getHealthCheckUrl(),
                    config.getHealthCheckInterval() != null ? config.getHealthCheckInterval() : 30,
                    config.getDnsServers(),
                    config.getTtl() != null ? config.getTtl() : 300,
                    config.getLoadBalanceStrategy() != null ? config.getLoadBalanceStrategy() : "ROUND_ROBIN",
                    config.getStatus() != null ? config.getStatus() : 1,
                    config.getCreatedBy(),
                    config.getUpdatedBy());
            return rows > 0;
        } catch (SQLException e) {
            log.error("添加域名配置失败: {}", e.getMessage());
            return false;
        }
    }

    public boolean updateDomainConfig(HttpdnsDomainConfig config) {
        try {
            String sql = "UPDATE httpdns_domain_config SET " +
                "domain = ?, service_name = ?, service_id = ?, route_pattern = ?, health_check_url = ?, " +
                "health_check_interval = ?, dns_servers = ?, ttl = ?, load_balance_strategy = ?, status = ?, " +
                "updated_by = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND deleted = 0";
            int rows = DatabaseManager.executeUpdate(sql,
                    config.getDomain(),
                    config.getServiceName(),
                    config.getServiceId(),
                    config.getRoutePattern(),
                    config.getHealthCheckUrl(),
                    config.getHealthCheckInterval(),
                    config.getDnsServers(),
                    config.getTtl(),
                    config.getLoadBalanceStrategy(),
                    config.getStatus(),
                    config.getUpdatedBy(),
                    config.getId());
            return rows > 0;
        } catch (SQLException e) {
            log.error("更新域名配置失败: {}", e.getMessage());
            return false;
        }
    }

    public boolean deleteDomainConfig(Long id, String updatedBy) {
        try {
            String sql = "UPDATE httpdns_domain_config SET deleted = 1, updated_by = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?";
            int rows = DatabaseManager.executeUpdate(sql, updatedBy, id);
            return rows > 0;
        } catch (SQLException e) {
            log.error("删除域名配置失败: {}", e.getMessage());
            return false;
        }
    }

    public List<HttpdnsServiceInstance> getInstancesByDomainId(Long domainId) {
        List<HttpdnsServiceInstance> instances = new ArrayList<>();
        try {
            String sql = "SELECT * FROM httpdns_service_instance WHERE domain_id = ? ORDER BY created_at DESC";
            ResultSet rs = DatabaseManager.executeQuery(sql, domainId);
            while (rs.next()) {
                instances.add(extractServiceInstance(rs));
            }
        } catch (SQLException e) {
            log.error("查询服务实例失败: {}", e.getMessage());
        }
        return instances;
    }

    public List<HttpdnsServiceInstance> getInstancesByDomain(String domain) {
        HttpdnsDomainConfig config = getDomainConfigByDomain(domain);
        if (config == null) {
            return new ArrayList<>();
        }
        return getInstancesByDomainId(config.getId());
    }

    public HttpdnsServiceInstance getInstanceById(Long id) {
        try {
            String sql = "SELECT * FROM httpdns_service_instance WHERE id = ?";
            ResultSet rs = DatabaseManager.executeQuery(sql, id);
            if (rs.next()) {
                return extractServiceInstance(rs);
            }
        } catch (SQLException e) {
            log.error("查询服务实例失败: {}", e.getMessage());
        }
        return null;
    }

    public HttpdnsServiceInstance getInstanceByInstanceId(String instanceId) {
        try {
            String sql = "SELECT * FROM httpdns_service_instance WHERE instance_id = ?";
            ResultSet rs = DatabaseManager.executeQuery(sql, instanceId);
            if (rs.next()) {
                return extractServiceInstance(rs);
            }
        } catch (SQLException e) {
            log.error("查询服务实例失败: {}", e.getMessage());
        }
        return null;
    }

    public List<HttpdnsServiceInstance> getHealthyInstancesByDomainId(Long domainId) {
        List<HttpdnsServiceInstance> instances = new ArrayList<>();
        try {
            String sql = "SELECT * FROM httpdns_service_instance WHERE domain_id = ? AND status = 'HEALTHY' ORDER BY weight DESC";
            ResultSet rs = DatabaseManager.executeQuery(sql, domainId);
            while (rs.next()) {
                instances.add(extractServiceInstance(rs));
            }
        } catch (SQLException e) {
            log.error("查询健康服务实例失败: {}", e.getMessage());
        }
        return instances;
    }

    public boolean addServiceInstance(HttpdnsServiceInstance instance) {
        try {
            String sql = "INSERT INTO httpdns_service_instance " +
                "(domain_id, service_name, instance_id, ip, port, weight, status, metadata) " +
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)";
            int rows = DatabaseManager.executeUpdate(sql,
                    instance.getDomainId(),
                    instance.getServiceName(),
                    instance.getInstanceId(),
                    instance.getIp(),
                    instance.getPort(),
                    instance.getWeight() != null ? instance.getWeight() : 100,
                    instance.getStatus() != null ? instance.getStatus() : "HEALTHY",
                    instance.getMetadata());
            return rows > 0;
        } catch (SQLException e) {
            log.error("添加服务实例失败: {}", e.getMessage());
            return false;
        }
    }

    public boolean updateServiceInstance(HttpdnsServiceInstance instance) {
        try {
            String sql = "UPDATE httpdns_service_instance SET " +
                "domain_id = ?, service_name = ?, ip = ?, port = ?, weight = ?, status = ?, " +
                "last_health_check = ?, last_health_check_response = ?, metadata = ?, " +
                "updated_at = CURRENT_TIMESTAMP WHERE instance_id = ?";
            int rows = DatabaseManager.executeUpdate(sql,
                    instance.getDomainId(),
                    instance.getServiceName(),
                    instance.getIp(),
                    instance.getPort(),
                    instance.getWeight(),
                    instance.getStatus(),
                    instance.getLastHealthCheck(),
                    instance.getLastHealthCheckResponse(),
                    instance.getMetadata(),
                    instance.getInstanceId());
            return rows > 0;
        } catch (SQLException e) {
            log.error("更新服务实例失败: {}", e.getMessage());
            return false;
        }
    }

    public boolean updateInstanceHealth(String instanceId, String status, Integer responseCode) {
        try {
            String sql = "UPDATE httpdns_service_instance SET status = ?, last_health_check = CURRENT_TIMESTAMP, last_health_check_response = ?, updated_at = CURRENT_TIMESTAMP WHERE instance_id = ?";
            int rows = DatabaseManager.executeUpdate(sql, status, responseCode, instanceId);
            return rows > 0;
        } catch (SQLException e) {
            log.error("更新实例健康状态失败: {}", e.getMessage());
            return false;
        }
    }

    public boolean deleteServiceInstance(String instanceId) {
        try {
            String sql = "DELETE FROM httpdns_service_instance WHERE instance_id = ?";
            int rows = DatabaseManager.executeUpdate(sql, instanceId);
            return rows > 0;
        } catch (SQLException e) {
            log.error("删除服务实例失败: {}", e.getMessage());
            return false;
        }
    }

    public String resolveDomain(String domain) {
        HttpdnsDomainConfig config = getDomainConfigByDomain(domain);
        if (config == null) {
            log.warn("域名配置不存在: {}", domain);
            return null;
        }

        List<HttpdnsServiceInstance> instances = getHealthyInstancesByDomainId(config.getId());
        if (instances.isEmpty()) {
            log.warn("没有可用的服务实例: {}", domain);
            return null;
        }

        String strategy = config.getLoadBalanceStrategy();
        HttpdnsServiceInstance selected = selectInstance(instances, strategy);
        if (selected == null) {
            return null;
        }

        return selected.getIp() + ":" + selected.getPort();
    }

    private HttpdnsServiceInstance selectInstance(List<HttpdnsServiceInstance> instances, String strategy) {
        if (instances.isEmpty()) {
            return null;
        }
        if (instances.size() == 1) {
            return instances.get(0);
        }

        switch (strategy) {
            case "RANDOM":
                return instances.get((int) (Math.random() * instances.size()));
            case "WEIGHTED":
                return selectWeightedInstance(instances);
            case "LEAST_CONNECTIONS":
                return instances.get(0);
            default:
                return instances.get(0);
        }
    }

    private HttpdnsServiceInstance selectWeightedInstance(List<HttpdnsServiceInstance> instances) {
        int totalWeight = instances.stream().mapToInt(HttpdnsServiceInstance::getWeight).sum();
        int random = (int) (Math.random() * totalWeight);
        int currentWeight = 0;
        for (HttpdnsServiceInstance instance : instances) {
            currentWeight += instance.getWeight();
            if (random < currentWeight) {
                return instance;
            }
        }
        return instances.get(0);
    }

    private HttpdnsDomainConfig extractDomainConfig(ResultSet rs) throws SQLException {
        HttpdnsDomainConfig config = new HttpdnsDomainConfig();
        config.setId(rs.getLong("id"));
        config.setDomain(rs.getString("domain"));
        config.setServiceName(rs.getString("service_name"));
        config.setServiceId(rs.getString("service_id"));
        config.setRoutePattern(rs.getString("route_pattern"));
        config.setHealthCheckUrl(rs.getString("health_check_url"));
        config.setHealthCheckInterval(rs.getInt("health_check_interval"));
        config.setDnsServers(rs.getString("dns_servers"));
        config.setTtl(rs.getInt("ttl"));
        config.setLoadBalanceStrategy(rs.getString("load_balance_strategy"));
        config.setStatus(rs.getInt("status"));

        String createdAt = rs.getString("created_at");
        if (createdAt != null && !createdAt.isEmpty()) {
            try {
                config.setCreatedAt(LocalDateTime.parse(createdAt, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 created_at 失败: {}", createdAt);
            }
        }

        String updatedAt = rs.getString("updated_at");
        if (updatedAt != null && !updatedAt.isEmpty()) {
            try {
                config.setUpdatedAt(LocalDateTime.parse(updatedAt, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 updated_at 失败: {}", updatedAt);
            }
        }

        config.setCreatedBy(rs.getString("created_by"));
        config.setUpdatedBy(rs.getString("updated_by"));
        config.setDeleted(rs.getInt("deleted"));
        return config;
    }

    private HttpdnsServiceInstance extractServiceInstance(ResultSet rs) throws SQLException {
        HttpdnsServiceInstance instance = new HttpdnsServiceInstance();
        instance.setId(rs.getLong("id"));
        instance.setDomainId(rs.getLong("domain_id"));
        instance.setServiceName(rs.getString("service_name"));
        instance.setInstanceId(rs.getString("instance_id"));
        instance.setIp(rs.getString("ip"));
        instance.setPort(rs.getInt("port"));
        instance.setWeight(rs.getInt("weight"));
        instance.setStatus(rs.getString("status"));
        instance.setLastHealthCheckResponse(rs.getInt("last_health_check_response"));
        instance.setMetadata(rs.getString("metadata"));

        String lastHealthCheck = rs.getString("last_health_check");
        if (lastHealthCheck != null && !lastHealthCheck.isEmpty()) {
            try {
                instance.setLastHealthCheck(LocalDateTime.parse(lastHealthCheck, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 last_health_check 失败: {}", lastHealthCheck);
            }
        }

        String createdAt = rs.getString("created_at");
        if (createdAt != null && !createdAt.isEmpty()) {
            try {
                instance.setCreatedAt(LocalDateTime.parse(createdAt, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 created_at 失败: {}", createdAt);
            }
        }

        String updatedAt = rs.getString("updated_at");
        if (updatedAt != null && !updatedAt.isEmpty()) {
            try {
                instance.setUpdatedAt(LocalDateTime.parse(updatedAt, SQLITE_DATETIME_FORMAT));
            } catch (Exception e) {
                log.debug("解析 updated_at 失败: {}", updatedAt);
            }
        }

        return instance;
    }
}
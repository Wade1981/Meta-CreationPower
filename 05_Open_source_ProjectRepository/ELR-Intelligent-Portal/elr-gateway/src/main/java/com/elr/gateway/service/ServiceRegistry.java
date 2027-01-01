package com.elr.gateway.service;

import com.elr.gateway.entity.ServiceInstance;
import java.util.List;

public interface ServiceRegistry {
    // 注册服务
    void register(ServiceInstance instance);
    
    // 心跳更新
    void heartbeat(String serviceId, String serviceName);
    
    // 获取服务实例
    List<ServiceInstance> getInstances(String serviceName);
    
    // 负载均衡选择实例
    ServiceInstance selectInstance(String serviceName);
    
    // 注销服务
    void unregister(String serviceId, String serviceName);
    
    // 获取所有服务名
    List<String> getServiceNames();
    
    // 启动服务实例
    void startInstance(String serviceId, String serviceName);
    
    // 停止服务实例
    void stopInstance(String serviceId, String serviceName);
    
    // 更新服务实例配置
    void updateInstanceConfig(String serviceId, Integer maxAccessCount, Integer concurrency);
    
    // 检查服务是否可以删除
    boolean canDeleteService(String serviceId);
    
    // 加载服务实例从本地文件
    void loadInstancesFromLocal();
    
    // 保存服务实例到本地文件
    void saveInstancesToLocal();
}
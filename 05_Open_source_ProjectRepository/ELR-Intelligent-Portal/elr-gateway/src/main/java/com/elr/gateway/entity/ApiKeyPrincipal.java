package com.elr.gateway.entity;

import java.util.Set;

/**
 * 通过 API Key 认证后的调用方身份。
 *
 * <p>用于“集群内节点 / CI / 第三方”以机器凭证调用网关配置接口的场景：
 * 这类调用方没有交互式会话，只能通过 {@code gateway_api_keys} 中登记的密钥完成认证。</p>
 *
 * @param keyId       密钥 ID（对外可暴露，用于审计与排障）
 * @param keyName     密钥名称
 * @param serviceName 归属服务
 * @param clientType  客户端类型
 * @param permissions 权限集合（来自数据库 permissions 字段）
 * @param role        映射出的角色，用于下游统一的角色判断
 * @param admin       是否具备管理权限（可访问 /gateway/**、/admin/** 等配置接口）
 */
public record ApiKeyPrincipal(
        String keyId,
        String keyName,
        String serviceName,
        String clientType,
        Set<String> permissions,
        String role,
        boolean admin) {

    /** 审计用主体标识，注入到下游可信身份头。 */
    public String subject() {
        return "apikey:" + keyId;
    }

    public boolean hasPermission(String permission) {
        if (permission == null || permissions == null) {
            return false;
        }
        return permissions.contains("*") || permissions.contains(permission);
    }
}

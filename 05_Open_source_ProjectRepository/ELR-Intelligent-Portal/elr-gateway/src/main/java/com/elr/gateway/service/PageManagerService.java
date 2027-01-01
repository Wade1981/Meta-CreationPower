package com.elr.gateway.service;

import com.elr.gateway.entity.GatewayAdmin;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.HashMap;
import java.util.Map;

/**
 * 页面管理器服务
 * 用于管理admin.html的页面功能和权限
 */
public class PageManagerService {

    private static final Logger log = LoggerFactory.getLogger(PageManagerService.class);
    private final AdminService adminService;
    private final SessionManager sessionManager;

    public PageManagerService(AdminService adminService, SessionManager sessionManager) {
        this.adminService = adminService;
        this.sessionManager = sessionManager;
    }

    /**
     * 获取页面管理配置
     * @param username 当前登录的管理员用户名
     * @return 页面管理配置
     */
    public Map<String, Object> getPageConfig(String username) {
        Map<String, Object> pageConfig = new HashMap<>();

        try {
            // 从会话管理器获取会话信息
            SessionManager.SessionInfo sessionInfo = sessionManager.getSessionByUsername(username);
            if (sessionInfo != null) {
                log.info("从会话获取管理员信息: username={}, adminId={}, role={}", 
                    sessionInfo.getUsername(), sessionInfo.getAdminId(), sessionInfo.getRole());
            }

            // 获取当前管理员信息
            GatewayAdmin currentAdmin = adminService.getByUsername(username);
            if (currentAdmin == null) {
                log.warn("管理员不存在: username={}", username);
                return pageConfig;
            }

            // 基础权限配置
            Map<String, Object> permissions = new HashMap<>();
            
            // 菜单权限
            Map<String, Boolean> menuPermissions = new HashMap<>();
            menuPermissions.put("dashboard", true);
            menuPermissions.put("route", true);
            menuPermissions.put("service", true);
            menuPermissions.put("admin", true);
            menuPermissions.put("config", true);
            menuPermissions.put("status", true);
            menuPermissions.put("system", true);
            permissions.put("menu", menuPermissions);

            // 管理员管理权限
            Map<String, Object> adminPermissions = new HashMap<>();
            
            // 添加管理员权限
            adminPermissions.put("add", "SUPER_ADMIN".equals(currentAdmin.getRole()));
            
            // 编辑管理员权限
            adminPermissions.put("edit", "SUPER_ADMIN".equals(currentAdmin.getRole()));
            
            // 删除管理员权限
            adminPermissions.put("delete", "SUPER_ADMIN".equals(currentAdmin.getRole()));
            
            // 查看管理员权限
            adminPermissions.put("view", true);
            
            // 查看自己的详细信息权限
            adminPermissions.put("viewOwnDetail", true);
            
            // 查看他人的详细信息权限
            adminPermissions.put("viewOtherDetail", "SUPER_ADMIN".equals(currentAdmin.getRole()));
            
            // 刷新自己的令牌权限
            adminPermissions.put("refreshOwnToken", true);
            
            // 刷新他人的令牌权限
            adminPermissions.put("refreshOtherToken", false);
            
            // 重新生成自己的密钥权限
            adminPermissions.put("regenerateOwnSecret", true);
            
            // 重新生成他人的密钥权限
            adminPermissions.put("regenerateOtherSecret", false);
            
            permissions.put("admin", adminPermissions);

            // 路由管理权限
            Map<String, Boolean> routePermissions = new HashMap<>();
            routePermissions.put("add", true);
            routePermissions.put("edit", true);
            routePermissions.put("delete", true);
            routePermissions.put("view", true);
            routePermissions.put("sync", true);
            permissions.put("route", routePermissions);

            // 服务管理权限
            Map<String, Boolean> servicePermissions = new HashMap<>();
            servicePermissions.put("add", true);
            servicePermissions.put("edit", true);
            servicePermissions.put("delete", true);
            servicePermissions.put("view", true);
            permissions.put("service", servicePermissions);

            // 配置管理权限
            Map<String, Boolean> configPermissions = new HashMap<>();
            configPermissions.put("view", true);
            configPermissions.put("edit", "SUPER_ADMIN".equals(currentAdmin.getRole()));
            permissions.put("config", configPermissions);

            // 系统管理权限
            Map<String, Boolean> systemPermissions = new HashMap<>();
            systemPermissions.put("view", true);
            systemPermissions.put("restart", "SUPER_ADMIN".equals(currentAdmin.getRole()));
            systemPermissions.put("shutdown", "SUPER_ADMIN".equals(currentAdmin.getRole()));
            permissions.put("system", systemPermissions);

            pageConfig.put("permissions", permissions);
            pageConfig.put("currentUser", currentAdmin.getUsername());
            pageConfig.put("currentRole", currentAdmin.getRole());
            pageConfig.put("currentAdminId", currentAdmin.getId());
            pageConfig.put("success", true);

        } catch (Exception e) {
            log.error("获取页面配置失败: error={}", e.getMessage());
            pageConfig.put("success", false);
            pageConfig.put("message", "获取页面配置失败");
        }

        return pageConfig;
    }

    /**
     * 检查管理员是否有操作权限
     * @param username 当前登录的管理员用户名
     * @param targetUsername 目标管理员用户名
     * @param action 操作类型
     * @return 是否有权限
     */
    public boolean checkPermission(String username, String targetUsername, String action) {
        try {
            // 从会话管理器获取会话信息
            SessionManager.SessionInfo sessionInfo = sessionManager.getSessionByUsername(username);
            if (sessionInfo != null) {
                log.info("从会话获取管理员信息: username={}, adminId={}, role={}", 
                    sessionInfo.getUsername(), sessionInfo.getAdminId(), sessionInfo.getRole());
            }

            // 获取当前管理员信息
            GatewayAdmin currentAdmin = adminService.getByUsername(username);
            if (currentAdmin == null) {
                log.warn("管理员不存在: username={}", username);
                return false;
            }

            // 超级管理员拥有所有权限
            if ("SUPER_ADMIN".equals(currentAdmin.getRole())) {
                return true;
            }

            // 自己操作自己，拥有所有权限
            if (username.equals(targetUsername)) {
                return true;
            }

            // 其他情况，根据操作类型判断
            switch (action) {
                case "view":
                    return true; // 可以查看其他管理员信息
                case "edit":
                case "delete":
                case "refreshToken":
                case "regenerateSecret":
                    return false; // 不能操作其他管理员
                default:
                    return false;
            }

        } catch (Exception e) {
            log.error("检查权限失败: error={}", e.getMessage());
            return false;
        }
    }
}
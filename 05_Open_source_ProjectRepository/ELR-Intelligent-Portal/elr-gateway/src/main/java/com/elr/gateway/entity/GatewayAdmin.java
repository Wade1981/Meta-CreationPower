package com.elr.gateway.entity;

import java.time.LocalDateTime;

/**
 * 网关管理员实体
 */
public class GatewayAdmin {

    private Long id;

    private String username;

    private String password;

    private String token;

    private String secretKey;

    private String role;

    private String permissions;

    private boolean enabled;

    private LocalDateTime createTime;

    private LocalDateTime updateTime;

    private LocalDateTime lastLoginTime;
    
    private String creator;

    // 无参构造方法
    public GatewayAdmin() {
    }

    // 全参构造方法
    public GatewayAdmin(Long id, String username, String password, String token, String secretKey, String role, String permissions, boolean enabled, LocalDateTime createTime, LocalDateTime updateTime, LocalDateTime lastLoginTime, String creator) {
        this.id = id;
        this.username = username;
        this.password = password;
        this.token = token;
        this.secretKey = secretKey;
        this.role = role;
        this.permissions = permissions;
        this.enabled = enabled;
        this.createTime = createTime;
        this.updateTime = updateTime;
        this.lastLoginTime = lastLoginTime;
        this.creator = creator;
    }

    // Getter 和 Setter 方法
    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getUsername() {
        return username;
    }

    public void setUsername(String username) {
        this.username = username;
    }

    public String getPassword() {
        return password;
    }

    public void setPassword(String password) {
        this.password = password;
    }

    public String getToken() {
        return token;
    }

    public void setToken(String token) {
        this.token = token;
    }

    public String getSecretKey() {
        return secretKey;
    }

    public void setSecretKey(String secretKey) {
        this.secretKey = secretKey;
    }

    public String getRole() {
        return role;
    }

    public void setRole(String role) {
        this.role = role;
    }

    public String getPermissions() {
        return permissions;
    }

    public void setPermissions(String permissions) {
        this.permissions = permissions;
    }

    public boolean isEnabled() {
        return enabled;
    }

    public void setEnabled(boolean enabled) {
        this.enabled = enabled;
    }

    public LocalDateTime getCreateTime() {
        return createTime;
    }

    public void setCreateTime(LocalDateTime createTime) {
        this.createTime = createTime;
    }

    public LocalDateTime getUpdateTime() {
        return updateTime;
    }

    public void setUpdateTime(LocalDateTime updateTime) {
        this.updateTime = updateTime;
    }

    public LocalDateTime getLastLoginTime() {
        return lastLoginTime;
    }

    public void setLastLoginTime(LocalDateTime lastLoginTime) {
        this.lastLoginTime = lastLoginTime;
    }

    public String getCreator() {
        return creator;
    }

    public void setCreator(String creator) {
        this.creator = creator;
    }

    // Builder 类
    public static class Builder {
        private Long id;
        private String username;
        private String password;
        private String token;
        private String secretKey;
        private String role;
        private String permissions;
        private boolean enabled;
        private LocalDateTime createTime;
        private LocalDateTime updateTime;
        private LocalDateTime lastLoginTime;
        private String creator;

        public Builder id(Long id) {
            this.id = id;
            return this;
        }

        public Builder username(String username) {
            this.username = username;
            return this;
        }

        public Builder password(String password) {
            this.password = password;
            return this;
        }

        public Builder token(String token) {
            this.token = token;
            return this;
        }

        public Builder secretKey(String secretKey) {
            this.secretKey = secretKey;
            return this;
        }

        public Builder role(String role) {
            this.role = role;
            return this;
        }

        public Builder permissions(String permissions) {
            this.permissions = permissions;
            return this;
        }

        public Builder enabled(boolean enabled) {
            this.enabled = enabled;
            return this;
        }

        public Builder createTime(LocalDateTime createTime) {
            this.createTime = createTime;
            return this;
        }

        public Builder updateTime(LocalDateTime updateTime) {
            this.updateTime = updateTime;
            return this;
        }

        public Builder lastLoginTime(LocalDateTime lastLoginTime) {
            this.lastLoginTime = lastLoginTime;
            return this;
        }

        public Builder creator(String creator) {
            this.creator = creator;
            return this;
        }

        public GatewayAdmin build() {
            return new GatewayAdmin(id, username, password, token, secretKey, role, permissions, enabled, createTime, updateTime, lastLoginTime, creator);
        }
    }

    public static Builder builder() {
        return new Builder();
    }
}
package com.elr.gateway.entity;

import java.sql.Timestamp;

public class RegistryConfig {
    private String id;
    private String registryType; // NACOS / LIGHTWEIGHT
    private String nacosUrl;
    private boolean enabled;
    private Timestamp createTime;
    private Timestamp updateTime;

    public String getId() {
        return id;
    }

    public void setId(String id) {
        this.id = id;
    }

    public String getRegistryType() {
        return registryType;
    }

    public void setRegistryType(String registryType) {
        this.registryType = registryType;
    }

    public String getNacosUrl() {
        return nacosUrl;
    }

    public void setNacosUrl(String nacosUrl) {
        this.nacosUrl = nacosUrl;
    }

    public boolean isEnabled() {
        return enabled;
    }

    public void setEnabled(boolean enabled) {
        this.enabled = enabled;
    }

    public Timestamp getCreateTime() {
        return createTime;
    }

    public void setCreateTime(Timestamp createTime) {
        this.createTime = createTime;
    }

    public Timestamp getUpdateTime() {
        return updateTime;
    }

    public void setUpdateTime(Timestamp updateTime) {
        this.updateTime = updateTime;
    }
}
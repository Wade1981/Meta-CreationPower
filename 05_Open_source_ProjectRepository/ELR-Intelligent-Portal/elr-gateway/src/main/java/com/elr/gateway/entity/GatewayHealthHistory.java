package com.elr.gateway.entity;

import java.time.LocalDateTime;

/**
 * 健康检查历史实体
 */
public class GatewayHealthHistory {

    /**
     * 主键
     */
    private Long id;

    /**
     * 检查类型：gateway, local_db, service_instance_file, remote_db, service_instance
     */
    private String checkType;

    /**
     * 检查项
     */
    private String checkItem;

    /**
     * 检查结果：success, warning, error
     */
    private String checkResult;

    /**
     * 检查详情JSON
     */
    private String checkDetails;

    /**
     * 检查耗时（毫秒）
     */
    private Integer checkDuration;

    /**
     * 错误信息
     */
    private String errorMessage;

    /**
     * 检查时间
     */
    private LocalDateTime checkTime;

    // 构造方法
    public GatewayHealthHistory() {
    }

    public GatewayHealthHistory(Long id, String checkType, String checkItem, String checkResult, String checkDetails, Integer checkDuration, String errorMessage, LocalDateTime checkTime) {
        this.id = id;
        this.checkType = checkType;
        this.checkItem = checkItem;
        this.checkResult = checkResult;
        this.checkDetails = checkDetails;
        this.checkDuration = checkDuration;
        this.errorMessage = errorMessage;
        this.checkTime = checkTime;
    }

    // Getter 和 Setter 方法
    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getCheckType() {
        return checkType;
    }

    public void setCheckType(String checkType) {
        this.checkType = checkType;
    }

    public String getCheckItem() {
        return checkItem;
    }

    public void setCheckItem(String checkItem) {
        this.checkItem = checkItem;
    }

    public String getCheckResult() {
        return checkResult;
    }

    public void setCheckResult(String checkResult) {
        this.checkResult = checkResult;
    }

    public String getCheckDetails() {
        return checkDetails;
    }

    public void setCheckDetails(String checkDetails) {
        this.checkDetails = checkDetails;
    }

    public Integer getCheckDuration() {
        return checkDuration;
    }

    public void setCheckDuration(Integer checkDuration) {
        this.checkDuration = checkDuration;
    }

    public String getErrorMessage() {
        return errorMessage;
    }

    public void setErrorMessage(String errorMessage) {
        this.errorMessage = errorMessage;
    }

    public LocalDateTime getCheckTime() {
        return checkTime;
    }

    public void setCheckTime(LocalDateTime checkTime) {
        this.checkTime = checkTime;
    }
}
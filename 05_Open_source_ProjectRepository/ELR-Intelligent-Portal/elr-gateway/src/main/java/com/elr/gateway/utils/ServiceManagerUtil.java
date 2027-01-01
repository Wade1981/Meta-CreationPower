package com.elr.gateway.utils;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.concurrent.atomic.AtomicInteger;

public class ServiceManagerUtil {
    private static final String GATEWAY_FLAG = "XG";
    private static final AtomicInteger COUNTER = new AtomicInteger(1);
    private static final DateTimeFormatter DATE_FORMATTER = DateTimeFormatter.ofPattern("yyyyMMddHHmmss");
    
    /**
     * 生成微服务ID
     * 规则：管理员输入的英文 + 网关独有标志 + 添加时间 + 自动编号
     */
    public static String generateServiceId(String adminInput) {
        if (adminInput == null || adminInput.isEmpty()) {
            throw new IllegalArgumentException("微服务ID输入不能为空");
        }
        
        // 验证输入是否为英文
        if (!adminInput.matches("^[a-zA-Z][a-zA-Z0-9_-]*$")) {
            throw new IllegalArgumentException("微服务ID必须以英文字母开头，且只能包含英文、数字、下划线和连字符");
        }
        
        String timestamp = LocalDateTime.now().format(DATE_FORMATTER);
        int counter = COUNTER.getAndIncrement();
        return adminInput + "-" + GATEWAY_FLAG + "-" + timestamp + "-" + String.format("%04d", counter);
    }
    
    /**
     * 加密微服务ID
     */
    public static String encryptServiceId(String serviceId) {
        if (serviceId == null || serviceId.isEmpty()) {
            return serviceId;
        }
        
        try {
            return GatewayEncryptUtil.encrypt(serviceId);
        } catch (Exception e) {
            e.printStackTrace();
            return serviceId;
        }
    }
    
    /**
     * 解密微服务ID
     */
    public static String decryptServiceId(String encryptedServiceId) {
        if (encryptedServiceId == null || encryptedServiceId.isEmpty()) {
            return encryptedServiceId;
        }
        
        try {
            return GatewayEncryptUtil.decrypt(encryptedServiceId);
        } catch (Exception e) {
            e.printStackTrace();
            return encryptedServiceId;
        }
    }
    
    /**
     * 验证微服务ID是否符合规则
     */
    public static boolean validateServiceId(String serviceId) {
        if (serviceId == null || serviceId.isEmpty()) {
            return false;
        }
        
        // 验证微服务ID格式：输入部分-网关标志-时间戳-编号
        String regex = "^[a-zA-Z0-9_-]+-XG-\\d{14}-\\d{4}$";
        return serviceId.matches(regex);
    }
}
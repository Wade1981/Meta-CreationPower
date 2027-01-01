package com.elr.gateway.utils;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Base64;

/**
 * 简单的密码编码器
 * 使用SHA-256 + Salt实现密码加密
 */
public class BCryptPasswordEncoder {

    private static final String SALT_PREFIX = "elr-gateway-salt-";

    public String encode(CharSequence rawPassword) {
        return hash(rawPassword.toString());
    }

    public boolean matches(CharSequence rawPassword, String encodedPassword) {
        String hashed = hash(rawPassword.toString());
        return hashed.equals(encodedPassword);
    }

    private String hash(String password) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            String saltedPassword = SALT_PREFIX + password;
            byte[] hash = digest.digest(saltedPassword.getBytes(StandardCharsets.UTF_8));
            return Base64.getEncoder().encodeToString(hash);
        } catch (NoSuchAlgorithmException e) {
            throw new RuntimeException("SHA-256算法不可用", e);
        }
    }
}

package com.elr.gateway.utils;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/**
 * 敏感数据脱敏工具。
 *
 * <p>令牌、密码、密钥等“拿到即可用”的凭据一旦写入日志，就会随日志采集、转发、归档长期留存，
 * 等于泄露凭据本身。这里统一改为输出<b>不可逆指纹</b>：SHA-256 摘要前 8 字节 + 原始长度。</p>
 *
 * <p>指纹特性：同一凭据指纹稳定（仍可用于排障关联），但无法从指纹反推凭据原文。</p>
 */
public final class SensitiveDataMasker {

    private static final char[] HEX = "0123456789abcdef".toCharArray();

    private SensitiveDataMasker() {
    }

    /**
     * 生成敏感数据的指纹。
     *
     * @param secret 敏感数据，可为 null
     * @return 形如 {@code a1b2c3d4e5f60718(len=64)} 的指纹；入参为空时返回 {@code "-"} 或 {@code "(empty)"}
     */
    public static String fingerprint(String secret) {
        if (secret == null) {
            return "-";
        }
        if (secret.isEmpty()) {
            return "(empty)";
        }
        return shortHash(secret) + "(len=" + secret.length() + ")";
    }

    /**
     * 仅返回摘要前 8 字节的十六进制串，用于不可逆比对。
     */
    public static String shortHash(String value) {
        if (value == null) {
            return "-";
        }
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] hash = digest.digest(value.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder(16);
            for (int i = 0; i < 8; i++) {
                sb.append(HEX[(hash[i] >> 4) & 0x0F]);
                sb.append(HEX[hash[i] & 0x0F]);
            }
            return sb.toString();
        } catch (NoSuchAlgorithmException e) {
            // SHA-256 是 JDK 必备算法，正常不会走到这里
            return "hash-unavailable";
        }
    }
}

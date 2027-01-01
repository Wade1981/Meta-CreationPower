package com.elr.gateway.utils;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.SignatureAlgorithm;
import io.jsonwebtoken.security.Keys;

import javax.crypto.SecretKey;
import java.nio.charset.StandardCharsets;
import java.util.Date;
import java.util.HashMap;
import java.util.Map;

/**
 * JWT工具类
 */
public class JwtUtils {

    /** 内置默认密钥：仅用于本地联调，生产环境必须通过外部配置覆盖。 */
    private static final String DEFAULT_SECRET = "elr-gateway-jwt-secret-key-2026-very-long-and-secure-key";

    /** HS256 要求密钥长度不小于 32 字节。 */
    private static final int MIN_SECRET_LENGTH = 32;

    private static final long ACCESS_TOKEN_EXPIRATION = 7 * 24 * 60 * 60 * 1000L;
    private static final long REFRESH_TOKEN_EXPIRATION = 14 * 24 * 60 * 60 * 1000L;

    /**
     * 解析签名密钥，优先级：
     * 1) 环境变量 ELR_GATEWAY_JWT_SECRET
     * 2) 系统属性 gateway.jwt.secret（-Dgateway.jwt.secret=xxx）
     * 3) 内置默认值（仅本地联调）
     * 外置后可在不修改代码、不重新打包的前提下轮换密钥。
     */
    private static String resolveSecret() {
        String fromEnv = System.getenv("ELR_GATEWAY_JWT_SECRET");
        if (isUsableSecret(fromEnv)) {
            return fromEnv.trim();
        }
        String fromProperty = System.getProperty("gateway.jwt.secret");
        if (isUsableSecret(fromProperty)) {
            return fromProperty.trim();
        }
        return DEFAULT_SECRET;
    }

    private static boolean isUsableSecret(String secret) {
        return secret != null && secret.trim().length() >= MIN_SECRET_LENGTH;
    }

    private static final SecretKey KEY = Keys.hmacShaKeyFor(resolveSecret().getBytes(StandardCharsets.UTF_8));

    public static String generateAccessToken(String username, String role) {
        Map<String, Object> claims = new HashMap<>();
        claims.put("username", username);
        claims.put("role", role);
        claims.put("type", "access");

        return Jwts.builder()
                .claims(claims)
                .subject(username)
                .issuedAt(new Date())
                .expiration(new Date(System.currentTimeMillis() + ACCESS_TOKEN_EXPIRATION))
                .signWith(KEY, Jwts.SIG.HS256)
                .compact();
    }

    public static String generateRefreshToken(String username) {
        Map<String, Object> claims = new HashMap<>();
        claims.put("username", username);
        claims.put("type", "refresh");

        return Jwts.builder()
                .claims(claims)
                .subject(username)
                .issuedAt(new Date())
                .expiration(new Date(System.currentTimeMillis() + REFRESH_TOKEN_EXPIRATION))
                .signWith(KEY, Jwts.SIG.HS256)
                .compact();
    }

    public static Claims parseToken(String token) {
        return Jwts.parser()
                .verifyWith(KEY)
                .build()
                .parseSignedClaims(token)
                .getPayload();
    }

    public static String getUsernameFromToken(String token) {
        Claims claims = parseToken(token);
        return claims.getSubject();
    }

    public static String getRoleFromToken(String token) {
        Claims claims = parseToken(token);
        return claims.get("role", String.class);
    }

    public static boolean isTokenExpired(String token) {
        try {
            Claims claims = parseToken(token);
            return claims.getExpiration().before(new Date());
        } catch (Exception e) {
            return true;
        }
    }

    public static boolean validateToken(String token, String username) {
        try {
            Claims claims = parseToken(token);
            return claims.getSubject().equals(username) && !isTokenExpired(token);
        } catch (Exception e) {
            return false;
        }
    }

    public static long getAccessTokenExpiration() {
        return ACCESS_TOKEN_EXPIRATION;
    }

    public static long getRefreshTokenExpiration() {
        return REFRESH_TOKEN_EXPIRATION;
    }
}

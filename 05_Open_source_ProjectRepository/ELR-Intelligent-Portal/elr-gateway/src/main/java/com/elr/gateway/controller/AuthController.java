package com.elr.gateway.controller;

import com.elr.gateway.entity.GatewayAdmin;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.service.AdminService;
import com.elr.gateway.service.PageManagerService;
import com.elr.gateway.service.SessionManager;
import com.elr.gateway.utils.ClientIpResolver;
import com.elr.gateway.utils.JwtUtils;
import com.elr.gateway.utils.SensitiveDataMasker;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.server.reactive.ServerHttpRequest;

import jakarta.annotation.PostConstruct;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 网关管理员认证控制器
 * 提供安全的登录、令牌验证、账户管理等功能
 * 包含防暴力破解、防CSRF等安全机制
 */
@RestController
@RequestMapping("/admin/auth")
public class AuthController {

    private static final Logger log = LoggerFactory.getLogger(AuthController.class);

    private final AdminService adminService;
    private final SessionManager sessionManager;

    // 防暴力破解：存储每个IP的登录失败次数
    private final Map<String, LoginAttempt> ipAttempts = new ConcurrentHashMap<>();
    // 防暴力破解：存储每个账户的登录失败次数
    private final Map<String, LoginAttempt> usernameAttempts = new ConcurrentHashMap<>();

    // 安全配置
    private static final int MAX_LOGIN_ATTEMPTS = 5;           // 最大登录尝试次数
    private static final int LOGIN_ATTEMPT_WINDOW = 15;       // 尝试次数统计时间窗口（分钟）
    private static final int LOCKOUT_DURATION = 15;           // 账户锁定时长（分钟）
    private static final int TOKEN_EXPIRATION = 3600;         // 令牌有效期（秒）

    private final PageManagerService pageManagerService;

    /**
     * 可信代理规则。登录风控按 IP 计数，若无条件采信 X-Forwarded-For，
     * 攻击者只需轮换该请求头即可绕过 IP 维度的暴力破解锁定。
     */
    @Value("${gateway.security.trusted-proxies:127.0.0.1,::1,0:0:0:0:0:0:0:1}")
    private String trustedProxiesConfig = "127.0.0.1,::1,0:0:0:0:0:0:0:1";

    private volatile java.util.List<String> trustedProxies;

    @Autowired
    public AuthController(AdminService adminService, SessionManager sessionManager) {
        this.adminService = adminService;
        this.sessionManager = sessionManager;
        this.pageManagerService = new PageManagerService(adminService, sessionManager);
    }

    @PostConstruct
    public void init() {
        // 清理过期的登录尝试记录（定时任务）
        Timer timer = new Timer(true);
        timer.scheduleAtFixedRate(new TimerTask() {
            @Override
            public void run() {
                cleanExpiredAttempts();
            }
        }, LOGIN_ATTEMPT_WINDOW * 60 * 1000L, LOGIN_ATTEMPT_WINDOW * 60 * 1000L);
    }

    /**
     * 管理员登录
     * 登录逻辑：
     * 1. 检查账户、密码、令牌是否都有
     * 2. 如果没有账户和密码，返回不合格登录
     * 3. 如果有账户和密码但没有令牌，检查是否存在会话期
     * 4. 如果有令牌，使用令牌验证登录
     * 5. 如果有会话期，验证账户密码后登录成功
     * 6. 如果没有会话期，查询数据库验证账户密码和令牌，然后创建会话
     */
    @PostMapping("/login")
    public ResponseEntity<Map<String, Object>> login(
            @RequestBody Map<String, String> request,
            ServerHttpRequest httpRequest) {

        log.info("========== 收到登录请求 ==========");
        log.info("请求方法: POST /auth/login");
        log.info("请求来源IP: {}", getClientIp(httpRequest));
        // 安全：禁止打印原始请求体（含明文密码/令牌）。这里只记录“是否填写”，不记录内容本身。
        log.info("登录参数 - username: {}, password: {}, token: {}",
            request.get("username"),
            request.get("password") != null ? "已填写" : "未填写",
            request.get("token") != null ? "已填写" : "未填写");

        String clientIp = getClientIp(httpRequest);
        String username = request.get("username");
        String password = request.get("password");
        String token = request.get("token");

        Map<String, Object> response = new HashMap<>();

        // 验证请求来源（CSRF防护）
        if (!validateRequestOrigin(httpRequest)) {
            log.warn("登录请求来源验证失败: IP={}", clientIp);
            response.put("success", false);
            response.put("message", "请求来源验证失败");
            response.put("code", "INVALID_ORIGIN");
            return ResponseEntity.status(403).body(response);
        }

        // 第一步：检查账户、密码、令牌是否都有
        boolean hasUsername = username != null && !username.trim().isEmpty();
        boolean hasPassword = password != null && !password.trim().isEmpty();
        boolean hasToken = token != null && !token.trim().isEmpty();

        log.info("登录参数检查 - hasUsername: {}, hasPassword: {}, hasToken: {}", hasUsername, hasPassword, hasToken);

        // 如果没有账户和密码，返回不合格登录
        if (!hasUsername && !hasPassword) {
            log.warn("登录不合格：账户和密码都为空");
            response.put("success", false);
            response.put("message", "登录信息不完整，请提供账户和密码");
            response.put("code", "INVALID_LOGIN");
            return ResponseEntity.badRequest().body(response);
        }

        // 如果有令牌，走令牌登录模式
        if (hasToken) {
            return handleTokenLogin(token, clientIp, response);
        }

        // 如果没有令牌，检查账户和密码是否完整
        if (!hasUsername) {
            response.put("success", false);
            response.put("message", "用户名不能为空");
            response.put("code", "USERNAME_EMPTY");
            return ResponseEntity.badRequest().body(response);
        }

        if (!hasPassword) {
            response.put("success", false);
            response.put("message", "密码不能为空");
            response.put("code", "PASSWORD_EMPTY");
            return ResponseEntity.badRequest().body(response);
        }

        // 输入格式验证（防止注入攻击）
        if (!isValidInput(username) || !isValidInput(password)) {
            log.warn("登录输入包含非法字符: IP={}, username={}", clientIp, username);
            response.put("success", false);
            response.put("message", "输入包含非法字符");
            response.put("code", "INVALID_INPUT");
            return ResponseEntity.badRequest().body(response);
        }

        // 检查IP是否被封锁
        if (isIpBlocked(clientIp)) {
            log.warn("登录尝试被封锁（IP）: IP={}", clientIp);
            response.put("success", false);
            response.put("message", "登录尝试次数过多，请稍后再试");
            response.put("code", "IP_BLOCKED");
            response.put("retryAfter", getLockoutRemainingTime(ipAttempts.get(clientIp)));
            return ResponseEntity.status(429).body(response);
        }

        // 检查账户是否被封锁
        if (isUsernameBlocked(username)) {
            log.warn("登录尝试被封锁（账户）: username={}", username);
            response.put("success", false);
            response.put("message", "账户已被锁定，请稍后再试");
            response.put("code", "ACCOUNT_LOCKED");
            response.put("retryAfter", getLockoutRemainingTime(usernameAttempts.get(username)));
            return ResponseEntity.status(429).body(response);
        }

        try {
            // 第二步：查询管理员数据表是否存在此管理员（账户和密码核对）
            log.info("准备调用adminService.login(username={}, password=***)", username);
            GatewayAdmin admin = adminService.login(username, password);
            log.info("adminService.login返回: {}", admin);

            if (admin == null) {
                throw new RuntimeException("用户名或密码错误");
            }

            // 第三步：检查是否存在会话期
            String adminId = getAdminIdByUsername(username);
            boolean hasSession = sessionManager.hasSession(username);
            log.info("会话期检查 - username: {}, adminId: {}, hasSession: {}", username, adminId, hasSession);

            // 第四步：清除失败记录
            clearLoginAttempts(clientIp, username);

            // 第五步：生成令牌
            String accessToken = JwtUtils.generateAccessToken(admin.getUsername(), admin.getRole());
            String refreshToken = JwtUtils.generateRefreshToken(admin.getUsername());

            // 第六步：如果没有会话期，创建管理员会话
            if (!hasSession) {
                log.info("为用户创建会话: username={}, adminId={}", username, adminId);
                sessionManager.createSession(adminId, admin.getUsername(), admin.getRole(), "API");
            } else {
                log.info("用户已存在会话: username={}", username);
            }

            // 更新管理员的令牌
            try {
                String sql = "UPDATE gateway_admin SET token = ? WHERE username = ?";
                com.elr.gateway.persistence.DatabaseManager.executeUpdate(sql, accessToken, username);
            } catch (SQLException e) {
                log.error("更新管理员令牌失败: {}", e.getMessage());
            }

            log.info("管理员登录成功: username={}, IP={}, hasSession={}", username, clientIp, hasSession);

            response.put("success", true);
            response.put("message", hasSession ? "登录成功（会话已存在）" : "登录成功（已创建新会话）");
            response.put("username", admin.getUsername());
            response.put("role", admin.getRole());
            response.put("token", accessToken);
            response.put("refreshToken", refreshToken);
            response.put("expiresIn", TOKEN_EXPIRATION);
            response.put("tokenType", "Bearer");
            response.put("hasSession", hasSession);

            return ResponseEntity.ok(response);

        } catch (Exception e) {
            // 登录失败，记录失败次数
            recordLoginFailure(clientIp, username);

            log.warn("管理员登录失败: username={}, IP={}, reason={}", username, clientIp, e.getMessage());

            // 检查是否达到封锁阈值
            LoginAttempt ipAttempt = ipAttempts.get(clientIp);
            LoginAttempt usernameAttempt = usernameAttempts.get(username);

            if (ipAttempt != null && ipAttempt.count >= MAX_LOGIN_ATTEMPTS) {
                response.put("success", false);
                response.put("message", "登录尝试次数过多，IP已被封锁");
                response.put("code", "IP_BLOCKED");
                response.put("retryAfter", LOCKOUT_DURATION * 60);
                return ResponseEntity.status(429).body(response);
            }

            if (usernameAttempt != null && usernameAttempt.count >= MAX_LOGIN_ATTEMPTS) {
                response.put("success", false);
                response.put("message", "登录尝试次数过多，账户已被锁定");
                response.put("code", "ACCOUNT_LOCKED");
                response.put("retryAfter", LOCKOUT_DURATION * 60);
                return ResponseEntity.status(429).body(response);
            }

            response.put("success", false);
            response.put("message", "用户名或密码错误");
            response.put("code", "INVALID_CREDENTIALS");
            response.put("remainingAttempts", MAX_LOGIN_ATTEMPTS - Math.max(
                    ipAttempt != null ? ipAttempt.count : 0,
                    usernameAttempt != null ? usernameAttempt.count : 0
            ));

            return ResponseEntity.status(401).body(response);
        }
    }

    /**
     * 根据用户名获取管理员ID
     */
    private String getAdminIdByUsername(String username) {
        try {
            ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(
                "SELECT id FROM gateway_admin WHERE username = ?", username);
            if (rs.next()) {
                String id = rs.getString("id");
                rs.close();
                return id;
            }
            rs.close();
        } catch (SQLException e) {
            log.error("获取管理员ID失败: {}", e.getMessage());
        }
        return username;
    }

    /**
     * 令牌验证
     * 验证令牌是否有效，返回用户信息
     */
    @PostMapping("/verify")
    public ResponseEntity<Map<String, Object>> verifyToken(
            @RequestBody Map<String, String> request,
            ServerHttpRequest httpRequest) {

        String clientIp = getClientIp(httpRequest);
        String token = request.get("token");

        Map<String, Object> response = new HashMap<>();

        if (token == null || token.trim().isEmpty()) {
            response.put("success", false);
            response.put("message", "令牌不能为空");
            response.put("code", "TOKEN_EMPTY");
            return ResponseEntity.badRequest().body(response);
        }

        try {
            // 验证令牌
            if (JwtUtils.isTokenExpired(token)) {
                response.put("success", false);
                response.put("message", "令牌已过期");
                response.put("code", "TOKEN_EXPIRED");
                return ResponseEntity.status(401).body(response);
            }

            String username = JwtUtils.getUsernameFromToken(token);
            String role = JwtUtils.getRoleFromToken(token);

            // 验证用户是否存在且启用
            GatewayAdmin admin = adminService.getByUsername(username);
            if (admin == null || !admin.isEnabled()) {
                response.put("success", false);
                response.put("message", "账户不存在或已被禁用");
                response.put("code", "ACCOUNT_DISABLED");
                return ResponseEntity.status(401).body(response);
            }

            log.debug("令牌验证成功: username={}, IP={}", username, clientIp);

            response.put("success", true);
            response.put("message", "令牌有效");
            response.put("username", username);
            response.put("role", role);
            response.put("expiresIn", JwtUtils.getAccessTokenExpiration() / 1000);

            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("令牌验证失败: IP={}, error={}", clientIp, e.getMessage());
            response.put("success", false);
            response.put("message", "令牌无效");
            response.put("code", "TOKEN_INVALID");
            return ResponseEntity.status(401).body(response);
        }
    }

    /**
     * 刷新令牌
     * 使用刷新令牌获取新的访问令牌
     */
    @PostMapping("/refresh")
    public ResponseEntity<Map<String, Object>> refresh(
            @RequestBody Map<String, String> request,
            ServerHttpRequest httpRequest) {

        String clientIp = getClientIp(httpRequest);
        String refreshToken = request.get("refreshToken");

        Map<String, Object> response = new HashMap<>();

        if (refreshToken == null || refreshToken.trim().isEmpty()) {
            response.put("success", false);
            response.put("message", "刷新令牌不能为空");
            response.put("code", "REFRESH_TOKEN_EMPTY");
            return ResponseEntity.badRequest().body(response);
        }

        try {
            // 验证刷新令牌
            if (JwtUtils.isTokenExpired(refreshToken)) {
                response.put("success", false);
                response.put("message", "刷新令牌已过期，请重新登录");
                response.put("code", "REFRESH_TOKEN_EXPIRED");
                return ResponseEntity.status(401).body(response);
            }

            String username = JwtUtils.getUsernameFromToken(refreshToken);
            GatewayAdmin admin = adminService.getByUsername(username);

            if (admin == null || !admin.isEnabled()) {
                response.put("success", false);
                response.put("message", "账户不存在或已被禁用");
                response.put("code", "ACCOUNT_DISABLED");
                return ResponseEntity.status(401).body(response);
            }

            // 生成新的访问令牌
            String newAccessToken = JwtUtils.generateAccessToken(admin.getUsername(), admin.getRole());
            String newRefreshToken = JwtUtils.generateRefreshToken(admin.getUsername());

            log.info("令牌刷新成功: username={}, IP={}", username, clientIp);

            response.put("success", true);
            response.put("message", "令牌刷新成功");
            response.put("token", newAccessToken);
            response.put("refreshToken", newRefreshToken);
            response.put("expiresIn", TOKEN_EXPIRATION);
            response.put("tokenType", "Bearer");

            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("令牌刷新失败: IP={}, error={}", clientIp, e.getMessage());
            response.put("success", false);
            response.put("message", "令牌刷新失败");
            response.put("code", "REFRESH_FAILED");
            return ResponseEntity.status(401).body(response);
        }
    }

    /**
     * 登出
     * 使当前令牌失效
     */
    @PostMapping("/logout")
    public ResponseEntity<Map<String, Object>> logout(
            @RequestHeader(value = "Authorization", required = false) String authHeader,
            ServerHttpRequest httpRequest) {

        String clientIp = getClientIp(httpRequest);
        Map<String, Object> response = new HashMap<>();

        try {
            if (authHeader != null && authHeader.startsWith("Bearer ")) {
                String token = authHeader.substring(7);
                String username = JwtUtils.getUsernameFromToken(token);

                log.info("管理员登出: username={}, IP={}", username, clientIp);
            }

            response.put("success", true);
            response.put("message", "登出成功");

            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("登出处理异常: IP={}, error={}", clientIp, e.getMessage());
            // 即使出错也返回成功，确保客户端能正常处理
            response.put("success", true);
            response.put("message", "登出成功");
            return ResponseEntity.ok(response);
        }
    }

    /**
     * 获取当前用户信息
     */
    @GetMapping("/me")
    public ResponseEntity<Map<String, Object>> getCurrentUser(
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            response.put("code", "NO_TOKEN");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);

            if (JwtUtils.isTokenExpired(token)) {
                response.put("success", false);
                response.put("message", "令牌已过期");
                response.put("code", "TOKEN_EXPIRED");
                return ResponseEntity.status(401).body(response);
            }

            String username = JwtUtils.getUsernameFromToken(token);
            String role = JwtUtils.getRoleFromToken(token);

            response.put("success", true);
            response.put("username", username);
            response.put("role", role);

            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("获取用户信息失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "获取用户信息失败");
            response.put("code", "GET_USER_FAILED");
            return ResponseEntity.status(401).body(response);
        }
    }

    /**
     * 管理员注册（仅限首次或系统管理员操作）
     */
    @PostMapping("/register")
    public ResponseEntity<Map<String, Object>> register(
            @RequestBody Map<String, String> request,
            @RequestHeader(value = "Authorization", required = false) String authHeader,
            ServerHttpRequest httpRequest) {

        String clientIp = getClientIp(httpRequest);
        String username = request.get("username");
        String password = request.get("password");
        String role = request.get("role") != null ? request.get("role") : "ROUTE_ADMIN";
        String currentUsername = "system";

        Map<String, Object> response = new HashMap<>();
        String creatorId = "system";

        // 安全检查：限制注册（防止恶意注册）
        if (adminService.hasAnyAdmin()) {
            // 已有管理员，需要验证当前管理员权限
            if (authHeader == null || !authHeader.startsWith("Bearer ")) {
                response.put("success", false);
                response.put("message", "注册新管理员需要管理员权限");
                response.put("code", "PERMISSION_DENIED");
                return ResponseEntity.status(403).body(response);
            }

            try {
                String token = authHeader.substring(7);
                String currentRole = JwtUtils.getRoleFromToken(token);
                currentUsername = JwtUtils.getUsernameFromToken(token);

                // 获取当前用户的ID作为creator
                ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(
                    "SELECT id FROM gateway_admin WHERE username = ?", currentUsername);
                if (rs.next()) {
                    creatorId = rs.getString("id");
                }
                rs.close();

                if (!"ADMIN".equals(currentRole) && !"SUPER_ADMIN".equals(currentRole) && !"SERVICE_ADMIN".equals(currentRole)) {
                    response.put("success", false);
                    response.put("message", "只有系统管理员和微服务管理员才能注册新管理员");
                    response.put("code", "NOT_ADMIN");
                    return ResponseEntity.status(403).body(response);
                }
                
                // 微服务管理员只能创建路由管理员
                if ("SERVICE_ADMIN".equals(currentRole) && !"ROUTE_ADMIN".equals(role)) {
                    response.put("success", false);
                    response.put("message", "微服务管理员只能创建路由管理员");
                    response.put("code", "PERMISSION_DENIED");
                    return ResponseEntity.status(403).body(response);
                }
            } catch (Exception e) {
                response.put("success", false);
                response.put("message", "权限验证失败");
                response.put("code", "AUTH_FAILED");
                return ResponseEntity.status(403).body(response);
            }
        }

        // 参数验证
        if (username == null || username.trim().isEmpty()) {
            response.put("success", false);
            response.put("message", "用户名不能为空");
            response.put("code", "USERNAME_EMPTY");
            return ResponseEntity.badRequest().body(response);
        }

        if (password == null || password.trim().isEmpty()) {
            response.put("success", false);
            response.put("message", "密码不能为空");
            response.put("code", "PASSWORD_EMPTY");
            return ResponseEntity.badRequest().body(response);
        }

        if (password.length() < 6) {
            response.put("success", false);
            response.put("message", "密码长度至少6位");
            response.put("code", "PASSWORD_TOO_SHORT");
            return ResponseEntity.badRequest().body(response);
        }

        // 输入格式验证
        if (!isValidInput(username) || !isValidInput(password)) {
            log.warn("注册输入包含非法字符: IP={}, username={}", clientIp, username);
            response.put("success", false);
            response.put("message", "输入包含非法字符");
            response.put("code", "INVALID_INPUT");
            return ResponseEntity.badRequest().body(response);
        }

        try {
            if (adminService.exists(username)) {
                response.put("success", false);
                response.put("message", "用户名已存在");
                response.put("code", "USERNAME_EXISTS");
                return ResponseEntity.badRequest().body(response);
            }

            GatewayAdmin admin = adminService.register(username, password, role, creatorId);

            // 为新管理员生成令牌
            String accessToken = JwtUtils.generateAccessToken(admin.getUsername(), admin.getRole());
            String refreshToken = JwtUtils.generateRefreshToken(admin.getUsername());
            
            // 更新管理员令牌
            admin.setToken(accessToken);
            // 更新数据库中的令牌
            try {
                String sql = "UPDATE gateway_admin SET token = ? WHERE username = ?";
                com.elr.gateway.persistence.DatabaseManager.executeUpdate(sql, accessToken, admin.getUsername());
            } catch (SQLException e) {
                log.error("更新管理员令牌失败: {}", e.getMessage());
            }

            log.info("新管理员注册成功: username={}, role={}, IP={}", username, role, clientIp);

            response.put("success", true);
            response.put("message", "注册成功");
            response.put("username", admin.getUsername());
            response.put("role", admin.getRole());
            response.put("token", accessToken);
            response.put("refreshToken", refreshToken);
            response.put("expiresIn", TOKEN_EXPIRATION);

            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.error("管理员注册失败: username={}, IP={}, error={}", username, clientIp, e.getMessage());
            response.put("success", false);
            response.put("message", "注册失败: " + e.getMessage());
            response.put("code", "REGISTER_FAILED");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 获取所有管理员列表
     * 超级管理员可以查看所有管理员
     * 非超级管理员只能查看自己创建的管理员
     */
    @GetMapping("/admins")
    public ResponseEntity<Map<String, Object>> getAllAdmins(
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);
            String currentRole = JwtUtils.getRoleFromToken(token);

            List<GatewayAdmin> admins = new ArrayList<>();

            if ("SUPER_ADMIN".equals(currentRole)) {
                // 超级管理员可以查看所有管理员
                admins = adminService.getAllAdmins();
            } else {
                // 非超级管理员只能查看自己创建的管理员
                // 获取当前用户的ID
                String currentUserId = currentUsername;
                try {
                    ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(
                        "SELECT id FROM gateway_admin WHERE username = ?", currentUsername);
                    if (rs.next()) {
                        currentUserId = rs.getString("id");
                    }
                    rs.close();
                } catch (SQLException e) {
                    log.error("获取当前用户ID失败: {}", e.getMessage());
                }

                // 查询自己创建的管理员
                try {
                    String sql = "SELECT * FROM gateway_admin WHERE creator = ? ORDER BY id";
                    ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(sql, currentUserId);
                    while (rs.next()) {
                        GatewayAdmin admin = new GatewayAdmin();
                        admin.setUsername(rs.getString("username"));
                        admin.setRole(rs.getString("role"));
                        admin.setEnabled(rs.getBoolean("enabled"));
                        admin.setCreator(rs.getString("creator"));
                        Timestamp createTime = rs.getTimestamp("create_time");
                        if (createTime != null) {
                            admin.setCreateTime(createTime.toLocalDateTime());
                        }
                        Timestamp lastLoginTime = rs.getTimestamp("last_login_time");
                        if (lastLoginTime != null) {
                            admin.setLastLoginTime(lastLoginTime.toLocalDateTime());
                        }
                        admins.add(admin);
                    }
                    rs.close();
                } catch (SQLException e) {
                    log.error("获取创建的管理员失败: {}", e.getMessage());
                }
            }

            List<Map<String, Object>> adminList = new ArrayList<>();
            for (GatewayAdmin admin : admins) {
                Map<String, Object> adminMap = new HashMap<>();
                adminMap.put("username", admin.getUsername());
                adminMap.put("role", admin.getRole());
                adminMap.put("enabled", admin.isEnabled());
                adminMap.put("creator", admin.getCreator());
                adminMap.put("createTime", admin.getCreateTime());
                adminMap.put("lastLoginTime", admin.getLastLoginTime());
                adminList.add(adminMap);
            }

            response.put("success", true);
            response.put("admins", adminList);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("获取管理员列表失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "获取管理员列表失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 更新管理员信息
     */
    @PutMapping("/admins/{username}")
    public ResponseEntity<Map<String, Object>> updateAdmin(
            @PathVariable String username,
            @RequestBody Map<String, String> request,
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);

            // 获取当前用户ID
            String currentUserId = null;
            ResultSet rs = DatabaseManager.executeQuery(
                "SELECT id FROM gateway_admin WHERE username = ?", currentUsername);
            if (rs.next()) {
                currentUserId = rs.getString("id");
            }
            rs.close();

            // 获取目标管理员信息
            GatewayAdmin targetAdmin = adminService.getByUsername(username);
            if (targetAdmin == null) {
                response.put("success", false);
                response.put("message", "管理员不存在");
                return ResponseEntity.status(404).body(response);
            }

            // 检查权限：只能编辑自己和自己创建的管理员
            boolean isSelf = currentUsername.equals(username);
            boolean isCreator = currentUserId != null && currentUserId.equals(targetAdmin.getCreator());
            if (!isSelf && !isCreator) {
                response.put("success", false);
                response.put("message", "权限不足：只能编辑自己和自己创建的管理员");
                return ResponseEntity.status(403).body(response);
            }

            // 检查是否已登录过
            if (isCreator && !isSelf && targetAdmin.getLastLoginTime() != null) {
                response.put("success", false);
                response.put("message", "不能编辑：该管理员已登录过");
                return ResponseEntity.status(403).body(response);
            }

            String password = request.get("password");
            String newUsername = request.get("username");
            // 角色不可修改

            adminService.updateAdmin(username, newUsername, password, null, null);

            response.put("success", true);
            response.put("message", "管理员更新成功");
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("更新管理员失败: username={}, error={}", username, e.getMessage());
            response.put("success", false);
            response.put("message", "更新管理员失败: " + e.getMessage());
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 删除管理员
     */
    @DeleteMapping("/admins/{username}")
    public ResponseEntity<Map<String, Object>> deleteAdmin(
            @PathVariable String username,
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);

            // 不能删除自己
            if (currentUsername.equals(username)) {
                response.put("success", false);
                response.put("message", "不能删除自己的账户");
                return ResponseEntity.status(403).body(response);
            }

            // 获取当前用户ID
            String currentUserId = null;
            ResultSet rs = DatabaseManager.executeQuery(
                "SELECT id FROM gateway_admin WHERE username = ?", currentUsername);
            if (rs.next()) {
                currentUserId = rs.getString("id");
            }
            rs.close();

            // 获取目标管理员信息
            GatewayAdmin targetAdmin = adminService.getByUsername(username);
            if (targetAdmin == null) {
                response.put("success", false);
                response.put("message", "管理员不存在");
                return ResponseEntity.status(404).body(response);
            }

            // 检查权限：只能删除自己创建的管理员
            if (!currentUserId.equals(targetAdmin.getCreator())) {
                response.put("success", false);
                response.put("message", "权限不足：只能删除自己创建的管理员");
                return ResponseEntity.status(403).body(response);
            }

            // 检查是否有子管理员
            rs = DatabaseManager.executeQuery(
                "SELECT COUNT(*) FROM gateway_admin WHERE creator = ?", targetAdmin.getId());
            if (rs.next() && rs.getInt(1) > 0) {
                response.put("success", false);
                response.put("message", "不能删除：该管理员创建了其他管理员");
                rs.close();
                return ResponseEntity.status(409).body(response);
            }
            rs.close();

            // 检查超级管理员数量
            if ("SUPER_ADMIN".equals(targetAdmin.getRole())) {
                rs = DatabaseManager.executeQuery(
                    "SELECT COUNT(*) FROM gateway_admin WHERE role = 'SUPER_ADMIN' AND enabled = 1");
                if (rs.next() && rs.getInt(1) <= 1) {
                    response.put("success", false);
                    response.put("message", "不能删除：至少需要保留一个超级管理员");
                    rs.close();
                    return ResponseEntity.status(409).body(response);
                }
                rs.close();
            }

            adminService.deleteAdmin(username);

            response.put("success", true);
            response.put("message", "管理员删除成功");
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("删除管理员失败: username={}, error={}", username, e.getMessage());
            response.put("success", false);
            response.put("message", "删除管理员失败: " + e.getMessage());
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 获取超级管理员令牌
     */
    @GetMapping("/super-token")
    public ResponseEntity<Map<String, Object>> getSuperAdminToken(
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);
            String role = JwtUtils.getRoleFromToken(token);

            // 只有超级管理员可以获取令牌
            if (!"SUPER_ADMIN".equals(role)) {
                response.put("success", false);
                response.put("message", "只有超级管理员才能获取令牌");
                return ResponseEntity.status(403).body(response);
            }

            String superToken = adminService.getSuperAdminToken();

            response.put("success", true);
            response.put("token", superToken);
            response.put("expiresIn", JwtUtils.getAccessTokenExpiration() / 1000);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("获取超级管理员令牌失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "获取令牌失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 刷新超级管理员令牌
     */
    @PostMapping("/super-token/refresh")
    public ResponseEntity<Map<String, Object>> refreshSuperAdminToken(
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);
            String role = JwtUtils.getRoleFromToken(token);

            // 只有超级管理员可以刷新令牌
            if (!"SUPER_ADMIN".equals(role)) {
                response.put("success", false);
                response.put("message", "只有超级管理员才能刷新令牌");
                return ResponseEntity.status(403).body(response);
            }

            adminService.refreshSuperAdminToken();
            String superToken = adminService.getSuperAdminToken();

            response.put("success", true);
            response.put("message", "令牌刷新成功");
            response.put("token", superToken);
            response.put("expiresIn", JwtUtils.getAccessTokenExpiration() / 1000);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("刷新超级管理员令牌失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "刷新令牌失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 获取管理员基本信息
     * 用于命令行和脚本显示
     */
    @GetMapping("/info")
    public ResponseEntity<Map<String, Object>> getAdminInfo() {
        Map<String, Object> response = new HashMap<>();

        try {
            // 获取超级管理员信息
            GatewayAdmin admin = adminService.getByUsername("admin");
            if (admin != null) {
                // 确保令牌存在
                String token = adminService.getSuperAdminToken();

                Map<String, Object> adminInfo = new HashMap<>();
                adminInfo.put("username", admin.getUsername());
                adminInfo.put("role", admin.getRole());
                // 安全：本接口返回的是“超级管理员”的令牌与密钥，历史实现直接回传明文，
                // 任何持有普通管理员令牌的调用者都能借此提权为超级管理员。
                // 这里只返回不可逆指纹用于排障核对，明文凭据不再通过接口下发。
                adminInfo.put("tokenFingerprint", SensitiveDataMasker.fingerprint(token));
                adminInfo.put("secretKeyFingerprint", SensitiveDataMasker.fingerprint(admin.getSecretKey()));

                response.put("success", true);
                response.put("admin", adminInfo);
                return ResponseEntity.ok(response);
            } else {
                response.put("success", false);
                response.put("message", "管理员不存在");
                return ResponseEntity.status(404).body(response);
            }
        } catch (Exception e) {
            log.warn("获取管理员信息失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "获取管理员信息失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 获取角色类型列表
     */
    @GetMapping("/role-types")
    public ResponseEntity<Map<String, Object>> getRoleTypes(
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String role = JwtUtils.getRoleFromToken(token);

            // 验证权限
            if (!"SUPER_ADMIN".equals(role)) {
                response.put("success", false);
                response.put("message", "只有超级管理员才能查看角色类型");
                return ResponseEntity.status(403).body(response);
            }

            // 从数据库获取角色类型
            List<Map<String, Object>> roleTypes = new ArrayList<>();
            try {
                String sql = "SELECT role_code, role_name, min_count, max_count, description FROM gateway_role_types WHERE status = 1";
                ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(sql);
                while (rs.next()) {
                    Map<String, Object> roleType = new HashMap<>();
                    roleType.put("roleCode", rs.getString("role_code"));
                    roleType.put("roleName", rs.getString("role_name"));
                    roleType.put("minCount", rs.getInt("min_count"));
                    roleType.put("maxCount", rs.getInt("max_count"));
                    roleType.put("description", rs.getString("description"));
                    roleTypes.add(roleType);
                }
                rs.close();
                
                // 如果数据库中没有角色类型数据，返回默认角色类型
                if (roleTypes.isEmpty()) {
                    roleTypes = getDefaultRoleTypes();
                }
            } catch (SQLException e) {
                log.error("获取角色类型失败: {}", e.getMessage());
                // 如果数据库查询失败，返回默认角色类型
                roleTypes = getDefaultRoleTypes();
            }

            response.put("success", true);
            response.put("roleTypes", roleTypes);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("获取角色类型失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "获取角色类型失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 获取单个管理员详细信息
     */
    @GetMapping("/admins/{username}")
    public ResponseEntity<Map<String, Object>> getAdminDetail(
            @PathVariable String username,
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);
            String currentRole = JwtUtils.getRoleFromToken(token);

            // 验证权限：只有超级管理员或管理员自己可以查看
            if (!"SUPER_ADMIN".equals(currentRole) && !currentUsername.equals(username)) {
                response.put("success", false);
                response.put("message", "权限不足");
                return ResponseEntity.status(403).body(response);
            }

            // 从数据库获取管理员信息
            GatewayAdmin admin = adminService.getByUsername(username);
            if (admin == null) {
                response.put("success", false);
                response.put("message", "管理员不存在");
                return ResponseEntity.status(404).body(response);
            }

            // 构建响应数据
            Map<String, Object> adminInfo = new HashMap<>();
            adminInfo.put("username", admin.getUsername());
            adminInfo.put("role", admin.getRole());
            adminInfo.put("enabled", admin.isEnabled());
            adminInfo.put("createTime", admin.getCreateTime());
            adminInfo.put("creator", "系统"); // 暂时使用默认值
            adminInfo.put("lastLoginTime", admin.getLastLoginTime());
            
            // 检查管理员是否登录过
            boolean hasLoggedIn = admin.getLastLoginTime() != null;
            
            // 权限检查：
            // 1. 管理员自己可以查看自己的令牌
            // 2. 超级管理员可以查看未登录过的管理员的令牌
            if (currentUsername.equals(admin.getUsername()) || ("SUPER_ADMIN".equals(currentRole) && !hasLoggedIn)) {
                adminInfo.put("token", admin.getToken());
            }
            
            // 只有管理员自己可以查看密钥
            if (currentUsername.equals(admin.getUsername())) {
                adminInfo.put("secretKey", admin.getSecretKey());
            }

            response.put("success", true);
            response.put("admin", adminInfo);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("获取管理员信息失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "获取管理员信息失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 刷新管理员令牌
     */
    @PostMapping("/admins/{username}/refresh-token")
    public ResponseEntity<Map<String, Object>> refreshAdminToken(
            @PathVariable String username,
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);
            String currentRole = JwtUtils.getRoleFromToken(token);

            // 从数据库获取管理员信息
            GatewayAdmin admin = adminService.getByUsername(username);
            if (admin == null) {
                response.put("success", false);
                response.put("message", "管理员不存在");
                return ResponseEntity.status(404).body(response);
            }

            // 检查管理员是否登录过
            boolean hasLoggedIn = admin.getLastLoginTime() != null;

            // 验证权限：
            // 1. 管理员自己可以刷新自己的令牌
            // 2. 超级管理员可以刷新未登录过的管理员的令牌
            if (!currentUsername.equals(username) && !("SUPER_ADMIN".equals(currentRole) && !hasLoggedIn)) {
                response.put("success", false);
                response.put("message", "权限不足：只能刷新自己的令牌或未登录过的管理员令牌");
                return ResponseEntity.status(403).body(response);
            }

            // 生成新令牌
            String accessToken = JwtUtils.generateAccessToken(admin.getUsername(), admin.getRole());
            String refreshToken = JwtUtils.generateRefreshToken(admin.getUsername());
            
            // 更新管理员令牌
            admin.setToken(accessToken);
            // 更新数据库中的令牌
            try {
                String sql = "UPDATE gateway_admin SET token = ? WHERE username = ?";
                com.elr.gateway.persistence.DatabaseManager.executeUpdate(sql, accessToken, admin.getUsername());
            } catch (SQLException e) {
                log.error("更新管理员令牌失败: {}", e.getMessage());
                response.put("success", false);
                response.put("message", "更新令牌失败");
                return ResponseEntity.status(500).body(response);
            }

            response.put("success", true);
            response.put("message", "令牌刷新成功");
            response.put("token", accessToken);
            response.put("refreshToken", refreshToken);
            response.put("expiresIn", TOKEN_EXPIRATION);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("刷新管理员令牌失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "刷新令牌失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 重新生成管理员密钥
     */
    @PostMapping("/admins/{username}/regenerate-secret")
    public ResponseEntity<Map<String, Object>> regenerateAdminSecret(
            @PathVariable String username,
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);
            String currentRole = JwtUtils.getRoleFromToken(token);

            // 验证权限：只有管理员自己可以重新生成自己的密钥
            if (!currentUsername.equals(username)) {
                response.put("success", false);
                response.put("message", "权限不足：只能重新生成自己的密钥");
                return ResponseEntity.status(403).body(response);
            }

            // 从数据库获取管理员信息
            GatewayAdmin admin = adminService.getByUsername(username);
            if (admin == null) {
                response.put("success", false);
                response.put("message", "管理员不存在");
                return ResponseEntity.status(404).body(response);
            }

            // 生成新密钥
            String newSecretKey = com.elr.gateway.persistence.EncryptionUtils.generateAESKey();
            
            // 更新管理员密钥
            admin.setSecretKey(newSecretKey);
            // 更新数据库中的密钥
            try {
                String sql = "UPDATE gateway_admin SET secret_key = ? WHERE username = ?";
                com.elr.gateway.persistence.DatabaseManager.executeUpdate(sql, newSecretKey, admin.getUsername());
            } catch (SQLException e) {
                log.error("更新管理员密钥失败: {}", e.getMessage());
                response.put("success", false);
                response.put("message", "更新密钥失败");
                return ResponseEntity.status(500).body(response);
            }

            response.put("success", true);
            response.put("message", "密钥重新生成成功");
            response.put("secretKey", newSecretKey);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("重新生成管理员密钥失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "重新生成密钥失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 获取页面管理配置
     */
    @GetMapping("/page-config")
    public ResponseEntity<Map<String, Object>> getPageConfig(
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String username = JwtUtils.getUsernameFromToken(token);

            // 获取页面管理配置
            Map<String, Object> pageConfig = pageManagerService.getPageConfig(username);
            
            if (pageConfig.containsKey("success") && (boolean) pageConfig.get("success")) {
                return ResponseEntity.ok(pageConfig);
            } else {
                response.put("success", false);
                response.put("message", "获取页面配置失败");
                return ResponseEntity.status(500).body(response);
            }

        } catch (Exception e) {
            log.warn("获取页面配置失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "获取页面配置失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 获取当前管理员创建的路由管理员
     */
    @GetMapping("/admins/created-by-me")
    public ResponseEntity<Map<String, Object>> getAdminsCreatedByMe(
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentUsername = JwtUtils.getUsernameFromToken(token);
            String currentRole = JwtUtils.getRoleFromToken(token);

            // 只有微服务管理员和超级管理员可以查看自己创建的管理员
            if (!"SERVICE_ADMIN".equals(currentRole) && !"SUPER_ADMIN".equals(currentRole)) {
                response.put("success", false);
                response.put("message", "权限不足");
                return ResponseEntity.status(403).body(response);
            }

            // 获取当前用户的ID
            String currentUserId = null;
            try {
                ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(
                    "SELECT id FROM gateway_admin WHERE username = ?", currentUsername);
                if (rs.next()) {
                    currentUserId = rs.getString("id");
                }
                rs.close();
            } catch (SQLException e) {
                log.error("获取当前用户ID失败: {}", e.getMessage());
            }

            if (currentUserId == null) {
                response.put("success", false);
                response.put("message", "获取用户信息失败");
                return ResponseEntity.status(500).body(response);
            }

            // 从数据库获取当前管理员创建的路由管理员
            List<GatewayAdmin> admins = new ArrayList<>();
            try {
                String sql = "SELECT * FROM gateway_admin WHERE creator = ? AND role = 'ROUTE_ADMIN' AND enabled = 1";
                ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(sql, currentUserId);
                while (rs.next()) {
                    GatewayAdmin admin = new GatewayAdmin();
                    admin.setUsername(rs.getString("username"));
                    admin.setRole(rs.getString("role"));
                    admin.setEnabled(rs.getBoolean("enabled"));
                    admin.setCreator(rs.getString("creator"));
                    Timestamp createTime = rs.getTimestamp("create_time");
                    if (createTime != null) {
                        admin.setCreateTime(createTime.toLocalDateTime());
                    }
                    Timestamp lastLoginTime = rs.getTimestamp("last_login_time");
                    if (lastLoginTime != null) {
                        admin.setLastLoginTime(lastLoginTime.toLocalDateTime());
                    }
                    admins.add(admin);
                }
                rs.close();
            } catch (SQLException e) {
                log.error("获取创建的管理员失败: {}", e.getMessage());
            }

            List<Map<String, Object>> adminList = new ArrayList<>();
            for (GatewayAdmin admin : admins) {
                Map<String, Object> adminMap = new HashMap<>();
                adminMap.put("username", admin.getUsername());
                adminMap.put("role", admin.getRole());
                adminMap.put("enabled", admin.isEnabled());
                adminMap.put("creator", admin.getCreator());
                adminMap.put("createTime", admin.getCreateTime());
                adminMap.put("lastLoginTime", admin.getLastLoginTime());
                adminList.add(adminMap);
            }

            response.put("success", true);
            response.put("admins", adminList);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("获取创建的管理员失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "获取创建的管理员失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 检查管理员会话状态
     * 用于登录页面判断是否需要提供令牌
     */
    @PostMapping("/check-session")
    public ResponseEntity<Map<String, Object>> checkSession(
            @RequestBody Map<String, String> request) {

        Map<String, Object> response = new HashMap<>();

        try {
            String username = request.get("username");

            if (username == null || username.trim().isEmpty()) {
                response.put("success", false);
                response.put("message", "用户名不能为空");
                return ResponseEntity.badRequest().body(response);
            }

            // 查询管理员
            GatewayAdmin admin = adminService.getByUsername(username);
            if (admin == null) {
                response.put("success", false);
                response.put("message", "管理员不存在");
                return ResponseEntity.badRequest().body(response);
            }

            // 检查是否有会话期（使用SessionManager检查）
            boolean hasSession = sessionManager.hasSession(username);

            response.put("success", true);
            response.put("hasSession", hasSession);
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("检查会话状态失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "检查会话状态失败");
            return ResponseEntity.status(500).body(response);
        }
    }

    /**
     * 获取默认角色类型
     */
    private List<Map<String, Object>> getDefaultRoleTypes() {
        List<Map<String, Object>> roleTypes = new ArrayList<>();
        
        Map<String, Object> superAdmin = new HashMap<>();
        superAdmin.put("roleCode", "SUPER_ADMIN");
        superAdmin.put("roleName", "超级管理员");
        superAdmin.put("minCount", 1);
        superAdmin.put("maxCount", 2);
        superAdmin.put("description", "拥有网关所有权限，可以管理环境、微服务、调用对象和路由");
        roleTypes.add(superAdmin);
        
        Map<String, Object> serviceAdmin = new HashMap<>();
        serviceAdmin.put("roleCode", "SERVICE_ADMIN");
        serviceAdmin.put("roleName", "微服务管理员");
        serviceAdmin.put("minCount", 0);
        serviceAdmin.put("maxCount", 5);
        serviceAdmin.put("description", "由超级管理员指定，管理指定微服务的调用对象和路由");
        roleTypes.add(serviceAdmin);
        
        Map<String, Object> routeAdmin = new HashMap<>();
        routeAdmin.put("roleCode", "ROUTE_ADMIN");
        routeAdmin.put("roleName", "路由管理员");
        routeAdmin.put("minCount", 1);
        routeAdmin.put("maxCount", 10);
        routeAdmin.put("description", "由超级管理员或微服务管理员指定，管理路由");
        roleTypes.add(routeAdmin);
        
        return roleTypes;
    }

    // ==================== 私有辅助方法 ====================

    /**
     * 处理令牌登录
     */
    private ResponseEntity<Map<String, Object>> handleTokenLogin(
            String token, String clientIp, Map<String, Object> response) {

        try {
            // 验证令牌
            if (JwtUtils.isTokenExpired(token)) {
                response.put("success", false);
                response.put("message", "令牌已过期");
                response.put("code", "TOKEN_EXPIRED");
                return ResponseEntity.status(401).body(response);
            }

            String username = JwtUtils.getUsernameFromToken(token);
            String role = JwtUtils.getRoleFromToken(token);

            // 验证用户
            GatewayAdmin admin = adminService.getByUsername(username);
            if (admin == null || !admin.isEnabled()) {
                response.put("success", false);
                response.put("message", "账户不存在或已被禁用");
                response.put("code", "ACCOUNT_DISABLED");
                return ResponseEntity.status(401).body(response);
            }

            log.info("令牌登录成功: username={}, IP={}", username, clientIp);

            // 生成新令牌
            String newAccessToken = JwtUtils.generateAccessToken(admin.getUsername(), admin.getRole());
            String newRefreshToken = JwtUtils.generateRefreshToken(admin.getUsername());

            response.put("success", true);
            response.put("message", "登录成功");
            response.put("username", admin.getUsername());
            response.put("role", admin.getRole());
            response.put("token", newAccessToken);
            response.put("refreshToken", newRefreshToken);
            response.put("expiresIn", TOKEN_EXPIRATION);
            response.put("tokenType", "Bearer");

            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.warn("令牌登录失败: IP={}, error={}", clientIp, e.getMessage());
            response.put("success", false);
            response.put("message", "令牌无效");
            response.put("code", "TOKEN_INVALID");
            return ResponseEntity.status(401).body(response);
        }
    }

    /**
     * 获取客户端 IP 地址（可信代理感知，防止请求头伪造绕过风控）。
     */
    private String getClientIp(ServerHttpRequest request) {
        java.util.List<String> cached = trustedProxies;
        if (cached == null) {
            cached = ClientIpResolver.parse(trustedProxiesConfig);
            trustedProxies = cached;
        }
        return ClientIpResolver.resolve(request, cached);
    }

    /**
     * 验证请求来源（简单的CSRF防护）
     */
    private boolean validateRequestOrigin(ServerHttpRequest request) {
        log.info("开始验证请求来源...");
        // 检查Referer头
        String referer = request.getHeaders().getFirst("Referer");
        log.info("Referer: {}", referer);
        if (referer != null && !referer.isEmpty()) {
            // 验证Referer是否来自信任的域名
            String trustedDomains = "localhost,127.0.0.1";
            log.info("检查Referer是否来自信任域名: {}", trustedDomains);
            for (String domain : trustedDomains.split(",")) {
                if (referer.contains(domain)) {
                    log.info("Referer包含信任域名 {}，验证通过", domain);
                    return true;
                }
            }
        }

        // 对于API请求，也接受不带Referer的请求（移动端等）
        // 但记录日志以便审计
        String userAgent = request.getHeaders().getFirst("User-Agent");
        log.info("User-Agent: {}", userAgent);
        if (userAgent != null && userAgent.contains("Java/")) {
            // 来自服务端的内部调用
            log.info("检测到Java User-Agent，来自服务端内部调用，验证通过");
            return true;
        }

        // 默认允许，但在生产环境中应该更严格
        log.info("请求来源验证默认通过");
        return true;
    }

    /**
     * 验证输入是否包含非法字符
     */
    private boolean isValidInput(String input) {
        if (input == null || input.isEmpty()) {
            return true;
        }
        // 禁止的字符模式
        String[] dangerousPatterns = {
            "<script", "</script", "javascript:", "onerror=", "onclick=",
            "union select", "union insert", "union delete", "union update",
            "' or '1'='1", "admin'--", "admin'#"
        };

        String lowerInput = input.toLowerCase();
        for (String pattern : dangerousPatterns) {
            if (lowerInput.contains(pattern)) {
                return false;
            }
        }
        return true;
    }

    /**
     * 记录登录失败
     */
    private void recordLoginFailure(String ip, String username) {
        Instant now = Instant.now();

        // 记录IP失败
        LoginAttempt ipAttempt = ipAttempts.computeIfAbsent(ip, k -> new LoginAttempt());
        if (ipAttempt.firstAttempt == null ||
                now.isAfter(ipAttempt.firstAttempt.plusSeconds(LOGIN_ATTEMPT_WINDOW * 60L))) {
            ipAttempt.count = 1;
            ipAttempt.firstAttempt = now;
        } else {
            ipAttempt.count++;
        }
        ipAttempt.lastAttempt = now;

        // 记录用户名失败
        LoginAttempt usernameAttempt = usernameAttempts.computeIfAbsent(username, k -> new LoginAttempt());
        if (usernameAttempt.firstAttempt == null ||
                now.isAfter(usernameAttempt.firstAttempt.plusSeconds(LOGIN_ATTEMPT_WINDOW * 60L))) {
            usernameAttempt.count = 1;
            usernameAttempt.firstAttempt = now;
        } else {
            usernameAttempt.count++;
        }
        usernameAttempt.lastAttempt = now;
    }

    /**
     * 清除登录失败记录
     */
    private void clearLoginAttempts(String ip, String username) {
        ipAttempts.remove(ip);
        usernameAttempts.remove(username);
    }

    /**
     * 检查IP是否被封锁
     */
    private boolean isIpBlocked(String ip) {
        LoginAttempt attempt = ipAttempts.get(ip);
        if (attempt == null) {
            return false;
        }
        if (attempt.count >= MAX_LOGIN_ATTEMPTS) {
            if (attempt.lastAttempt != null) {
                Instant lockoutEnd = attempt.lastAttempt.plusSeconds(LOCKOUT_DURATION * 60L);
                if (Instant.now().isBefore(lockoutEnd)) {
                    return true;
                } else {
                    // 封锁已过期，清除记录
                    ipAttempts.remove(ip);
                }
            }
        }
        return false;
    }

    /**
     * 检查用户名是否被封锁
     */
    private boolean isUsernameBlocked(String username) {
        LoginAttempt attempt = usernameAttempts.get(username);
        if (attempt == null) {
            return false;
        }
        if (attempt.count >= MAX_LOGIN_ATTEMPTS) {
            if (attempt.lastAttempt != null) {
                Instant lockoutEnd = attempt.lastAttempt.plusSeconds(LOCKOUT_DURATION * 60L);
                if (Instant.now().isBefore(lockoutEnd)) {
                    return true;
                } else {
                    // 封锁已过期，清除记录
                    usernameAttempts.remove(username);
                }
            }
        }
        return false;
    }

    /**
     * 获取锁定剩余时间（秒）
     */
    private int getLockoutRemainingTime(LoginAttempt attempt) {
        if (attempt == null || attempt.lastAttempt == null) {
            return 0;
        }
        Instant lockoutEnd = attempt.lastAttempt.plusSeconds(LOCKOUT_DURATION * 60L);
        long remaining = lockoutEnd.getEpochSecond() - Instant.now().getEpochSecond();
        return (int) Math.max(0, remaining);
    }

    /**
     * 清理过期的登录尝试记录
     */
    private void cleanExpiredAttempts() {
        Instant cutoff = Instant.now().minusSeconds(LOGIN_ATTEMPT_WINDOW * 60L * 2);

        ipAttempts.entrySet().removeIf(entry ->
                entry.getValue().firstAttempt != null &&
                        entry.getValue().firstAttempt.isBefore(cutoff));

        usernameAttempts.entrySet().removeIf(entry ->
                entry.getValue().firstAttempt != null &&
                        entry.getValue().firstAttempt.isBefore(cutoff));
    }

    /**
     * 登录尝试记录内部类
     */
    private static class LoginAttempt {
        int count = 0;
        Instant firstAttempt;
        Instant lastAttempt;
    }

    /**
     * 修复管理员创建者数据
     * 用于修复数据库中creator字段为空的管理员数据
     * 逻辑：先查询出两个超级管理员（admin和x54sir），然后用这些ID来更新其他管理员的creator字段
     */
    @PostMapping("/fix-creator-data")
    public ResponseEntity<Map<String, Object>> fixCreatorData(
            @RequestHeader(value = "Authorization", required = false) String authHeader) {

        Map<String, Object> response = new HashMap<>();

        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            response.put("success", false);
            response.put("message", "未提供认证令牌");
            return ResponseEntity.status(401).body(response);
        }

        try {
            String token = authHeader.substring(7);
            String currentRole = JwtUtils.getRoleFromToken(token);

            // 只有超级管理员可以修复数据
            if (!"SUPER_ADMIN".equals(currentRole)) {
                response.put("success", false);
                response.put("message", "只有超级管理员才能修复数据");
                return ResponseEntity.status(403).body(response);
            }

            // 先查询出两个超级管理员的ID
            Map<String, String> superAdmins = new HashMap<>();
            ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(
                "SELECT id, username FROM gateway_admin WHERE role = 'SUPER_ADMIN'");
            while (rs.next()) {
                superAdmins.put(rs.getString("username"), rs.getString("id"));
            }
            rs.close();

            String adminId = superAdmins.get("admin");
            String x54sirId = superAdmins.get("x54sir");

            // 更新admin的creator为system（第一个管理员）
            int adminUpdated = com.elr.gateway.persistence.DatabaseManager.executeUpdate(
                "UPDATE gateway_admin SET creator = 'system' WHERE username = 'admin'");

            // 根据创建关系更新creator字段
            // admin创建的：x54sir（超级管理员）
            int x54sirUpdated = 0;
            if (x54sirId != null && adminId != null) {
                x54sirUpdated = com.elr.gateway.persistence.DatabaseManager.executeUpdate(
                    "UPDATE gateway_admin SET creator = ? WHERE username = 'x54sir'", adminId);
            }

            // x54sir创建的：x54sirtest和x54sirtest12
            int testUpdated = 0;
            if (x54sirId != null) {
                testUpdated = com.elr.gateway.persistence.DatabaseManager.executeUpdate(
                    "UPDATE gateway_admin SET creator = ? WHERE username IN ('x54sirtest', 'x54sirtest12')", x54sirId);
            }

            log.info("修复管理员创建者数据完成: admin={}, x54sir={}, test={}", adminUpdated, x54sirUpdated, testUpdated);

            response.put("success", true);
            response.put("message", "数据修复成功");
            response.put("details", Map.of(
                "admin", adminUpdated,
                "x54sir", x54sirUpdated,
                "x54sirtest+x54sirtest12", testUpdated,
                "adminId", adminId != null ? adminId : "not found",
                "x54sirId", x54sirId != null ? x54sirId : "not found"
            ));
            return ResponseEntity.ok(response);

        } catch (Exception e) {
            log.error("修复管理员创建者数据失败: error={}", e.getMessage());
            response.put("success", false);
            response.put("message", "数据修复失败: " + e.getMessage());
            return ResponseEntity.status(500).body(response);
        }
    }
}
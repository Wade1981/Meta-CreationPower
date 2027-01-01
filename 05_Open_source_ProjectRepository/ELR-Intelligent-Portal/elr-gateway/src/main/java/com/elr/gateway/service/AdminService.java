package com.elr.gateway.service;

import com.elr.gateway.entity.GatewayAdmin;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.persistence.EncryptionUtils;
import com.elr.gateway.persistence.SyncService;
import com.elr.gateway.utils.BCryptPasswordEncoder;
import com.elr.gateway.utils.JwtUtils;
import com.elr.gateway.utils.SensitiveDataMasker;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 管理员服务
 */
@Service
public class AdminService {

    private static final Logger log = LoggerFactory.getLogger(AdminService.class);

    private static final Map<String, GatewayAdmin> admins = new ConcurrentHashMap<>();
    private static final BCryptPasswordEncoder passwordEncoder = new BCryptPasswordEncoder();

    private String superAdminToken;

    public AdminService() {
        // 初始化时从数据库加载管理员数据
        loadAdminsFromDatabase();
        // 如果数据库为空，创建默认超级管理员
        if (admins.isEmpty()) {
            createDefaultAdmin();
        }
    }

    /**
     * 从数据库加载管理员数据
     */
    private void loadAdminsFromDatabase() {
        try {
            String sql = "SELECT * FROM gateway_admin";
            ResultSet rs = DatabaseManager.executeQuery(sql);
            while (rs.next()) {
                String secretKey = rs.getString("secret_key");
                // 如果数据库中没有密钥，自动生成一个
                if (secretKey == null || secretKey.isEmpty()) {
                    secretKey = EncryptionUtils.generateAESKey();
                    // 更新数据库中的密钥
                    try {
                        String updateSql = "UPDATE gateway_admin SET secret_key = ? WHERE id = ?";
                        DatabaseManager.executeUpdate(updateSql, secretKey, rs.getLong("id"));
                        log.info("为管理员 {} 自动生成并更新了密钥", rs.getString("username"));
                    } catch (SQLException ex) {
                        log.error("更新管理员密钥失败: {}", ex.getMessage());
                    }
                }
                
                GatewayAdmin admin = GatewayAdmin.builder()
                        .id(rs.getLong("id"))
                        .username(rs.getString("username"))
                        .password(rs.getString("password"))
                        .token(rs.getString("token"))
                        .secretKey(secretKey)
                        .role(rs.getString("role"))
                        .permissions(rs.getString("permissions"))
                        .enabled(rs.getInt("enabled") == 1)
                        .createTime(rs.getTimestamp("create_time").toLocalDateTime())
                        .updateTime(rs.getTimestamp("update_time").toLocalDateTime())
                        .lastLoginTime(rs.getTimestamp("last_login_time") != null ? 
                            rs.getTimestamp("last_login_time").toLocalDateTime() : null)
                        .build();
                admins.put(admin.getUsername(), admin);
            }
            rs.close();
            log.info("从数据库加载管理员数据完成，共 {} 个管理员", admins.size());
        } catch (SQLException e) {
            log.error("从数据库加载管理员数据失败: {}", e.getMessage());
        }
    }

    /**
     * 创建默认超级管理员
     */
    private void createDefaultAdmin() {
        String secretKey = EncryptionUtils.generateAESKey();
        GatewayAdmin defaultAdmin = GatewayAdmin.builder()
                .id(1L)
                .username("admin")
                .password(passwordEncoder.encode("admin123"))
                .secretKey(secretKey)
                .role("SUPER_ADMIN")
                .enabled(true)
                .createTime(LocalDateTime.now())
                .updateTime(LocalDateTime.now())
                .build();

        // 保存到数据库
        try {
            String sql = "INSERT INTO gateway_admin (username, password, secret_key, role, enabled, create_time, update_time) VALUES (?, ?, ?, ?, ?, ?, ?)";
            int affectedRows = DatabaseManager.executeUpdate(sql, 
                defaultAdmin.getUsername(),
                defaultAdmin.getPassword(),
                defaultAdmin.getSecretKey(),
                defaultAdmin.getRole(),
                defaultAdmin.isEnabled() ? 1 : 0,
                Timestamp.valueOf(defaultAdmin.getCreateTime()),
                Timestamp.valueOf(defaultAdmin.getUpdateTime())
            );
            if (affectedRows > 0) {
                admins.put(defaultAdmin.getUsername(), defaultAdmin);
                log.info("默认超级管理员账号创建成功: admin / admin123");
            }
        } catch (SQLException e) {
            log.error("创建默认管理员失败: {}", e.getMessage());
        }
    }

    public String getSuperAdminToken() {
        if (superAdminToken == null || JwtUtils.isTokenExpired(superAdminToken)) {
            refreshSuperAdminToken();
        }
        return superAdminToken;
    }

    public void refreshSuperAdminToken() {
        GatewayAdmin admin = admins.get("admin");
        if (admin != null) {
            superAdminToken = JwtUtils.generateAccessToken(admin.getUsername(), admin.getRole());
            // 更新数据库中的令牌
            try {
                String sql = "UPDATE gateway_admin SET token = ? WHERE username = ?";
                DatabaseManager.executeUpdate(sql, superAdminToken, admin.getUsername());
                admin.setToken(superAdminToken);
            } catch (SQLException e) {
                log.error("更新超级管理员令牌失败: {}", e.getMessage());
            }
            log.info("========== 超级管理员令牌已刷新 ==========");
            // 安全：令牌属于“拿到即可用”的凭据，只记录不可逆指纹
            log.info("令牌指纹: {}", SensitiveDataMasker.fingerprint(superAdminToken));
            log.info("过期时间: {} 秒", JwtUtils.getAccessTokenExpiration() / 1000);
        }
    }

    public GatewayAdmin register(String username, String password, String role, String creator) {
        if (admins.containsKey(username)) {
            throw new RuntimeException("用户名已存在");
        }

        String secretKey = EncryptionUtils.generateAESKey();
        GatewayAdmin admin = GatewayAdmin.builder()
                .id(System.currentTimeMillis())
                .username(username)
                .password(passwordEncoder.encode(password))
                .secretKey(secretKey)
                .role(role != null ? role : "ADMIN")
                .enabled(true)
                .creator(creator)
                .createTime(LocalDateTime.now())
                .updateTime(LocalDateTime.now())
                .build();

        // 保存到数据库
        try {
            String sql = "INSERT INTO gateway_admin (username, password, secret_key, role, enabled, creator, create_time, update_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?)";
            int affectedRows = DatabaseManager.executeUpdate(sql, 
                admin.getUsername(),
                admin.getPassword(),
                admin.getSecretKey(),
                admin.getRole(),
                admin.isEnabled() ? 1 : 0,
                admin.getCreator(),
                Timestamp.valueOf(admin.getCreateTime()),
                Timestamp.valueOf(admin.getUpdateTime())
            );
            if (affectedRows > 0) {
                admins.put(admin.getUsername(), admin);
                // 添加同步记录
                String syncData = "{\"username\":\"" + admin.getUsername() + "\",\"role\":\"" + admin.getRole() + "\"}";
                String encryptedData = EncryptionUtils.encrypt(syncData, secretKey);
                SyncService.addSyncRecord(SyncService.SyncType.ADD, SyncService.DataType.ADMIN, 
                    admin.getUsername(), encryptedData, secretKey);
                log.info("管理员注册成功: {}, 角色: {}, 创建者: {}", username, role, creator);
                return admin;
            } else {
                throw new RuntimeException("管理员注册失败");
            }
        } catch (SQLException e) {
            log.error("注册管理员失败: {}", e.getMessage());
            throw new RuntimeException("注册失败: " + e.getMessage());
        }
    }

    public GatewayAdmin register(String username, String password) {
        return register(username, password, "ROUTE_ADMIN", null);
    }

    public GatewayAdmin login(String username, String password) {
        GatewayAdmin admin = admins.get(username);
        if (admin == null) {
            throw new RuntimeException("用户名或密码错误");
        }

        if (!admin.isEnabled()) {
            throw new RuntimeException("账号已被禁用");
        }

        if (!passwordEncoder.matches(password, admin.getPassword())) {
            throw new RuntimeException("用户名或密码错误");
        }

        LocalDateTime loginTime = LocalDateTime.now();
        admin.setLastLoginTime(loginTime);

        // 更新数据库中的登录时间
        try {
            String sql = "UPDATE gateway_admin SET last_login_time = ? WHERE username = ?";
            DatabaseManager.executeUpdate(sql, Timestamp.valueOf(loginTime), username);
        } catch (SQLException e) {
            log.error("更新登录时间失败: {}", e.getMessage());
        }

        log.info("管理员登录成功: {}", username);
        return admin;
    }

    public GatewayAdmin getByUsername(String username) {
        return admins.get(username);
    }

    public void logout(String username) {
        log.info("管理员登出: {}", username);
    }

    public boolean exists(String username) {
        return admins.containsKey(username);
    }

    public boolean hasAnyAdmin() {
        return !admins.isEmpty();
    }

    public List<GatewayAdmin> getAllAdmins() {
        // Query directly from database to get the latest data
        List<GatewayAdmin> adminList = new ArrayList<>();
        try {
            String sql = "SELECT * FROM gateway_admin ORDER BY id";
            ResultSet rs = DatabaseManager.executeQuery(sql);
            
            while (rs.next()) {
                GatewayAdmin admin = GatewayAdmin.builder()
                    .id(rs.getLong("id"))
                    .username(rs.getString("username"))
                    .password(rs.getString("password"))
                    .token(rs.getString("token"))
                    .secretKey(rs.getString("secret_key"))
                    .role(rs.getString("role"))
                    .permissions(rs.getString("permissions"))
                    .enabled(rs.getBoolean("enabled"))
                    .creator(rs.getString("creator"))
                    .createTime(rs.getTimestamp("create_time") != null ? rs.getTimestamp("create_time").toLocalDateTime() : null)
                    .updateTime(rs.getTimestamp("update_time") != null ? rs.getTimestamp("update_time").toLocalDateTime() : null)
                    .lastLoginTime(rs.getTimestamp("last_login_time") != null ? rs.getTimestamp("last_login_time").toLocalDateTime() : null)
                    .build();
                    log.info("已经查询到管理员表: {}", admin.getUsername());
                adminList.add(admin);
                
            }
            
             
            rs.close();
        } catch (SQLException e) {
            log.error("从数据库查询管理员列表失败: {}", e.getMessage());
            // Fallback to in-memory cache if database query fails
            return new ArrayList<>(admins.values());
        }
        return adminList;
    }

    public void updateAdmin(String username, String newUsername, String password, String role, Boolean enabled) {
        GatewayAdmin admin = admins.get(username);
        if (admin == null) {
            throw new RuntimeException("管理员不存在");
        }

        LocalDateTime updateTime = LocalDateTime.now();
        admin.setUpdateTime(updateTime);

        // 构建SQL更新语句
        StringBuilder sql = new StringBuilder("UPDATE gateway_admin SET update_time = ?");
        List<Object> params = new ArrayList<>();
        params.add(Timestamp.valueOf(updateTime));

        if (newUsername != null && !newUsername.isEmpty() && !newUsername.equals(username)) {
            admin.setUsername(newUsername);
            sql.append(", username = ?");
            params.add(admin.getUsername());
        }
        if (password != null && !password.isEmpty()) {
            admin.setPassword(passwordEncoder.encode(password));
            sql.append(", password = ?");
            params.add(admin.getPassword());
        }
        if (role != null) {
            admin.setRole(role);
            sql.append(", role = ?");
            params.add(role);
        }
        if (enabled != null) {
            admin.setEnabled(enabled);
            sql.append(", enabled = ?");
            params.add(enabled ? 1 : 0);
        }

        sql.append(" WHERE username = ?");
        params.add(username);

        try {
            int affectedRows = DatabaseManager.executeUpdate(sql.toString(), params.toArray());
            if (affectedRows > 0) {
                // 如果用户名发生变化，更新内存缓存
                if (newUsername != null && !newUsername.isEmpty() && !newUsername.equals(username)) {
                    admins.remove(username);
                    admins.put(newUsername, admin);
                }
                // 添加同步记录
                String syncData = "{\"username\":\"" + admin.getUsername() + "\",\"role\":\"" + admin.getRole() + "\"}";
                String encryptedData = EncryptionUtils.encrypt(syncData, admin.getSecretKey());
                SyncService.addSyncRecord(SyncService.SyncType.UPDATE, SyncService.DataType.ADMIN, 
                    admin.getUsername(), encryptedData, admin.getSecretKey());
                log.info("管理员信息已更新: {} -> {}", username, admin.getUsername());
            }
        } catch (SQLException e) {
            log.error("更新管理员失败: {}", e.getMessage());
            throw new RuntimeException("更新失败: " + e.getMessage());
        }
    }
    
    // 保持向后兼容的方法
    public void updateAdmin(String username, String password, String role, Boolean enabled) {
        updateAdmin(username, null, password, role, enabled);
    }

    public void deleteAdmin(String username) {
        if ("admin".equals(username)) {
            throw new RuntimeException("不能删除超级管理员");
        }

        try {
            String sql = "DELETE FROM gateway_admin WHERE username = ?";
            int affectedRows = DatabaseManager.executeUpdate(sql, username);
            if (affectedRows > 0) {
                GatewayAdmin admin = admins.remove(username);
                if (admin != null) {
                    // 添加同步记录
                    String syncData = "{\"username\":\"" + username + "\"}";
                    String encryptedData = EncryptionUtils.encrypt(syncData, admin.getSecretKey());
                    SyncService.addSyncRecord(SyncService.SyncType.DELETE, SyncService.DataType.ADMIN, 
                        username, encryptedData, admin.getSecretKey());
                }
                log.info("管理员已删除: {}", username);
            } else {
                throw new RuntimeException("管理员不存在");
            }
        } catch (SQLException e) {
            log.error("删除管理员失败: {}", e.getMessage());
            throw new RuntimeException("删除失败: " + e.getMessage());
        }
    }
}

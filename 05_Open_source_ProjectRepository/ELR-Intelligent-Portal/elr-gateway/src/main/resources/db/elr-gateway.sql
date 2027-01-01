-- ===========================================
-- ELR 智能门护 - 网关数据库初始化脚本（参考）
--
-- 说明：
--   1. 本脚本为 MySQL 语法的历史建表参考，运行时并不会被加载执行。
--      实际建表、补列、索引由 SchemaManager（SQLite / PostgreSQL 方言无关）完成。
--   2. 路由、微服务、调用对象、API 密钥均属于部署运行态数据，
--      由管理路由配置端在部署运行时通过配置 API 创建与维护，
--      本脚本不内置任何具体项目（业务系统）的路由与凭证数据。
--   3. 仅保留系统级基础表结构与通用基础数据（身份类型、权限粒度、注册配置）。
-- ===========================================

-- 创建数据库（如果不存在）
CREATE DATABASE IF NOT EXISTS elr_gateway
    DEFAULT CHARACTER SET utf8mb4
    DEFAULT COLLATE utf8mb4_unicode_ci;

USE elr_gateway;

-- ===========================================
-- 1. 身份类型表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_role_types (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    role_code VARCHAR(20) NOT NULL UNIQUE COMMENT '角色代码',
    role_name VARCHAR(50) NOT NULL COMMENT '角色名称',
    min_count INT DEFAULT 0 COMMENT '最小数量',
    max_count INT DEFAULT 999 COMMENT '最大数量',
    description TEXT COMMENT '角色说明',
    permissions JSON NOT NULL COMMENT '权限配置',
    status TINYINT(1) DEFAULT 1 COMMENT '状态',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',

    INDEX idx_role_code (role_code),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='身份类型表';

-- ===========================================
-- 2. 权限粒度表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_permission_granules (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    permission_code VARCHAR(32) NOT NULL UNIQUE COMMENT '权限代码',
    permission_name VARCHAR(100) NOT NULL COMMENT '权限名称',
    module VARCHAR(50) NOT NULL COMMENT '所属模块',
    operation VARCHAR(20) NOT NULL COMMENT '操作类型',
    description TEXT COMMENT '权限描述',
    parent_code VARCHAR(32) COMMENT '父权限代码',
    level INT DEFAULT 1 COMMENT '权限级别',
    status TINYINT(1) DEFAULT 1 COMMENT '状态',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',

    INDEX idx_permission_code (permission_code),
    INDEX idx_module (module),
    INDEX idx_operation (operation),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='权限粒度表';

-- ===========================================
-- 3. 管理员表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_admin (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    username VARCHAR(50) NOT NULL UNIQUE COMMENT '用户名',
    password VARCHAR(255) NOT NULL COMMENT '密码',
    token VARCHAR(500) COMMENT '令牌',
    secret_key VARCHAR(255) NOT NULL COMMENT '密钥',
    role VARCHAR(20) NOT NULL COMMENT '角色',
    permissions TEXT COMMENT '权限列表',
    enabled BOOLEAN DEFAULT 1 COMMENT '是否启用',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    last_login_time TIMESTAMP COMMENT '最后登录时间',

    INDEX idx_username (username),
    INDEX idx_role (role),
    INDEX idx_enabled (enabled)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='管理员表';

-- ===========================================
-- 4. 同步记录表
-- ===========================================
CREATE TABLE IF NOT EXISTS sync_record (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    sync_type VARCHAR(20) NOT NULL COMMENT '同步类型',
    data_type VARCHAR(100) NOT NULL COMMENT '数据类型',
    data_id VARCHAR(100) COMMENT '数据ID',
    sync_data TEXT NOT NULL COMMENT '同步数据',
    sync_status VARCHAR(20) DEFAULT 'PENDING' COMMENT '同步状态',
    secret_key VARCHAR(255) NOT NULL COMMENT '密钥',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    sync_time TIMESTAMP COMMENT '同步时间',

    INDEX idx_sync_type (sync_type),
    INDEX idx_data_type (data_type),
    INDEX idx_sync_status (sync_status),
    INDEX idx_create_time (create_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='同步记录表';

-- ===========================================
-- 5. 路由配置表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_routes (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '路由ID',
    route_id VARCHAR(64) NOT NULL UNIQUE COMMENT '路由唯一标识',
    route_name VARCHAR(128) NOT NULL COMMENT '路由名称',
    service_name VARCHAR(64) NOT NULL COMMENT '目标服务名称',

    -- 服务地址（加密存储）
    service_host VARCHAR(255) NOT NULL COMMENT '目标服务主机地址',
    service_port INT NOT NULL COMMENT '目标服务端口',
    service_path VARCHAR(512) COMMENT '目标服务路径前缀',
    service_url VARCHAR(512) COMMENT '完整服务URL（优先使用）',

    -- 协议和负载均衡
    protocol VARCHAR(16) DEFAULT 'http' COMMENT '协议类型 http/https',
    load_balancer VARCHAR(32) COMMENT '负载均衡策略',

    -- 路由匹配规则
    path_pattern VARCHAR(256) NOT NULL COMMENT '路径匹配模式',
    method_pattern VARCHAR(64) DEFAULT '*' COMMENT 'HTTP方法匹配',
    headers_pattern VARCHAR(512) COMMENT '请求头匹配条件',

    -- 过滤器配置（JSON格式）
    filters JSON COMMENT '过滤器配置列表',
    predicates JSON COMMENT '谓词配置列表',

    -- 认证和限流
    require_auth TINYINT(1) DEFAULT 1 COMMENT '是否需要认证',
    rate_limit INT DEFAULT 0 COMMENT '限流阈值（0表示不限流）',
    whitelist TINYINT(1) DEFAULT 0 COMMENT '是否在白名单',

    -- 状态和优先级
    status TINYINT(1) DEFAULT 1 COMMENT '状态：0禁用 1启用',
    priority INT DEFAULT 100 COMMENT '优先级（数字越小优先级越高）',

    -- 元数据
    description VARCHAR(512) COMMENT '路由描述',
    metadata JSON COMMENT '额外元数据',
    version INT DEFAULT 1 COMMENT '版本号',

    -- 审计字段
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    created_by VARCHAR(64) COMMENT '创建者',
    updated_by VARCHAR(64) COMMENT '更新者',
    deleted TINYINT(1) DEFAULT 0 COMMENT '逻辑删除',

    INDEX idx_route_id (route_id),
    INDEX idx_service_name (service_name),
    INDEX idx_status (status),
    INDEX idx_priority (priority)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='网关路由配置表';

-- ===========================================
-- 6. 路由配置历史表（用于审计和回滚）
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_routes_history (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '历史ID',
    route_id VARCHAR(64) NOT NULL COMMENT '路由标识',
    operation VARCHAR(16) NOT NULL COMMENT '操作类型：CREATE/UPDATE/DELETE',
    before_data JSON COMMENT '操作前数据',
    after_data JSON COMMENT '操作后数据',
    operator VARCHAR(64) COMMENT '操作者',
    operate_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '操作时间',
    remark VARCHAR(512) COMMENT '备注',

    INDEX idx_route_id (route_id),
    INDEX idx_operate_time (operate_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='路由配置历史表';

-- ===========================================
-- 7. API密钥表（网关访问凭证）
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_api_keys (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT 'ID',
    key_id VARCHAR(64) NOT NULL UNIQUE COMMENT '密钥ID',
    key_secret VARCHAR(256) NOT NULL COMMENT '密钥（加密存储）',
    key_name VARCHAR(128) NOT NULL COMMENT '密钥名称',
    service_name VARCHAR(64) COMMENT '关联服务',
    client_type VARCHAR(32) DEFAULT 'miniprogram' COMMENT '客户端类型：miniprogram/app/web',

    -- 权限配置
    permissions JSON COMMENT '允许访问的路由列表',
    ip_whitelist VARCHAR(512) COMMENT 'IP白名单',
    rate_limit INT DEFAULT 100 COMMENT '每分钟请求限流',

    -- 状态
    status TINYINT(1) DEFAULT 1 COMMENT '状态',
    expires_at TIMESTAMP NULL COMMENT '过期时间',

    -- 审计
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    last_used_at TIMESTAMP NULL COMMENT '最后使用时间',
    use_count BIGINT DEFAULT 0 COMMENT '累计使用次数',

    INDEX idx_key_id (key_id),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='网关API密钥表';

-- ===========================================
-- 8. 微服务表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_services (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '服务ID',
    service_id VARCHAR(64) NOT NULL UNIQUE COMMENT '服务唯一标识',
    service_name VARCHAR(128) NOT NULL COMMENT '服务名称',
    service_desc VARCHAR(512) COMMENT '服务描述',
    service_url VARCHAR(255) NOT NULL COMMENT '服务地址',
    service_port INT NOT NULL COMMENT '服务端口',
    protocol VARCHAR(16) DEFAULT 'http' COMMENT '协议类型',
    status TINYINT(1) DEFAULT 1 COMMENT '状态',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',

    INDEX idx_service_id (service_id),
    INDEX idx_service_name (service_name),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='微服务表';

-- ===========================================
-- 9. 调用对象表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_clients (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '客户端ID',
    client_id VARCHAR(64) NOT NULL UNIQUE COMMENT '客户端唯一标识',
    client_name VARCHAR(128) NOT NULL COMMENT '客户端名称',
    client_desc VARCHAR(512) COMMENT '客户端描述',
    client_type VARCHAR(32) DEFAULT 'miniprogram' COMMENT '客户端类型',
    service_id VARCHAR(64) NOT NULL COMMENT '关联服务ID',
    access_token VARCHAR(256) NOT NULL COMMENT '访问令牌',
    token_expiry INT DEFAULT 7 COMMENT '令牌过期时间（天）',
    status TINYINT(1) DEFAULT 1 COMMENT '状态',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',

    INDEX idx_client_id (client_id),
    INDEX idx_service_id (service_id),
    INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='调用对象表';

-- ===========================================
-- 10. 客户端路由表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_client_routes (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT 'ID',
    client_id VARCHAR(64) NOT NULL COMMENT '客户端ID',
    route_id VARCHAR(64) NOT NULL COMMENT '路由ID',
    allowed_methods VARCHAR(64) DEFAULT '*' COMMENT '允许的HTTP方法',
    access_level VARCHAR(20) DEFAULT 'READ' COMMENT '访问级别',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',

    INDEX idx_client_id (client_id),
    INDEX idx_route_id (route_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='客户端路由表';

-- ===========================================
-- 11. 服务注册配置表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_registry_config (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    registry_type VARCHAR(20) NOT NULL COMMENT '注册类型：NACOS / LIGHTWEIGHT',
    nacos_url VARCHAR(255) COMMENT 'Nacos服务地址',
    enabled BOOLEAN DEFAULT TRUE COMMENT '是否启用',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',

    INDEX idx_registry_type (registry_type),
    INDEX idx_enabled (enabled)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='服务注册配置表';

-- ===========================================
-- 系统级基础数据初始化
-- 说明：管理员账号由运行时 AdminService 创建；路由 / 微服务 / 调用对象 / API 密钥
--       由管理端在部署运行时通过配置 API 创建，此处不再预置。
-- ===========================================

-- 初始化身份类型数据
INSERT INTO gateway_role_types (role_code, role_name, min_count, max_count, description, permissions, status) VALUES
('SUPER_ADMIN', '超级管理员', 1, 2, '拥有网关所有权限，可以管理环境、微服务、调用对象和路由',
 '{"environment":{"manage":true},"services":{"add":true,"edit":true,"delete":true,"view":true},"clients":{"add":true,"edit":true,"delete":true,"view":true},"routes":{"add":true,"edit":true,"delete":true,"view":true,"status":true},"admins":{"add":true,"edit":true,"delete":true,"view":true}}', 1),
('SERVICE_ADMIN', '微服务管理员', 0, 999, '由超级管理员指定，管理指定微服务的调用对象和路由',
 '{"services":{"view":true},"clients":{"add":true,"edit":true,"delete":true,"view":true},"routes":{"add":true,"edit":true,"delete":true,"view":true,"status":true}}', 1),
('ROUTE_ADMIN', '路由管理员', 0, 999, '由超级管理员或微服务管理员指定，管理路由',
 '{"routes":{"add":true,"edit":true,"delete":true,"view":true,"status":true}}', 1)
ON DUPLICATE KEY UPDATE
    min_count = VALUES(min_count),
    max_count = VALUES(max_count),
    description = VALUES(description),
    permissions = VALUES(permissions),
    status = VALUES(status);

-- 初始化权限粒度数据
INSERT INTO gateway_permission_granules (permission_code, permission_name, module, operation, description, parent_code, level, status) VALUES
-- 环境管理
('ENV_MANAGE', '环境管理', 'environment', 'manage', '管理网关环境配置', NULL, 1, 1),
('ENV_VIEW', '查看环境', 'environment', 'view', '查看网关环境配置', 'ENV_MANAGE', 2, 1),
('ENV_EDIT', '编辑环境', 'environment', 'edit', '编辑网关环境配置', 'ENV_MANAGE', 2, 1),

-- 微服务管理
('SERVICE_MANAGE', '微服务管理', 'service', 'manage', '管理所有微服务', NULL, 1, 1),
('SERVICE_ADD', '添加微服务', 'service', 'add', '添加新微服务', 'SERVICE_MANAGE', 2, 1),
('SERVICE_EDIT', '编辑微服务', 'service', 'edit', '编辑微服务', 'SERVICE_MANAGE', 2, 1),
('SERVICE_DELETE', '删除微服务', 'service', 'delete', '删除微服务', 'SERVICE_MANAGE', 2, 1),
('SERVICE_VIEW', '查看微服务', 'service', 'view', '查看微服务', 'SERVICE_MANAGE', 2, 1),

-- 调用对象管理
('CLIENT_MANAGE', '调用对象管理', 'client', 'manage', '管理所有调用对象', NULL, 1, 1),
('CLIENT_ADD', '添加调用对象', 'client', 'add', '添加新调用对象', 'CLIENT_MANAGE', 2, 1),
('CLIENT_EDIT', '编辑调用对象', 'client', 'edit', '编辑调用对象', 'CLIENT_MANAGE', 2, 1),
('CLIENT_DELETE', '删除调用对象', 'client', 'delete', '删除调用对象', 'CLIENT_MANAGE', 2, 1),
('CLIENT_VIEW', '查看调用对象', 'client', 'view', '查看调用对象', 'CLIENT_MANAGE', 2, 1),

-- 路由管理
('ROUTE_MANAGE', '路由管理', 'route', 'manage', '管理所有路由', NULL, 1, 1),
('ROUTE_ADD', '添加路由', 'route', 'add', '添加新路由', 'ROUTE_MANAGE', 2, 1),
('ROUTE_EDIT', '编辑路由', 'route', 'edit', '编辑路由', 'ROUTE_MANAGE', 2, 1),
('ROUTE_DELETE', '删除路由', 'route', 'delete', '删除路由', 'ROUTE_MANAGE', 2, 1),
('ROUTE_VIEW', '查看路由', 'route', 'view', '查看路由', 'ROUTE_MANAGE', 2, 1),
('ROUTE_STATUS', '查看路由状态', 'route', 'status', '查看路由状态和异常', 'ROUTE_MANAGE', 2, 1),

-- 管理员管理
('ADMIN_MANAGE', '管理员管理', 'admin', 'manage', '管理所有管理员', NULL, 1, 1),
('ADMIN_ADD', '添加管理员', 'admin', 'add', '添加新管理员', 'ADMIN_MANAGE', 2, 1),
('ADMIN_EDIT', '编辑管理员', 'admin', 'edit', '编辑管理员', 'ADMIN_MANAGE', 2, 1),
('ADMIN_DELETE', '删除管理员', 'admin', 'delete', '删除管理员', 'ADMIN_MANAGE', 2, 1),
('ADMIN_VIEW', '查看管理员', 'admin', 'view', '查看管理员', 'ADMIN_MANAGE', 2, 1)
ON DUPLICATE KEY UPDATE
    permission_name = VALUES(permission_name),
    module = VALUES(module),
    operation = VALUES(operation),
    description = VALUES(description),
    parent_code = VALUES(parent_code),
    level = VALUES(level),
    status = VALUES(status);

-- 初始化服务注册配置数据
INSERT INTO gateway_registry_config (registry_type, nacos_url, enabled) VALUES
('LIGHTWEIGHT', NULL, TRUE)
ON DUPLICATE KEY UPDATE
    nacos_url = VALUES(nacos_url),
    enabled = VALUES(enabled);

-- ===========================================
-- 数据库初始化完成
-- ===========================================

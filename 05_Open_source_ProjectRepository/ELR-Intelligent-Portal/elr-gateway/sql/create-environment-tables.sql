-- ===========================================
-- 网关环境维护系统 - 数据库表结构更新脚本
-- 包含环境维护、同步记录和健康检查相关表
-- ===========================================

-- ===========================================
-- 1. 网关环境维护�?-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_environment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    env_key TEXT UNIQUE NOT NULL COMMENT '环境配置�?,
    env_value TEXT COMMENT '环境配置�?,
    env_type TEXT NOT NULL COMMENT '类型：remote_db, local_db, service_instance, route',
    status INTEGER DEFAULT 0 COMMENT '状态：0-关闭, 1-开�?,
    available INTEGER DEFAULT 0 COMMENT '可用性：0-不可�? 1-可用',
    health_score INTEGER DEFAULT 0 COMMENT '健康分数�?-100',
    last_check_time TIMESTAMP COMMENT '最后检查时�?,
    last_error TEXT COMMENT '最后错误信�?,
    metadata TEXT COMMENT '扩展配置JSON',
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) COMMENT '网关环境配置�?;

-- 添加索引
CREATE INDEX IF NOT EXISTS idx_gateway_environment_env_key ON gateway_environment(env_key);
CREATE INDEX IF NOT EXISTS idx_gateway_environment_env_type ON gateway_environment(env_type);
CREATE INDEX IF NOT EXISTS idx_gateway_environment_status ON gateway_environment(status);

-- ===========================================
-- 2. 同步记录�?-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_sync_record (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sync_type TEXT NOT NULL COMMENT '同步类型：full, incremental',
    data_type TEXT NOT NULL COMMENT '数据类型：service, admin, route, service_instance',
    sync_direction TEXT NOT NULL COMMENT '同步方向：local_to_remote, remote_to_local',
    sync_status TEXT DEFAULT 'pending' COMMENT '同步状态：pending, processing, completed, failed',
    sync_count INTEGER DEFAULT 0 COMMENT '同步记录�?,
    last_sync_time TIMESTAMP COMMENT '最后同步时�?,
    next_sync_time TIMESTAMP COMMENT '下次同步时间',
    sync_config TEXT COMMENT '同步配置JSON',
    error_message TEXT COMMENT '错误信息',
    created_by TEXT COMMENT '创建�?,
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) COMMENT '同步记录�?;

-- 添加索引
CREATE INDEX IF NOT EXISTS idx_gateway_sync_record_data_type ON gateway_sync_record(data_type);
CREATE INDEX IF NOT EXISTS idx_gateway_sync_record_sync_status ON gateway_sync_record(sync_status);
CREATE INDEX IF NOT EXISTS idx_gateway_sync_record_last_sync_time ON gateway_sync_record(last_sync_time);

-- ===========================================
-- 3. 健康检查历史表
-- ===========================================
CREATE TABLE IF NOT EXISTS gateway_health_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    check_type TEXT NOT NULL COMMENT '检查类型：gateway, local_db, service_instance_file, remote_db, service_instance',
    check_item TEXT NOT NULL COMMENT '检查项',
    check_result TEXT NOT NULL COMMENT '检查结果：success, warning, error',
    check_details TEXT COMMENT '检查详情JSON',
    check_duration INTEGER COMMENT '检查耗时（毫秒）',
    error_message TEXT COMMENT '错误信息',
    check_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) COMMENT '健康检查历史表';

-- 添加索引
CREATE INDEX IF NOT EXISTS idx_gateway_health_history_check_type ON gateway_health_history(check_type);
CREATE INDEX IF NOT EXISTS idx_gateway_health_history_check_result ON gateway_health_history(check_result);
CREATE INDEX IF NOT EXISTS idx_gateway_health_history_check_time ON gateway_health_history(check_time);

-- ===========================================
-- 4. 初始化环境配置数�?-- ===========================================
INSERT INTO gateway_environment (env_key, env_value, env_type, status, available, health_score)
VALUES
    ('remote_db_primary', 'jdbc:mysql://localhost:3306/elr_gateway', 'remote_db', 0, 0, 0),
    ('local_db_primary', 'data/elr-gateway_db.odb', 'local_db', 1, 1, 100),
    ('service_instance_file', 'config/gateway-service-instances.json', 'service_instance', 1, 1, 100),
    ('route_config_file', 'config/gateway-routes.json', 'route', 1, 1, 100)
ON CONFLICT(env_key) DO UPDATE SET
    env_value = excluded.env_value,
    status = excluded.status,
    available = excluded.available,
    health_score = excluded.health_score,
    update_time = CURRENT_TIMESTAMP;

-- ===========================================
-- 5. 初始化同步记录数�?-- ===========================================
INSERT INTO gateway_sync_record (sync_type, data_type, sync_direction, sync_status)
VALUES
    ('full', 'service', 'local_to_remote', 'pending'),
    ('full', 'admin', 'local_to_remote', 'pending'),
    ('full', 'route', 'local_to_remote', 'pending'),
    ('full', 'service_instance', 'local_to_remote', 'pending')
ON CONFLICT DO NOTHING;

-- ===========================================
-- 数据库表结构更新完成
-- ===========================================
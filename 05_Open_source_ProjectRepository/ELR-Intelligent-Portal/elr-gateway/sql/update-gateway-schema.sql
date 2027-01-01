-- 更新 gateway_services 表结构
ALTER TABLE gateway_services ADD COLUMN internal_gateway TEXT DEFAULT NULL;
ALTER TABLE gateway_services ADD COLUMN client_count INTEGER DEFAULT 0;
ALTER TABLE gateway_services ADD COLUMN max_access_count INTEGER DEFAULT 1000;
ALTER TABLE gateway_services ADD COLUMN concurrency INTEGER DEFAULT 100;
ALTER TABLE gateway_services ADD COLUMN metadata TEXT DEFAULT NULL;

-- 更新 gateway_routes 表，添加 service_id 字段
ALTER TABLE gateway_routes ADD COLUMN service_id TEXT DEFAULT NULL;

-- 创建服务实例动态记录表
CREATE TABLE IF NOT EXISTS gateway_service_instances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    service_id TEXT NOT NULL,
    service_name TEXT NOT NULL,
    instance_id TEXT NOT NULL,
    ip TEXT NOT NULL,
    port INTEGER NOT NULL,
    health_check_url TEXT DEFAULT NULL,
    max_access_count INTEGER DEFAULT 1000,
    concurrency INTEGER DEFAULT 100,
    status TEXT NOT NULL DEFAULT 'REGISTERED',
    operation_type TEXT NOT NULL,
    operation_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    operation_by TEXT DEFAULT NULL,
    metadata TEXT DEFAULT NULL
);

-- 添加索引
CREATE INDEX IF NOT EXISTS idx_service_instances_service_id ON gateway_service_instances(service_id);
CREATE INDEX IF NOT EXISTS idx_service_instances_instance_id ON gateway_service_instances(instance_id);

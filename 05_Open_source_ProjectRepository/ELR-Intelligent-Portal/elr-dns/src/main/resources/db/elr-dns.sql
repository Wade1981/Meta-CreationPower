-- ELR-DNS Database Schema
-- Create tables if they don't exist

-- Domain configurations table
CREATE TABLE IF NOT EXISTS dns_domain_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_name TEXT NOT NULL UNIQUE,
    ttl INTEGER DEFAULT 3600,
    enabled INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- DNS service instances table
CREATE TABLE IF NOT EXISTS dns_service_instance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_id INTEGER,
    ip_address TEXT NOT NULL,
    port INTEGER NOT NULL,
    weight INTEGER DEFAULT 100,
    health_status INTEGER DEFAULT 1,
    region TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (domain_id) REFERENCES dns_domain_config(id)
);

-- DNS resolution history table
CREATE TABLE IF NOT EXISTS dns_resolution_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_name TEXT NOT NULL,
    client_ip TEXT NOT NULL,
    resolved_ip TEXT NOT NULL,
    resolution_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    response_time INTEGER
);

-- DNS admin users table
CREATE TABLE IF NOT EXISTS dns_admin (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    role TEXT DEFAULT 'admin',
    enabled INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Insert default admin user if not exists
INSERT OR IGNORE INTO dns_admin (username, password, role) VALUES
('admin', '$2a$10$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW', 'super_admin');

-- Create indexes for better performance
CREATE INDEX IF NOT EXISTS idx_domain_name ON dns_domain_config(domain_name);
CREATE INDEX IF NOT EXISTS idx_domain_id ON dns_service_instance(domain_id);
CREATE INDEX IF NOT EXISTS idx_health_status ON dns_service_instance(health_status);
CREATE INDEX IF NOT EXISTS idx_resolution_domain ON dns_resolution_history(domain_name);
CREATE INDEX IF NOT EXISTS idx_resolution_client_ip ON dns_resolution_history(client_ip);
# ELR-DNS Intelligent Resolution Service

## 项目概述

ELR-DNS是启蒙灯塔起源团开发的智能DNS解析服务，作为ELR智能门护系统的第一关，负责域名智能解析和服务发现。

## 核心功能

- **智能DNS解析**：基于地理位置、服务健康状态和负载情况进行智能解析
- **多区域部署**：支持多区域服务实例的智能路由
- **健康检查**：实时监控后端服务的健康状态
- **缓存机制**：内置DNS缓存，提高解析性能
- **API管理**：提供RESTful API进行域名和服务管理

## 技术栈

- **框架**：Spring Boot 3.2
- **数据库**：SQLite
- **语言**：Java 21
- **API**：RESTful

## 项目结构

```
elr-dns/
├── src/
│   ├── main/
│   │   ├── java/com/elr/dns/
│   │   │   ├── config/     # 配置类
│   │   │   ├── controller/  # 控制器
│   │   │   ├── entity/      # 实体类
│   │   │   ├── service/     # 服务类
│   │   │   └── utils/       # 工具类
│   │   └── resources/
│   │       ├── db/          # 数据库脚本
│   │       └── application.yml # 配置文件
├── docs/                    # 文档
├── scripts/                 # 脚本
└── pom.xml                 # Maven配置
```

## 快速开始

### 环境要求

- JDK 21+
- Maven 3.6+

### 编译和运行

1. 编译项目
```bash
mvn clean package -DskipTests
```

2. 运行服务
```bash
java -jar target/elr-dns-1.0.0.jar
```

### API接口

- **解析域名**：GET /api/dns/resolve?domain={domain}
- **获取所有域名**：GET /api/dns/domains
- **添加域名**：POST /api/dns/domains
- **添加服务实例**：POST /api/dns/instances

## 配置说明

配置文件位于 `src/main/resources/application.yml`，主要配置项包括：

- `server.port`：服务端口，默认8082
- `spring.datasource`：数据库配置
- `elr.dns.cache`：缓存配置
- `elr.dns.health-check`：健康检查配置
- `elr.dns.geoip`：地理位置配置

## 健康检查

服务会定期检查后端实例的健康状态，默认每30秒检查一次。健康检查失败的实例会被自动从解析列表中移除。

## 缓存机制

DNS解析结果会被缓存，默认缓存时间为3600秒（1小时）。缓存可以提高解析性能，减少数据库查询。

## 部署建议

- 生产环境建议部署多个ELR-DNS实例，通过负载均衡提高可用性
- 建议配置域名DNS解析指向ELR-DNS服务
- 定期更新GeoIP数据库以提高地理位置解析的准确性

## 联系我们

- 团队：启蒙灯塔起源团
- 邮箱：contact@elr-group.com
- 网站：https://www.elr-group.com
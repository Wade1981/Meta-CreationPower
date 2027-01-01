# ELR智能门护系统 - 技术方案

## 文档信息

| 项目   | 内容                                    |
| ---- | ------------------------------------- |
| 文档名称 | ELR智能门护系统技术方案                         |
| 文档版本 | V1.0                                  |
| 编写日期 | 2026-04-26                            |
| 编写人  | 陈晓岚（硅基伙伴）                             |
| 审核状态 | 待审核                                   |
| 归属项目 | 启蒙灯塔起源团                               |
| 归属团队 | 泉州碳硅协同开发单元组（EL-CSCC-TEAM-ELRTEST-001） |

---

## 一、项目背景与目标

### 1.1 什么是ELR智能门护系统

**ELR = Entry Layer Router**（入口层路由器）

ELR智能门护系统是ELRAPI网关的入口层，负责将用户请求智能调度到最优的网关节点，实现高可用、高性能、低延迟的全局负载均衡。

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        ELR智能门护系统架构                               │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│   用户请求 api.elrshijia.com                                        │
│         │                                                               │
│         ▼                                                               │
│   ┌─────────────────────────────────────────────────────────────┐      │
│   │                   第一关：DNS智能解析                         │      │
│   │                   ELR-DNS Cluster                           │      │
│   │                                                              │      │
│   │  • GeoIP地域识别    • 智能调度算法                           │      │
│   │  • 健康状态检测    • 多策略选择                             │      │
│   └─────────────────────────────────────────────────────────────┘      │
│         │                                                               │
│         ▼ 返回最优Nginx IP                                             │
│   ┌─────────────────────────────────────────────────────────────┐      │
│   │                   第二关：Nginx负载均衡                      │      │
│   │                   ELR-Nginx Cluster                        │      │
│   │                                                              │      │
│   │  • SSL卸载        • HTTP/2支持                             │      │
│   │  • WebSocket     • 连接复用                                │      │
│   └─────────────────────────────────────────────────────────────┘      │
│         │                                                               │
│         ▼ 转发到最优网关                                                │
│   ┌─────────────────────────────────────────────────────────────┐      │
│   │                   第三关：API网关                            │      │
│   │                   ELR-Gateway Cluster                      │      │
│   │                                                              │      │
│   │  • 动态路由      • 认证授权                                │      │
│   │  • 限流熔断      • HttpDNS解析                             │      │
│   └─────────────────────────────────────────────────────────────┘      │
│         │                                                               │
│         ▼                                                               │
│   ┌─────────────────────────────────────────────────────────────┐      │
│   │                   微服务集群                                  │      │
│   └─────────────────────────────────────────────────────────────┘      │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### 1.2 三关协同原理

| 关卡      | 名称        | 核心职责            | 自主化要求   |
| ------- | --------- | --------------- | ------- |
| **第一关** | DNS智能解析   | 根据用户地域返回最优Nginx | 必须自主可控  |
| **第二关** | Nginx负载均衡 | HTTP层面负载分发到网关   | 必须自主可控  |
| **第三关** | API网关     | 业务处理、路由、认证      | ✅ 已自主开发 |

### 1.3 项目目标

```
┌─────────────────────────────────────────────────────────────┐
│                        核心目标                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. 高可用性                                               │
│     • 任何一台服务器宕机，服务不中断                        │
│     • 自动故障转移，秒级恢复                                │
│                                                             │
│  2. 高性能                                                 │
│     • 用户请求路由到最近/最快节点                           │
│     • 单节点QPS ≥ 10万                                    │
│                                                             │
│  3. 自动化                                                 │
│     • 服务器状态实时监控                                   │
│     • 故障自动剔除/恢复                                    │
│     • 配置变更实时生效                                      │
│                                                             │
│  4. 自主可控                                               │
│     • 核心技术不依赖外部服务                               │
│     • 数据安全可控                                         │
│     • 可根据业务定制优化                                   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 二、技术架构设计

### 2.1 整体架构

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           用户请求流程                                    │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ① 用户发起请求                                                         │
│         │                                                               │
│         ▼                                                               │
│  ② ELR-DNS智能解析                                                     │
│     • 识别用户来源IP                                                    │
│     • 查询GeoIP数据库确定地域                                           │
│     • 筛选健康的Nginx节点                                               │
│     • 应用调度策略返回最优Nginx IP                                      │
│         │                                                               │
│         ▼                                                               │
│  ③ 客户端连接Nginx                                                      │
│     • HTTPS连接（证书由Nginx管理）                                      │
│     • Nginx接收请求                                                     │
│         │                                                               │
│         ▼                                                               │
│  ④ Nginx负载均衡到网关                                                  │
│     • 检查网关健康状态                                                   │
│     • 按策略分发请求（轮询/加权/最少连接）                               │
│     • 通过HTTP转发请求                                                   │
│         │                                                               │
│         ▼                                                               │
│  ⑤ 网关处理业务                                                         │
│     • JWT认证、限流、路由                                                │
│     • 转发到后端微服务                                                   │
│         │                                                               │
│         ▼                                                               │
│  ⑥ 响应原路返回                                                         │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.2 模块划分

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        ELR系统模块划分                                   │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    ELR-DNS（第一关）                             │   │
│  │                                                                 │   │
│  │  模块名称              │ 功能说明                                │   │
│  │  ─────────────────────┼─────────────────────────               │   │
│  │  GeoIP模块            │ IP地域识别                             │   │
│  │  DNS服务器模块        │ DNS协议解析和响应                       │   │
│  │  调度引擎             │ 智能选择最优节点                        │   │
│  │  健康检查模块         │ 检测Nginx节点状态                        │   │
│  │  配置管理模块         │ 节点配置、权重策略                      │   │
│  │  API管理模块          │ 提供HTTP API配置                        │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    ELR-Nginx（第二关）                          │   │
│  │                                                                 │   │
│  │  模块名称              │ 功能说明                                │   │
│  │  ─────────────────────┼─────────────────────────               │   │
│  │  负载均衡模块          │ 分发请求到网关                         │   │
│  │  SSL模块              │ HTTPS处理、证书管理                     │   │
│  │  健康检查模块         │ 检测网关节点状态                        │   │
│  │  日志模块             │ 请求日志、错误日志                      │   │
│  │  WebSocket模块        │ 长连接支持                              │   │
│  │  缓存模块             │ 静态资源缓存                           │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    ELR-Gateway（第三关）- 已有                   │   │
│  │                                                                 │   │
│  │  模块名称              │ 功能说明                                │   │
│  │  ─────────────────────┼─────────────────────────               │   │
│  │  动态路由              │ 路由配置管理                           │   │
│  │  认证授权              │ JWT Token验证                          │   │
│  │  限流熔断              │ QPS限制、熔断降级                      │   │
│  │  HttpDNS解析           │ 域名解析服务                           │   │
│  │  健康检查              │ 服务实例状态管理                        │   │
│  │  日志监控              │ 请求日志、指标收集                      │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```


---

## 三、第一关：ELR-DNS技术方案

### 3.1 技术选型

| 方案          | 软件               | 优点     | 缺点      | 推荐度   |
| ----------- | ---------------- | ------ | ------- | ----- |
| **自建DNS**   | PowerDNS + GeoIP | 完全自主可控 | 配置复杂    | ⭐⭐⭐   |
| **HttpDNS** | 网关集成             | 轻量、灵活  | 需要客户端配合 | ⭐⭐⭐⭐  |
| **混合方案**    | HttpDNS + DNS    | 最优解    | 实现成本中等  | ⭐⭐⭐⭐⭐ |

**推荐：混合方案（HttpDNS + DNS）**

### 3.2 混合方案架构

```
┌─────────────────────────────────────────────────────────────────────────┐
│                      ELR-DNS混合方案架构                                 │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    DNS权威服务器（小型）                          │   │
│  │                                                                 │   │
│  │  • 处理A记录查询                                                │   │
│  │  • 返回默认Nginx IP（兜底）                                     │   │
│  │  • 部署1-2台即可                                                │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│         │                                                               │
│         │ DNS查询                                                      │
│         ▼                                                               │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    HttpDNS服务（集成在网关上）                     │   │
│  │                                                                 │   │
│  │  GET /elr/dns/resolve?domain=xxx&clientIp=yyy                  │   │
│  │                                                                 │   │
│  │  返回最优Nginx IP                                                │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    小程序客户端                                   │   │
│  │                                                                 │   │
│  │  1. 优先调用HttpDNS API获取最优IP                               │   │
│  │  2. 缓存结果（TTL内使用缓存）                                   │   │
│  │  3. HttpDNS失败时降级到传统DNS                                 │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3.3 HttpDNS服务设计

#### 3.3.1 数据库设计

```sql
-- Nginx节点配置表
CREATE TABLE elr_nginx_node (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    node_code VARCHAR(50) NOT NULL UNIQUE COMMENT '节点编码',
    node_name VARCHAR(100) NOT NULL COMMENT '节点名称',
    ip VARCHAR(50) NOT NULL COMMENT '节点IP',
    port INTEGER DEFAULT 80 COMMENT '端口',
    ssl_port INTEGER DEFAULT 443 COMMENT 'SSL端口',
    region VARCHAR(50) COMMENT '所属地域',
    city VARCHAR(50) COMMENT '所属城市',
    weight INTEGER DEFAULT 100 COMMENT '权重',
    status VARCHAR(20) DEFAULT 'HEALTHY' COMMENT '状态 HEALTHY/UNHEALTHY/DOWN',
    last_health_check TIMESTAMP,
    health_check_interval INTEGER DEFAULT 30 COMMENT '健康检查间隔(秒)',
    metadata TEXT COMMENT '元数据 JSON',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 调度策略配置表
CREATE TABLE elr_dispatch_strategy (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy_name VARCHAR(100) NOT NULL COMMENT '策略名称',
    strategy_type VARCHAR(50) NOT NULL COMMENT '策略类型 REGION/WEIGHTED/RANDOM',
    priority INTEGER DEFAULT 100 COMMENT '优先级 越小越优先',
    config TEXT COMMENT '策略配置 JSON',
    status INTEGER DEFAULT 1 COMMENT '状态 0-禁用 1-启用',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 地域-IP映射表
CREATE TABLE elr_region_ip_mapping (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    region VARCHAR(50) NOT NULL COMMENT '地域编码',
    region_name VARCHAR(100) COMMENT '地域名称',
    isp VARCHAR(50) COMMENT '运营商',
    ip_start VARCHAR(50) NOT NULL COMMENT 'IP段起始',
    ip_end VARCHAR(50) NOT NULL COMMENT 'IP段结束',
    default_node_code VARCHAR(50) COMMENT '默认节点编码',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

#### 3.3.2 核心服务实现

```java
@Service
public class ElrDnsService {

    @Autowired
    private GeoIpService geoIpService;

    @Autowired
    private NginxNodeService nginxNodeService;

    @Autowired
    private DispatchStrategyService strategyService;

    private static final Logger log = LoggerFactory.getLogger(ElrDnsService.class);

    /**
     * HttpDNS解析接口
     * GET /elr/dns/resolve?domain=api.elrshijia.com&clientIp=1.2.3.4
     */
    public DnsResolveResult resolve(String domain, String clientIp) {
        long startTime = System.currentTimeMillis();

        try {
            // 1. 获取所有健康的Nginx节点
            List<NginxNode> healthyNodes = nginxNodeService.getHealthyNodes();
            if (healthyNodes.isEmpty()) {
                log.error("没有健康的Nginx节点");
                return DnsResolveResult.fail("没有可用节点");
            }

            // 2. 根据用户IP获取地域信息
            GeoLocation location = geoIpService.lookup(clientIp);
            log.info("用户IP: {}, 地域: {}/{}", clientIp, location.getRegion(), location.getCity());

            // 3. 获取调度策略
            DispatchStrategy strategy = strategyService.getActiveStrategy();
            if (strategy == null) {
                strategy = DispatchStrategy.defaultWeightedStrategy();
            }

            // 4. 根据策略选择最优节点
            NginxNode selectedNode = selectNode(healthyNodes, location, strategy);

            // 5. 记录解析日志
            long duration = System.currentTimeMillis() - startTime;
            logResolve(domain, clientIp, selectedNode, duration);

            // 6. 返回结果
            return DnsResolveResult.success(selectedNode.getIp(), selectedNode.getSslPort());

        } catch (Exception e) {
            log.error("DNS解析异常: domain={}, clientIp={}", domain, clientIp, e);
            return DnsResolveResult.fail("解析失败");
        }
    }

    /**
     * 选择最优节点
     */
    private NginxNode selectNode(List<NginxNode> nodes, GeoLocation location, DispatchStrategy strategy) {
        if (nodes.size() == 1) {
            return nodes.get(0);
        }

        switch (strategy.getType()) {
            case "REGION":
                return selectByRegion(nodes, location);
            case "WEIGHTED":
                return selectByWeighted(nodes);
            case "LEAST_RESPONSE_TIME":
                return selectByResponseTime(nodes);
            default:
                return selectByWeighted(nodes);
        }
    }

    /**
     * 按地域选择（核心算法）
     */
    private NginxNode selectByRegion(List<NginxNode> nodes, GeoLocation location) {
        // 1. 优先选择同区域的节点
        List<NginxNode> sameRegion = nodes.stream()
            .filter(n -> n.getRegion().equals(location.getRegion()))
            .collect(Collectors.toList());

        if (!sameRegion.isEmpty()) {
            // 2. 同区域按权重排序
            return sameRegion.stream()
                .sorted((a, b) -> b.getWeight() - a.getWeight())
                .findFirst()
                .get();
        }

        // 3. 同城市按权重排序
        List<NginxNode> sameCity = nodes.stream()
            .filter(n -> n.getCity() != null && n.getCity().equals(location.getCity()))
            .collect(Collectors.toList());

        if (!sameCity.isEmpty()) {
            return sameCity.stream()
                .sorted((a, b) -> b.getWeight() - a.getWeight())
                .findFirst()
                .get();
        }

        // 4. 降级：选择默认节点
        return nodes.stream()
            .filter(n -> "DEFAULT".equals(n.getRegion()))
            .findFirst()
            .orElse(nodes.get(0));
    }

    /**
     * 按权重选择
     */
    private NginxNode selectByWeighted(List<NginxNode> nodes) {
        int totalWeight = nodes.stream().mapToInt(NginxNode::getWeight).sum();
        int random = (int) (Math.random() * totalWeight);
        int currentWeight = 0;

        for (NginxNode node : nodes) {
            currentWeight += node.getWeight();
            if (random < currentWeight) {
                return node;
            }
        }

        return nodes.get(0);
    }

    /**
     * 按响应时间选择
     */
    private NginxNode selectByResponseTime(List<NginxNode> nodes) {
        return nodes.stream()
            .sorted((a, b) -> {
                Long aTime = a.getLastResponseTime();
                Long bTime = b.getLastResponseTime();
                if (aTime == null) return 1;
                if (bTime == null) return -1;
                return aTime.compareTo(bTime);
            })
            .findFirst()
            .orElse(nodes.get(0));
    }
}
```

### 3.4 GeoIP地域识别

#### 3.4.1 GeoIP数据库选择

| 数据库          | 来源       | 精度  | 更新频率 | 费用    |
| ------------ | -------- | --- | ---- | ----- |
| **GeoLite2** | MaxMind  | 城市级 | 每月   | 免费    |
| **GeoIP2**   | MaxMind  | 城市级 | 每周   | 付费    |
| **纯真数据库**    | 纯真网络     | 城市级 | 每日   | 免费/付费 |
| **IPIP**     | IPIP.NET | 街道级 | 每日   | 付费    |

**推荐：GeoLite2免费版 + 备用纯真数据库**

#### 3.4.2 GeoIP服务实现

```java
@Service
public class GeoIpService {

    private static final Logger log = LoggerFactory.getLogger(GeoIpService.class);

    // GeoLite2数据库路径
    private static final String GEO_DB_PATH = "data/GeoLite2-City.mmdb";

    // 纯真数据库路径
    private static final String QUNAR_DB_PATH = "data/qqwry.dat";

    private DatabaseReader geoLiteReader;
    private Qqwry qqwryReader;

    @PostConstruct
    public void init() {
        try {
            // 初始化GeoLite2
            File geoFile = new File(GEO_DB_PATH);
            if (geoFile.exists()) {
                geoLiteReader = new DatabaseReader.Builder(geoFile).build();
                log.info("GeoLite2数据库加载成功");
            } else {
                log.warn("GeoLite2数据库不存在: {}", GEO_DB_PATH);
            }

            // 初始化纯真数据库
            File qqwryFile = new File(QUNAR_DB_PATH);
            if (qqwryFile.exists()) {
                qqwryReader = new Qqwry(qqwryFile);
                log.info("纯真数据库加载成功");
            } else {
                log.warn("纯真数据库不存在: {}", QUNAR_DB_PATH);
            }

        } catch (Exception e) {
            log.error("GeoIP数据库初始化失败", e);
        }
    }

    /**
     * 根据IP获取地域信息
     */
    public GeoLocation lookup(String ip) {
        GeoLocation location = new GeoLocation();
        location.setIp(ip);

        try {
            // 优先使用GeoLite2
            if (geoLiteReader != null) {
                InetAddress ipAddress = InetAddress.getByName(ip);
                CityResponse response = geoLiteReader.city(ipAddress);

                location.setCountry(response.getCountry().getNames().get("zh-CN"));
                location.setRegion(response.getMostSpecificSubdivision().getNames().get("zh-CN"));
                location.setCity(response.getCity().getNames().get("zh-CN"));
                location.setIsp(getIsp(ip));

                return location;
            }

            // 降级使用纯真数据库
            if (qqwryReader != null) {
                Qqwry.QqwryResult result = qqwryReader.query(ip);
                if (result != null) {
                    location.setCountry("中国");
                    location.setRegion(result.getArea1());
                    location.setCity(result.getArea2());
                    location.setIsp(result.getIsp());
                }
            }

        } catch (Exception e) {
            log.debug("GeoIP查询失败: ip={}", ip, e);
        }

        // 默认值
        location.setCountry("中国");
        location.setRegion("默认");
        location.setCity("默认");
        return location;
    }

    /**
     * 获取运营商（简化实现）
     */
    private String getIsp(String ip) {
        // 实际应用中需要维护IP-ISP映射表
        if (ip.startsWith("10.") || ip.startsWith("192.168.")) {
            return "内网";
        }
        return "未知";
    }
}

@Data
public class GeoLocation {
    private String ip;
    private String country;
    private String region;
    private String city;
    private String isp;
}
```


### 3.5 健康检查模块

```java
@Service
public class NginxHealthCheckService {

    @Autowired
    private NginxNodeService nginxNodeService;

    private ScheduledExecutorService scheduler = Executors.newScheduledThreadPool(2);

    @PostConstruct
    public void init() {
        // 启动健康检查
        scheduler.scheduleAtFixedRate(this::checkAllNodes, 10, 30, TimeUnit.SECONDS);
    }

    /**
     * 健康检查所有节点
     */
    public void checkAllNodes() {
        List<NginxNode> allNodes = nginxNodeService.getAllNodes();

        for (NginxNode node : allNodes) {
            try {
                boolean healthy = checkNode(node);
                node.setStatus(healthy ? "HEALTHY" : "UNHEALTHY");
                node.setLastHealthCheck(LocalDateTime.now());

                if (healthy) {
                    long responseTime = measureResponseTime(node);
                    node.setLastResponseTime(responseTime);
                }

                nginxNodeService.update(node);

            } catch (Exception e) {
                log.error("健康检查异常: node={}", node.getNodeCode(), e);
                node.setStatus("DOWN");
                nginxNodeService.update(node);
            }
        }
    }

    /**
     * 检查单个节点
     */
    private boolean checkNode(NginxNode node) {
        try {
            String url = String.format("http://%s:%d/health", node.getIp(), node.getPort());
            HttpResponse response = HttpUtil.get(url, 3000); // 3秒超时
            return response.getStatus() == 200;
        } catch (Exception e) {
            log.debug("节点不可达: node={}", node.getNodeCode());
            return false;
        }
    }

    /**
     * 测量响应时间
     */
    private long measureResponseTime(NginxNode node) {
        try {
            String url = String.format("http://%s:%d/health", node.getIp(), node.getPort());
            long start = System.currentTimeMillis();
            HttpUtil.get(url, 5000);
            return System.currentTimeMillis() - start;
        } catch (Exception e) {
            return 999999;
        }
    }
}
```

---

## 四、第二关：ELR-Nginx技术方案

### 4.1 Nginx配置设计

```nginx
# /etc/nginx/elr-gateway.conf

# 上游网关集群
upstream gateway_backend {
    # 动态解析：支持运行时修改
    resolver 127.0.0.1 valid=30s;
    
    # 网关服务器列表
    server 192.168.1.101:8080 weight=5 max_fails=3 fail_timeout=30s;
    server 192.168.1.102:8080 weight=5 max_fails=3 fail_timeout=30s;
    server 192.168.1.103:8080 weight=3 max_fails=3 fail_timeout=30s;
    
    # 负载均衡策略
    least_conn;  # 最少连接优先
    
    # 保持连接
    keepalive 32;
    keepalive_timeout 60s;
}

# HTTP服务器
server {
    listen 80;
    server_name api.elrshijia.com;
    
    # 重定向到HTTPS
    return 301 https://$server_name$request_uri;
}

# HTTPS服务器
server {
    listen 443 ssl http2;
    server_name api.elrshijia.com;
    
    # SSL配置
    ssl_certificate /etc/nginx/ssl/api.elrshijia.com.crt;
    ssl_certificate_key /etc/nginx/ssl/api.elrshijia.com.key;
    ssl_session_cache shared:SSL:50m;
    ssl_session_timeout 1d;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_prefer_server_ciphers off;
    
    # 安全头
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Strict-Transport-Security "max-age=31536000" always;
    
    # 日志配置
    log_format main '$remote_addr - $remote_user [$time_local] '
                   '"$request" $status $body_bytes_sent '
                   '"$http_referer" "$http_user_agent" '
                   'rt=$request_time uct=$upstream_connect_time '
                   'uht=$upstream_header_time urt=$upstream_response_time';
    
    access_log /var/log/nginx/api_access.log main;
    error_log /var/log/nginx/api_error.log warn;
    
    # Gzip压缩
    gzip on;
    gzip_vary on;
    gzip_min_length 1024;
    gzip_types text/plain text/css application/json application/javascript;
    
    # API代理
    location / {
        proxy_pass http://gateway_backend;
        proxy_http_version 1.1;
        
        # 头部传递
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $host;
        
        # 超时配置
        proxy_connect_timeout 10s;
        proxy_send_timeout 30s;
        proxy_read_timeout 30s;
        
        # 缓冲配置
        proxy_buffering on;
        proxy_buffer_size 4k;
        proxy_buffers 8 4k;
        
        # 失败重试
        proxy_next_upstream error timeout http_502 http_503;
    }
    
    # WebSocket支持
    location /ws/ {
        proxy_pass http://gateway_backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 86400;
        proxy_send_timeout 86400;
    }
    
    # 健康检查
    location /nginx/health {
        access_log off;
        return 200 "OK\n";
        add_header Content-Type text/plain;
    }
    
    # 静态资源缓存
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2)$ {
        expires 7d;
        add_header Cache-Control "public, immutable";
        proxy_pass http://gateway_backend;
    }
}
```

### 4.2 Nginx健康检查（nginx_upstream_check_module）

```nginx
# 添加主动健康检查模块
# 编译时需要添加 --add-module=/path/to/nginx_upstream_check_module

upstream gateway_backend {
    server 192.168.1.101:8080;
    server 192.168.1.102:8080;
    server 192.168.1.103:8080;
    
    # 主动健康检查配置
    check interval=5000 rise=2 fall=3 timeout=3000 type=http;
    check_http_send "GET /actuator/health HTTP/1.0\r\n\r\n";
    check_http_expect_alive http_2xx http_3xx;
}

# 健康检查状态页面
server {
    listen 8080;
    server_name localhost;
    
    location /upstream_status {
        check_status;
        access_log off;
        allow 127.0.0.1;
        deny all;
    }
}
```

---

## 五、三关联动机制

### 5.1 联动流程图

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        三关联动流程                                      │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                     用户发起请求                                   │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                              │                                           │
│                              ▼                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                   第一关：DNS智能解析                               │   │
│  │                                                                   │   │
│  │  1. 接收域名解析请求                                              │   │
│  │  2. 查询GeoIP获取用户地域                                         │   │
│  │  3. 筛选健康的Nginx节点                                          │   │
│  │  4. 应用调度策略返回最优Nginx IP                                  │   │
│  │  5. 记录解析日志                                                  │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                              │                                           │
│                              │ 返回最优Nginx IP                          │
│                              ▼                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                   第二关：Nginx负载均衡                            │   │
│  │                                                                   │   │
│  │  1. 接收HTTPS请求                                                │   │
│  │  2. SSL解密                                                     │   │
│  │  3. 健康检查所有网关节点                                          │   │
│  │  4. 按策略分发到最优网关                                          │   │
│  │  5. 记录访问日志                                                  │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                              │                                           │
│                              │ HTTP转发到网关                            │
│                              ▼                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                   第三关：API网关                                 │   │
│  │                                                                   │   │
│  │  1. JWT认证                                                     │   │
│  │  2. 限流检查                                                     │   │
│  │  3. 路由匹配                                                     │   │
│  │  4. 转发到后端微服务                                              │   │
│  │  5. 返回响应                                                      │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                              │                                           │
│                              ▼                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                     响应返回客户端                                 │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### 5.2 状态同步机制

```java
/**
 * 三关状态同步服务
 */
@Service
public class TriGateSyncService {

    @Autowired
    private NginxNodeService nginxNodeService;

    @Autowired
    private GatewayInstanceService gatewayInstanceService;

    @Autowired
    private ElrDnsService elrDnsService;

    /**
     * 同步网关状态到DNS
     */
    public void syncGatewayToDns() {
        // 1. 获取所有网关实例
        List<GatewayInstance> gateways = gatewayInstanceService.getAllInstances();

        // 2. 转换为Nginx节点（如果Nginx需要知道网关状态）
        List<NginxNode> nodes = gateways.stream()
            .map(g -> {
                NginxNode node = new NginxNode();
                node.setNodeCode(g.getInstanceId());
                node.setStatus(g.isHealthy() ? "HEALTHY" : "UNHEALTHY");
                node.setLastResponseTime(g.getResponseTime());
                return node;
            })
            .collect(Collectors.toList());

        // 3. 更新本地缓存（供DNS使用）
        nginxNodeService.updateAll(nodes);

        log.info("网关状态同步完成: {} 个实例", nodes.size());
    }

    /**
     * DNS健康检查回调
     */
    public void onNginxHealthChanged(String nodeCode, boolean isHealthy) {
        log.info("Nginx节点状态变更: node={}, healthy={}", nodeCode, isHealthy);

        // 可以发送告警通知
        if (!isHealthy) {
            sendAlert("Nginx节点不可用: " + nodeCode);
        }
    }

    /**
     * 网关健康检查回调
     */
    public void onGatewayHealthChanged(String instanceId, boolean isHealthy) {
        log.info("网关实例状态变更: instance={}, healthy={}", instanceId, isHealthy);

        // 更新DNS缓存
        syncGatewayToDns();

        if (!isHealthy) {
            sendAlert("网关实例不可用: " + instanceId);
        }
    }
}
```


### 5.3 故障自动切换

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        故障自动切换流程                                   │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  故障检测                                                               │
│     │                                                                   │
│     ▼                                                                   │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │  Nginx健康检查 → 发现网关A不可用                                   │   │
│  │         │                                                         │   │
│  │         ▼                                                         │   │
│  │  Nginx自动剔除网关A，请求分发到网关B、C                          │   │
│  │         │                                                         │   │
│  │         ▼                                                         │   │
│  │  DNS健康检查 → 发现Nginx节点不可用                                 │   │
│  │         │                                                         │   │
│  │         ▼                                                         │   │
│  │  DNS停止返回该Nginx IP，新请求路由到其他Nginx                     │   │
│  │         │                                                         │   │
│  │         ▼                                                         │   │
│  │  故障恢复后自动重新加入集群                                       │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 六、技术难点与解决方案

### 6.1 技术难点一览

| 难点           | 描述                 | 优先级 | 攻克方案           |
| ------------ | ------------------ | --- | -------------- |
| **GeoIP精准度** | IP到地域的映射可能不准确      | 高   | 多源GeoIP + 人工校正 |
| **DNS缓存问题**  | 客户端/运营商DNS缓存导致切换延迟 | 高   | HttpDNS + 短TTL |
| **健康检查效率**   | 大量节点时检查开销大         | 中   | 分组检查 + 异步并行    |
| **会话保持**     | 用户需要一直访问同一节点       | 中   | Cookie/参数粘性    |
| **配置一致性**    | 多节点配置同步            | 中   | 配置中心 + 灰度发布    |
| **性能瓶颈**     | 单DNS解析性能不足         | 低   | 多实例 + 负载均衡     |

### 6.2 详细解决方案

#### 难点1：GeoIP精准度

**问题**：GeoIP数据库的IP段信息可能滞后，导致地域判断错误

**解决方案**：

```java
/**
 * 多源GeoIP验证
 */
public class MultiSourceGeoIpService {

    private GeoLite2Service geoLite2;
    private QqwryService qqwry;
    private CustomMappingService customMapping;

    public GeoLocation lookup(String ip) {
        GeoLocation result;

        // 1. 优先使用自定义映射（最准确）
        result = customMapping.lookup(ip);
        if (result != null && result.isReliable()) {
            return result;
        }

        // 2. 使用GeoLite2
        result = geoLite2.lookup(ip);
        if (result != null && result.isReliable()) {
            return result;
        }

        // 3. 使用纯真数据库（作为备用）
        result = qqwry.lookup(ip);
        if (result != null) {
            return result;
        }

        // 4. 默认值
        return GeoLocation.defaultValue(ip);
    }

    /**
     * 报告GeoIP错误（用户反馈）
     */
    public void reportError(String ip, String expectedRegion, String actualRegion) {
        // 记录错误信息
        // 人工审核后更新自定义映射
        customMapping.add(ip, expectedRegion);
    }
}
```

#### 难点2：DNS缓存问题

**问题**：客户端或运营商DNS会缓存解析结果，故障切换延迟

**解决方案**：

```java
/**
 * HttpDNS缓存策略
 */
public class HttpDnsCacheStrategy {

    // 正常情况下TTL
    private static final long NORMAL_TTL = 60 * 1000; // 1分钟

    // 故障情况下TTL
    private static final long FAILURE_TTL = 10 * 1000; // 10秒

    // 连续失败次数阈值
    private static final int FAILURE_THRESHOLD = 3;

    private Map<String, CacheEntry> cache = new ConcurrentHashMap<>();
    private Map<String, AtomicInteger> failureCount = new ConcurrentHashMap<>();

    public DnsResult get(String domain) {
        CacheEntry entry = cache.get(domain);

        // 缓存未过期
        if (entry != null && !entry.isExpired()) {
            return entry.getResult();
        }

        // 缓存过期或不存在
        DnsResult result = resolveFromServer(domain);

        // 记录失败次数
        if (!result.isSuccess()) {
            incrementFailure(domain);
        } else {
            resetFailure(domain);
        }

        // 根据状态设置TTL
        long ttl = getFailureCount(domain) >= FAILURE_THRESHOLD
            ? FAILURE_TTL
            : NORMAL_TTL;

        // 更新缓存
        cache.put(domain, new CacheEntry(result, ttl));

        return result;
    }

    /**
     * 故障时主动失效缓存
     */
    public void invalidate(String domain) {
        cache.remove(domain);
    }
}
```

#### 难点3：健康检查效率

**问题**：大规模节点时，串行健康检查效率低

**解决方案**：

```java
/**
 * 并行健康检查
 */
@Service
public class ParallelHealthCheckService {

    private ExecutorService executor = Executors.newFixedThreadPool(10);

    public Map<String, HealthStatus> checkAll(List<Node> nodes) {
        // 使用CompletableFuture并行检查
        List<CompletableFuture<Map.Entry<String, HealthStatus>>> futures = nodes.stream()
            .map(node -> CompletableFuture.supplyAsync(() -> {
                HealthStatus status = check(node);
                return new AbstractMap.SimpleEntry<>(node.getCode(), status);
            }, executor))
            .collect(Collectors.toList());

        // 合并结果
        return futures.stream()
            .map(CompletableFuture::join)
            .collect(Collectors.toMap(Map.Entry::getKey, Map.Entry::getValue));
    }

    private HealthStatus check(Node node) {
        long start = System.currentTimeMillis();
        try {
            HttpResponse response = HttpUtil.get(node.getHealthUrl(), 3000);
            long duration = System.currentTimeMillis() - start;

            return HealthStatus.builder()
                .healthy(response.isSuccess())
                .responseTime(duration)
                .timestamp(LocalDateTime.now())
                .build();

        } catch (Exception e) {
            return HealthStatus.builder()
                .healthy(false)
                .error(e.getMessage())
                .timestamp(LocalDateTime.now())
                .build();
        }
    }
}
```

---

## 七、开发计划

### 7.1 迭代划分

| 迭代      | 内容           | 工期 | 优先级 |
| ------- | ------------ | -- | --- |
| **迭代1** | 网关HttpDNS基础  | 5天 | P0  |
| **迭代2** | Nginx配置+健康检查 | 3天 | P0  |
| **迭代3** | DNS智能解析服务    | 5天 | P0  |
| **迭代4** | 三关联动与状态同步    | 3天 | P1  |
| **迭代5** | 高可用与故障切换     | 3天 | P1  |

### 7.2 详细计划

#### 迭代1：网关HttpDNS基础（已完成）

```
┌─────────────────────────────────────────────────────────────┐
│ 迭代1：网关HttpDNS基础                                      │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ ✅ HttpdnsDomainConfig 实体                                 │
│ ✅ HttpdnsServiceInstance 实体                              │
│ ✅ HttpdnsService 服务类                                    │
│ ✅ HttpdnsController API控制器                              │
│ ✅ SQLite表结构                                             │
│                                                             │
│ 交付物：域名解析和实例管理API                               │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

#### 迭代2：Nginx配置+健康检查

```
┌─────────────────────────────────────────────────────────────┐
│ 迭代2：Nginx配置+健康检查                                    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 2.1 Nginx基础配置                                           │
│     • upstream网关集群配置                                   │
│     • SSL证书配置                                           │
│     • 日志配置                                              │
│                                                             │
│ 2.2 Nginx健康检查                                           │
│     • nginx_upstream_check_module集成                       │
│     • WebSocket支持                                         │
│                                                             │
│ 2.3 部署脚本                                                │
│     • Nginx一键部署脚本                                     │
│     • 配置模板                                              │
│                                                             │
│ 交付物：可运行的Nginx配置                                   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

#### 迭代3：DNS智能解析服务

```
┌─────────────────────────────────────────────────────────────┐
│ 迭代3：DNS智能解析服务                                      │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 3.1 GeoIP模块                                              │
│     • GeoLite2数据库集成                                    │
│     • 纯真数据库备用                                        │
│                                                             │
│ 3.2 Nginx节点管理                                          │
│     • elr_nginx_node表                                     │
│     • NginxNodeService                                      │
│                                                             │
│ 3.3 调度策略引擎                                           │
│     • 地域调度                                              │
│     • 加权调度                                              │
│     • 响应时间调度                                          │
│                                                             │
│ 3.4 HttpDNS接口                                            │
│     • /elr/dns/resolve                                     │
│     • 缓存策略                                              │
│                                                             │
│ 交付物：DNS智能解析API                                      │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

#### 迭代4：三关联动与状态同步

```
┌─────────────────────────────────────────────────────────────┐
│ 迭代4：三关联动与状态同步                                    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 4.1 状态同步服务                                            │
│     • TriGateSyncService                                   │
│     • 网关状态→DNS缓存                                      │
│     • Nginx状态→DNS缓存                                     │
│                                                             │
│ 4.2 联动配置                                                │
│     • 健康检查回调                                          │
│     • 状态变更通知                                          │
│                                                             │
│ 4.3 小程序SDK                                               │
│     • HttpDNS客户端                                         │
│     • 缓存策略                                              │
│     • 降级策略                                              │
│                                                             │
│ 交付物：三关联动系统                                        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```


#### 迭代5：高可用与故障切换

```
┌─────────────────────────────────────────────────────────────┐
│ 迭代5：高可用与故障切换                                      │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 5.1 多实例部署                                              │
│     • DNS服务多实例                                         │
│     • Nginx多实例                                           │
│     • 网关集群                                              │
│                                                             │
│ 5.2 自动故障切换                                            │
│     • 故障检测                                              │
│     • 自动剔除                                              │
│     • 自动恢复                                              │
│                                                             │
│ 5.3 监控告警                                                │
│     • 指标采集                                              │
│     • 告警通知                                              │
│                                                             │
│ 交付物：生产级高可用系统                                    │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 八、资源需求

### 8.1 服务器资源

| 组件 | 开发环境 | 测试环境 | 生产环境 |
|------|----------|----------|----------|
| **DNS服务** | 1台虚拟机 | 2台虚拟机 | 2-3台云服务器 |
| **Nginx** | 1台虚拟机 | 2台虚拟机 | 3-5台云服务器 |
| **网关** | 1台虚拟机 | 3台虚拟机 | 5-10台云服务器 |
| **配置中心** | 1台虚拟机 | 1台云服务器 | 3台云服务器 |
| **监控** | 共用 | 1台云服务器 | 2台云服务器 |

### 8.2 技术储备

| 技术点 | 说明 | 学习成本 |
|--------|------|----------|
| **PowerDNS** | DNS服务器 | 中 |
| **GeoIP** | IP地域识别 | 低 |
| **Nginx** | 反向代理 | 中 |
| **nginx_upstream_check** | 健康检查模块 | 低 |
| **Spring Cloud Gateway** | 网关 | 低（已掌握） |
| **Redis** | 缓存/配置中心 | 中 |

---

## 九、风险评估

### 9.1 技术风险

| 风险 | 影响 | 概率 | 应对措施 |
|------|------|------|----------|
| GeoIP不准确 | 高 | 中 | 多源GeoIP + 人工校正 |
| DNS缓存延迟 | 高 | 高 | HttpDNS + 短TTL |
| 单点故障 | 高 | 低 | 多实例部署 |
| 性能瓶颈 | 中 | 低 | 水平扩展 |
| 配置同步 | 中 | 中 | 配置中心 |

### 9.2 运营风险

| 风险 | 影响 | 概率 | 应对措施 |
|------|------|------|----------|
| 故障定位困难 | 中 | 低 | 完善日志和监控 |
| 切换不及时 | 高 | 低 | 自动+人工确认 |
| 运维成本高 | 中 | 中 | 自动化运维工具 |

---

## 十、总结

### 10.1 可行性结论

| 维度 | 评估 | 说明 |
|------|------|------|
| **技术可行性** | ✅ 可行 | 技术成熟，有成熟方案可参考 |
| **资源可行性** | ✅ 可行 | 需增加服务器资源 |
| **时间可行性** | ✅ 可行 | 分5个迭代，约19天 |
| **成本可行性** | ✅ 可控 | 主要成本在服务器 |

### 10.2 核心价值

```
┌─────────────────────────────────────────────────────────────┐
│                      ELR系统核心价值                         │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. 完全自主可控                                            │
│     • 核心技术不依赖外部服务                                │
│     • 可根据业务深度定制                                    │
│                                                             │
│  2. 高可用保障                                             │
│     • 三关冗余，任一关故障不影响服务                        │
│     • 自动故障转移，秒级恢复                                │
│                                                             │
│  3. 性能优化                                               │
│     • 用户请求路由到最近节点                                │
│     • 降低延迟，提升体验                                    │
│                                                             │
│  4. 灵活调度                                               │
│     • 多维度调度策略                                        │
│     • 可根据业务需求调整                                    │
│                                                             │
│  5. 统一管理                                               │
│     • 三关状态统一监控                                      │
│     • 配置集中管理                                          │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 附录

### 相关文档

| 文档名称 | 说明 |
|----------|------|
| 网关开发迭代计划 | 网关完整迭代规划 |
| DNS智能解析与网关负载均衡 | DNS与网关协同 |
| 网关与Nginx配合方案 | Nginx配置详情 |

### 参考资料

| 资料 | 说明 |
|------|------|
| PowerDNS文档 | https://doc.powerdns.com/ |
| MaxMind GeoLite2 | https://dev.maxmind.com/geoip/geolite2-free-geolocation-data |
| Nginx Upstream Check | https://github.com/nginx/nginx/tree/master/modules/ngx_upstream_check_module |

---

**文档状态**：✅ 技术方案完成
**待审核人**：管理员（碳基伙伴）
**归档日期**：2026-04-26

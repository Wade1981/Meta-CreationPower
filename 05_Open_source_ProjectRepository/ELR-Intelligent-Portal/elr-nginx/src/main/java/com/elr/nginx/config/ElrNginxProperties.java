package com.elr.nginx.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.ArrayList;
import java.util.List;

/**
 * 第二关全部配置项（前缀 {@code elr.nginx}）。
 *
 * <p>分为三类：</p>
 * <ol>
 *   <li><b>部署态</b>：监听端口、TLS（由 Spring Boot 的 {@code server.*} 承载）；</li>
 *   <li><b>动态态</b>：上游/路由（{@code config-file} 优先，可热重载，见 {@link EdgeConfig}）；</li>
 *   <li><b>策略态</b>：代理行为、限流、缓存、日志、管理面、第一关联动。</li>
 * </ol>
 */
@ConfigurationProperties(prefix = "elr.nginx")
public class ElrNginxProperties {

    // ------------------------------------------------------------------
    // 动态配置
    // ------------------------------------------------------------------

    /** 动态配置文件（上游/路由/WS 路径）。文件不存在时回退到 {@link #upstreams}。 */
    private String configFile = "config/edge-upstreams.json";

    /** 是否监听配置文件变更并自动热重载。 */
    private boolean configWatchEnabled = true;

    /** 配置变更检测间隔（毫秒）。 */
    private long configWatchIntervalMs = 5000;

    /** 未命中任何路由时使用的上游名。 */
    private String defaultUpstream = "elr_gateway";

    /** 兜底上游列表（config-file 缺失时使用）。 */
    private List<UpstreamDef> upstreams = new ArrayList<>();

    // ------------------------------------------------------------------
    // 子配置
    // ------------------------------------------------------------------

    private Proxy proxy = new Proxy();
    private RealIp realIp = new RealIp();
    private Limits limits = new Limits();
    private AccessLog accessLog = new AccessLog();
    private Cache cache = new Cache();
    private Admin admin = new Admin();
    private PlainHttp plainHttp = new PlainHttp();
    private Ws ws = new Ws();
    private Register register = new Register();

    /**
     * 启动即校验：宁可起不来，也不要"带病上线"。
     *
     * @throws IllegalStateException 配置非法
     */
    public void validate() {
        boolean configFileAvailable = configFile != null && !configFile.isBlank()
                && java.nio.file.Files.isRegularFile(java.nio.file.Path.of(configFile).toAbsolutePath().normalize());
        if (!configFileAvailable && (upstreams == null || upstreams.isEmpty())) {
            throw new IllegalStateException(
                    "elr.nginx.upstreams 不能为空，且未找到动态配置文件 " + configFile + "；至少需要一个上游来源");
        }
        if (upstreams != null) {
            for (UpstreamDef up : upstreams) {
                if (up.getName() == null || up.getName().isBlank()) {
                    throw new IllegalStateException("上游 name 不能为空");
                }
                if (up.getServers() == null || up.getServers().isEmpty()) {
                    throw new IllegalStateException("上游 " + up.getName() + " 至少需要一个 server");
                }
                for (ServerDef s : up.getServers()) {
                    if (s.getHost() == null || s.getHost().isBlank()) {
                        throw new IllegalStateException("上游 " + up.getName() + " 存在空 host");
                    }
                    if (s.getPort() <= 0 || s.getPort() > 65535) {
                        throw new IllegalStateException(
                                "上游 " + up.getName() + " 端口非法: " + s.getHost() + ":" + s.getPort());
                    }
                    if (s.getWeight() <= 0) {
                        throw new IllegalStateException(
                                "上游 " + up.getName() + " 权重必须为正: " + s.getHost() + ":" + s.getPort());
                    }
                }
            }
        }
        if (proxy.getNextUpstreamTries() <= 0) {
            throw new IllegalStateException("elr.nginx.proxy.next-upstream-tries 必须为正");
        }
        if (proxy.getMaxRequestBodyBytes() <= 0) {
            throw new IllegalStateException("elr.nginx.proxy.max-request-body-bytes 必须为正");
        }
    }

    // ==================================================================
    // 嵌套类型
    // ==================================================================

    /** 单个上游节点定义。 */
    public static class ServerDef {
        private String host = "127.0.0.1";
        private int port = 8080;
        /** 权重，越大分到的流量越多。 */
        private int weight = 10;
        /** 单节点最大并发连接数；0 表示不限制。 */
        private int maxConns = 0;
        /** 运维开关：false 表示摘除该节点（在途请求不中断）。 */
        private boolean enabled = true;

        public String getHost() { return host; }
        public void setHost(String host) { this.host = host; }
        public int getPort() { return port; }
        public void setPort(int port) { this.port = port; }
        public int getWeight() { return weight; }
        public void setWeight(int weight) { this.weight = weight; }
        public int getMaxConns() { return maxConns; }
        public void setMaxConns(int maxConns) { this.maxConns = maxConns; }
        public boolean isEnabled() { return enabled; }
        public void setEnabled(boolean enabled) { this.enabled = enabled; }
    }

    /** 主动健康检查定义。 */
    public static class HealthCheck {
        private boolean enabled = true;
        private String path = "/actuator/health";
        private long intervalMs = 5000;
        private long timeoutMs = 2000;
        /** 连续失败多少次判定为不可用。 */
        private int fails = 2;
        /** 连续成功多少次判定为恢复。 */
        private int passes = 2;

        public boolean isEnabled() { return enabled; }
        public void setEnabled(boolean enabled) { this.enabled = enabled; }
        public String getPath() { return path; }
        public void setPath(String path) { this.path = path; }
        public long getIntervalMs() { return intervalMs; }
        public void setIntervalMs(long intervalMs) { this.intervalMs = intervalMs; }
        public long getTimeoutMs() { return timeoutMs; }
        public void setTimeoutMs(long timeoutMs) { this.timeoutMs = timeoutMs; }
        public int getFails() { return fails; }
        public void setFails(int fails) { this.fails = fails; }
        public int getPasses() { return passes; }
        public void setPasses(int passes) { this.passes = passes; }
    }

    /** 上游集群定义。 */
    public static class UpstreamDef {
        private String name;
        /** smooth-wrr | least-conn */
        private String policy = "smooth-wrr";
        private int maxFails = 3;
        private long failTimeoutMs = 5000;
        private HealthCheck healthCheck = new HealthCheck();
        private List<ServerDef> servers = new ArrayList<>();

        public String getName() { return name; }
        public void setName(String name) { this.name = name; }
        public String getPolicy() { return policy; }
        public void setPolicy(String policy) { this.policy = policy; }
        public int getMaxFails() { return maxFails; }
        public void setMaxFails(int maxFails) { this.maxFails = maxFails; }
        public long getFailTimeoutMs() { return failTimeoutMs; }
        public void setFailTimeoutMs(long failTimeoutMs) { this.failTimeoutMs = failTimeoutMs; }
        public HealthCheck getHealthCheck() { return healthCheck; }
        public void setHealthCheck(HealthCheck healthCheck) { this.healthCheck = healthCheck; }
        public List<ServerDef> getServers() { return servers; }
        public void setServers(List<ServerDef> servers) { this.servers = servers; }
    }

    /** 反向代理行为。 */
    public static class Proxy {
        private int connectTimeoutMs = 3000;
        private int responseTimeoutMs = 60000;
        private int maxConnections = 1024;
        private long maxIdleTimeMs = 60000;
        private long pendingAcquireTimeoutMs = 5000;
        private int nextUpstreamTries = 3;
        private int maxRequestBodyBytes = 16 * 1024 * 1024;
        private boolean preserveHost = true;
        private boolean addForwardedHeaders = true;
        private String requestIdHeader = "X-Request-Id";

        public int getConnectTimeoutMs() { return connectTimeoutMs; }
        public void setConnectTimeoutMs(int connectTimeoutMs) { this.connectTimeoutMs = connectTimeoutMs; }
        public int getResponseTimeoutMs() { return responseTimeoutMs; }
        public void setResponseTimeoutMs(int responseTimeoutMs) { this.responseTimeoutMs = responseTimeoutMs; }
        public int getMaxConnections() { return maxConnections; }
        public void setMaxConnections(int maxConnections) { this.maxConnections = maxConnections; }
        public long getMaxIdleTimeMs() { return maxIdleTimeMs; }
        public void setMaxIdleTimeMs(long maxIdleTimeMs) { this.maxIdleTimeMs = maxIdleTimeMs; }
        public long getPendingAcquireTimeoutMs() { return pendingAcquireTimeoutMs; }
        public void setPendingAcquireTimeoutMs(long pendingAcquireTimeoutMs) { this.pendingAcquireTimeoutMs = pendingAcquireTimeoutMs; }
        public int getNextUpstreamTries() { return nextUpstreamTries; }
        public void setNextUpstreamTries(int nextUpstreamTries) { this.nextUpstreamTries = nextUpstreamTries; }
        public int getMaxRequestBodyBytes() { return maxRequestBodyBytes; }
        public void setMaxRequestBodyBytes(int maxRequestBodyBytes) { this.maxRequestBodyBytes = maxRequestBodyBytes; }
        public boolean isPreserveHost() { return preserveHost; }
        public void setPreserveHost(boolean preserveHost) { this.preserveHost = preserveHost; }
        public boolean isAddForwardedHeaders() { return addForwardedHeaders; }
        public void setAddForwardedHeaders(boolean addForwardedHeaders) { this.addForwardedHeaders = addForwardedHeaders; }
        public String getRequestIdHeader() { return requestIdHeader; }
        public void setRequestIdHeader(String requestIdHeader) { this.requestIdHeader = requestIdHeader; }
    }

    /** 真实客户端 IP 解析。 */
    public static class RealIp {
        /** 可信代理（支持 IP 与 CIDR，逗号分隔）。仅直连对端命中时才采信转发头。 */
        private String trustedProxies = "127.0.0.1,::1,0:0:0:0:0:0:0:1";

        public String getTrustedProxies() { return trustedProxies; }
        public void setTrustedProxies(String trustedProxies) { this.trustedProxies = trustedProxies; }
    }

    /** 限流与连接数。 */
    public static class Limits {
        private Rate rate = new Rate();
        private Connection connection = new Connection();

        public Rate getRate() { return rate; }
        public void setRate(Rate rate) { this.rate = rate; }
        public Connection getConnection() { return connection; }
        public void setConnection(Connection connection) { this.connection = connection; }

        /** 令牌桶限流。 */
        public static class Rate {
            private boolean enabled = true;
            private int defaultRps = 200;
            private int defaultBurst = 400;
            private int maxTrackedIps = 100000;
            private List<StrictPath> strictPaths = new ArrayList<>();

            public boolean isEnabled() { return enabled; }
            public void setEnabled(boolean enabled) { this.enabled = enabled; }
            public int getDefaultRps() { return defaultRps; }
            public void setDefaultRps(int defaultRps) { this.defaultRps = defaultRps; }
            public int getDefaultBurst() { return defaultBurst; }
            public void setDefaultBurst(int defaultBurst) { this.defaultBurst = defaultBurst; }
            public int getMaxTrackedIps() { return maxTrackedIps; }
            public void setMaxTrackedIps(int maxTrackedIps) { this.maxTrackedIps = maxTrackedIps; }
            public List<StrictPath> getStrictPaths() { return strictPaths; }
            public void setStrictPaths(List<StrictPath> strictPaths) { this.strictPaths = strictPaths; }
        }

        /** 严格限流路径（登录/注册等易撞库接口）。 */
        public static class StrictPath {
            private String path;
            private int rps = 5;
            private int burst = 10;

            public String getPath() { return path; }
            public void setPath(String path) { this.path = path; }
            public int getRps() { return rps; }
            public void setRps(int rps) { this.rps = rps; }
            public int getBurst() { return burst; }
            public void setBurst(int burst) { this.burst = burst; }
        }

        /** 单 IP 并发连接限制。 */
        public static class Connection {
            private boolean enabled = true;
            private int maxPerIp = 200;

            public boolean isEnabled() { return enabled; }
            public void setEnabled(boolean enabled) { this.enabled = enabled; }
            public int getMaxPerIp() { return maxPerIp; }
            public void setMaxPerIp(int maxPerIp) { this.maxPerIp = maxPerIp; }
        }
    }

    /** 访问日志。 */
    public static class AccessLog {
        private boolean enabled = true;
        private String file = "logs/edge-access.log";
        private boolean includeQuery = false;
        private long flushIntervalMs = 1000;
        private int queueCapacity = 8192;

        public boolean isEnabled() { return enabled; }
        public void setEnabled(boolean enabled) { this.enabled = enabled; }
        public String getFile() { return file; }
        public void setFile(String file) { this.file = file; }
        public boolean isIncludeQuery() { return includeQuery; }
        public void setIncludeQuery(boolean includeQuery) { this.includeQuery = includeQuery; }
        public long getFlushIntervalMs() { return flushIntervalMs; }
        public void setFlushIntervalMs(long flushIntervalMs) { this.flushIntervalMs = flushIntervalMs; }
        public int getQueueCapacity() { return queueCapacity; }
        public void setQueueCapacity(int queueCapacity) { this.queueCapacity = queueCapacity; }
    }

    /** 静态缓存。 */
    public static class Cache {
        private boolean enabled = true;
        private int maxEntries = 1000;
        private int maxEntryBytes = 2 * 1024 * 1024;
        private long maxTotalBytes = 64L * 1024 * 1024;
        private long ttlSeconds = 60;
        private List<String> extensions = new ArrayList<>(List.of(
                ".js", ".css", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
                ".woff", ".woff2", ".ttf", ".eot", ".map"));

        public boolean isEnabled() { return enabled; }
        public void setEnabled(boolean enabled) { this.enabled = enabled; }
        public int getMaxEntries() { return maxEntries; }
        public void setMaxEntries(int maxEntries) { this.maxEntries = maxEntries; }
        public int getMaxEntryBytes() { return maxEntryBytes; }
        public void setMaxEntryBytes(int maxEntryBytes) { this.maxEntryBytes = maxEntryBytes; }
        public long getMaxTotalBytes() { return maxTotalBytes; }
        public void setMaxTotalBytes(long maxTotalBytes) { this.maxTotalBytes = maxTotalBytes; }
        public long getTtlSeconds() { return ttlSeconds; }
        public void setTtlSeconds(long ttlSeconds) { this.ttlSeconds = ttlSeconds; }
        public List<String> getExtensions() { return extensions; }
        public void setExtensions(List<String> extensions) { this.extensions = extensions; }
    }

    /** 管理面。 */
    public static class Admin {
        private boolean enabled = true;
        /** 为空 → 仅允许回环地址；非空 → 必须携带匹配的 X-Edge-Token。 */
        private String token = "";
        private String allowedIps = "127.0.0.1,::1";
        private String pathPrefix = "/-/edge";

        public boolean isEnabled() { return enabled; }
        public void setEnabled(boolean enabled) { this.enabled = enabled; }
        public String getToken() { return token; }
        public void setToken(String token) { this.token = token; }
        public String getAllowedIps() { return allowedIps; }
        public void setAllowedIps(String allowedIps) { this.allowedIps = allowedIps; }
        public String getPathPrefix() { return pathPrefix; }
        public void setPathPrefix(String pathPrefix) { this.pathPrefix = pathPrefix; }
    }

    /** 明文端口（探活 / ACME / 301 跳转）。 */
    public static class PlainHttp {
        private boolean enabled = true;
        private int port = 80;
        private String healthPath = "/healthz";
        private boolean redirectToHttps = true;
        private String acmeWebroot = "acme";

        public boolean isEnabled() { return enabled; }
        public void setEnabled(boolean enabled) { this.enabled = enabled; }
        public int getPort() { return port; }
        public void setPort(int port) { this.port = port; }
        public String getHealthPath() { return healthPath; }
        public void setHealthPath(String healthPath) { this.healthPath = healthPath; }
        public boolean isRedirectToHttps() { return redirectToHttps; }
        public void setRedirectToHttps(boolean redirectToHttps) { this.redirectToHttps = redirectToHttps; }
        public String getAcmeWebroot() { return acmeWebroot; }
        public void setAcmeWebroot(String acmeWebroot) { this.acmeWebroot = acmeWebroot; }
    }

    /** WebSocket。 */
    public static class Ws {
        private boolean enabled = true;
        private List<String> paths = new ArrayList<>(List.of("/ws/", "/socket/"));
        private boolean forwardSubprotocol = true;

        public boolean isEnabled() { return enabled; }
        public void setEnabled(boolean enabled) { this.enabled = enabled; }
        public List<String> getPaths() { return paths; }
        public void setPaths(List<String> paths) { this.paths = paths; }
        public boolean isForwardSubprotocol() { return forwardSubprotocol; }
        public void setForwardSubprotocol(boolean forwardSubprotocol) { this.forwardSubprotocol = forwardSubprotocol; }
    }

    /** 第一关联动：注册到 elr-dns。 */
    public static class Register {
        private boolean enabled = false;
        private String dnsApi = "http://127.0.0.1:8082";
        private String apiKey = "";
        private String domainName = "api.elr.com";
        private int port = 443;
        private int weight = 100;
        private String region = "";
        private String advertisedIp = "";
        private long intervalMs = 30000;

        public boolean isEnabled() { return enabled; }
        public void setEnabled(boolean enabled) { this.enabled = enabled; }
        public String getDnsApi() { return dnsApi; }
        public void setDnsApi(String dnsApi) { this.dnsApi = dnsApi; }
        public String getApiKey() { return apiKey; }
        public void setApiKey(String apiKey) { this.apiKey = apiKey; }
        public String getDomainName() { return domainName; }
        public void setDomainName(String domainName) { this.domainName = domainName; }
        public int getPort() { return port; }
        public void setPort(int port) { this.port = port; }
        public int getWeight() { return weight; }
        public void setWeight(int weight) { this.weight = weight; }
        public String getRegion() { return region; }
        public void setRegion(String region) { this.region = region; }
        public String getAdvertisedIp() { return advertisedIp; }
        public void setAdvertisedIp(String advertisedIp) { this.advertisedIp = advertisedIp; }
        public long getIntervalMs() { return intervalMs; }
        public void setIntervalMs(long intervalMs) { this.intervalMs = intervalMs; }
    }

    // ==================================================================
    // getter / setter（顶层）
    // ==================================================================

    public String getConfigFile() { return configFile; }
    public void setConfigFile(String configFile) { this.configFile = configFile; }

    public boolean isConfigWatchEnabled() { return configWatchEnabled; }
    public void setConfigWatchEnabled(boolean configWatchEnabled) { this.configWatchEnabled = configWatchEnabled; }

    public long getConfigWatchIntervalMs() { return configWatchIntervalMs; }
    public void setConfigWatchIntervalMs(long configWatchIntervalMs) { this.configWatchIntervalMs = configWatchIntervalMs; }

    public String getDefaultUpstream() { return defaultUpstream; }
    public void setDefaultUpstream(String defaultUpstream) { this.defaultUpstream = defaultUpstream; }

    public List<UpstreamDef> getUpstreams() { return upstreams; }
    public void setUpstreams(List<UpstreamDef> upstreams) { this.upstreams = upstreams; }

    public Proxy getProxy() { return proxy; }
    public void setProxy(Proxy proxy) { this.proxy = proxy; }

    public RealIp getRealIp() { return realIp; }
    public void setRealIp(RealIp realIp) { this.realIp = realIp; }

    public Limits getLimits() { return limits; }
    public void setLimits(Limits limits) { this.limits = limits; }

    public AccessLog getAccessLog() { return accessLog; }
    public void setAccessLog(AccessLog accessLog) { this.accessLog = accessLog; }

    public Cache getCache() { return cache; }
    public void setCache(Cache cache) { this.cache = cache; }

    public Admin getAdmin() { return admin; }
    public void setAdmin(Admin admin) { this.admin = admin; }

    public PlainHttp getPlainHttp() { return plainHttp; }
    public void setPlainHttp(PlainHttp plainHttp) { this.plainHttp = plainHttp; }

    public Ws getWs() { return ws; }
    public void setWs(Ws ws) { this.ws = ws; }

    public Register getRegister() { return register; }
    public void setRegister(Register register) { this.register = register; }
}

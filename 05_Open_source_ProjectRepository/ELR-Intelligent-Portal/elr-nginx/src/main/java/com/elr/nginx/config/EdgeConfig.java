package com.elr.nginx.config;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

/**
 * 动态配置模型：上游集群、路由表、WebSocket 路径。
 *
 * <p>来源有两个，优先级：{@code config/edge-upstreams.json} &gt; {@code application.yml} 的
 * {@code elr.nginx.upstreams}。两者最终都归一化为本对象，便于统一校验与热重载。</p>
 */
public class EdgeConfig {

    private final long version;
    private final String defaultUpstream;
    private final List<String> wsPaths;
    private final List<Route> routes;
    private final List<ElrNginxProperties.UpstreamDef> upstreams;
    /** 配置来源描述（用于状态快照与排障）。 */
    private final String source;

    public EdgeConfig(long version, String defaultUpstream, List<String> wsPaths,
                      List<Route> routes, List<ElrNginxProperties.UpstreamDef> upstreams,
                      String source) {
        this.version = version;
        this.defaultUpstream = defaultUpstream;
        this.wsPaths = wsPaths == null ? List.of() : List.copyOf(wsPaths);
        this.routes = routes == null ? List.of() : List.copyOf(routes);
        this.upstreams = upstreams == null ? List.of() : List.copyOf(upstreams);
        this.source = source;
    }

    /** 路由前缀 → 上游名。 */
    public record Route(String pathPrefix, String upstream) {
    }

    /**
     * 按前缀长度降序排序，保证「最长前缀优先」匹配（如 /api/dns/ 优先于 /api/）。
     */
    public List<Route> sortedRoutes() {
        List<Route> copy = new ArrayList<>(routes);
        copy.sort(Comparator.comparingInt((Route r) -> r.pathPrefix() == null ? 0 : r.pathPrefix().length())
                .reversed());
        return copy;
    }

    /**
     * 校验：宁可启动失败，也不要带病上线。
     *
     * @throws IllegalStateException 配置非法
     */
    public void validate() {
        if (upstreams.isEmpty()) {
            throw new IllegalStateException("上游列表为空：至少需要一个上游集群（source=" + source + "）");
        }
        for (ElrNginxProperties.UpstreamDef up : upstreams) {
            if (up.getName() == null || up.getName().isBlank()) {
                throw new IllegalStateException("存在 name 为空的上游（source=" + source + "）");
            }
            if (up.getServers() == null || up.getServers().isEmpty()) {
                throw new IllegalStateException("上游 " + up.getName() + " 至少需要一个 server");
            }
            for (ElrNginxProperties.ServerDef s : up.getServers()) {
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
        String def = defaultUpstream;
        if (def != null && !def.isBlank() && upstreams.stream().noneMatch(u -> def.equals(u.getName()))) {
            throw new IllegalStateException("default-upstream=" + def + " 在上游列表中不存在");
        }
        for (Route r : routes) {
            if (r.pathPrefix() == null || r.pathPrefix().isBlank()) {
                throw new IllegalStateException("路由 pathPrefix 不能为空");
            }
            if (r.upstream() == null || upstreams.stream().noneMatch(u -> r.upstream().equals(u.getName()))) {
                throw new IllegalStateException("路由 " + r.pathPrefix() + " 指向不存在的上游: " + r.upstream());
            }
        }
    }

    public long getVersion() { return version; }
    public String getDefaultUpstream() { return defaultUpstream; }
    public List<String> getWsPaths() { return wsPaths; }
    public List<Route> getRoutes() { return routes; }
    public List<ElrNginxProperties.UpstreamDef> getUpstreams() { return upstreams; }
    public String getSource() { return source; }
}

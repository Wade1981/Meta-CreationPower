package com.elr.gateway.service.store;

import com.elr.gateway.service.SessionManager;

/**
 * 会话存储抽象。
 *
 * <p><b>为什么需要它：</b>
 * ELR 网关面向“分布式集群分发”场景，设计上要求<b>网关节点无状态化</b>——
 * 任何节点都不应把会话 / 令牌这类可变状态留在本地内存，否则会出现
 * “节点 A 登录成功、请求被 Nginx 轮询到节点 B 后 401”的经典集群问题。</p>
 *
 * <p>因此这里把会话状态抽象为可插拔存储：</p>
 * <ul>
 *   <li>{@link InMemorySessionStore}：单机默认实现，零外部依赖；</li>
 *   <li>{@link RedisSessionStore}：集群实现，多节点共享会话 / 令牌，
 *       通过 {@code gateway.session.store-mode=redis} 开启。</li>
 * </ul>
 *
 * <p>方法为阻塞式语义。调用方若运行在事件循环（Reactor Netty）线程上，
 * 需自行切换到弹性线程池，避免阻塞网络线程（过滤器层已处理）。</p>
 */
public interface SessionStore {

    /**
     * 保存或覆盖会话（含过期时间）。
     */
    void save(SessionManager.SessionInfo session);

    /**
     * 按令牌查找会话；不存在或已过期返回 {@code null}。
     */
    SessionManager.SessionInfo find(String sessionToken);

    /**
     * 删除会话，并同步清理“用户名 -> 令牌”索引。
     */
    void delete(String sessionToken);

    /**
     * 按用户名查找其当前有效会话；无有效会话返回 {@code null}。
     */
    SessionManager.SessionInfo findByUsername(String username);

    /**
     * 用户名是否存在有效会话。
     */
    boolean existsByUsername(String username);

    /**
     * 当前有效会话数量（用于状态展示，集群模式下为全局数量）。
     */
    int size();

    /**
     * 清理过期会话及其索引，避免索引只增不减。
     */
    void cleanupExpired();

    /**
     * 存储模式标识：{@code memory} 或 {@code redis}，用于启动日志与状态自检。
     */
    String mode();
}

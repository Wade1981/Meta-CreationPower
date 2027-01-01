package com.elr.nginx.upstream;

import java.util.List;

/**
 * 负载均衡策略。
 *
 * <p>入参只包含**可用**节点（调用方已按 {@link UpstreamServer#available()} 过滤），
 * 因此实现类无需再关心健康与熔断，只负责"怎么选"。</p>
 */
public interface LoadBalancer {

    /** 策略名（用于配置与状态展示）。 */
    String name();

    /**
     * 从可用节点中选出一个。
     *
     * @param servers 非空可用节点列表
     * @return 选中的节点；列表为空时返回 null
     */
    UpstreamServer pick(List<UpstreamServer> servers);
}

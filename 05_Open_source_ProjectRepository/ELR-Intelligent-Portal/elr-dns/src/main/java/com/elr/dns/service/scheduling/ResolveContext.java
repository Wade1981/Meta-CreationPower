package com.elr.dns.service.scheduling;

/**
 * 一次解析的输入上下文。
 *
 * <p>把「域名 + 客户端 IP」显式建模成上下文对象，而不是给 {@link SchedulingStrategy#select}
 * 堆更多参数；后续若加入「客户端运营商」「协议」「去程 RTT」等信息，只需扩展本记录。</p>
 *
 * @param domainName 被解析的域名
 * @param clientIp   HTTP 请求头 {@code X-Forwarded-For} 的原始值（可能是逗号分隔的多跳列表）
 */
public record ResolveContext(String domainName, String clientIp) {
}

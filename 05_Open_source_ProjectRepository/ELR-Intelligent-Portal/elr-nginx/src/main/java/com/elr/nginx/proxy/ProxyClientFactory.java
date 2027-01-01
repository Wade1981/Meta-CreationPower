package com.elr.nginx.proxy;

import com.elr.nginx.config.ElrNginxProperties;
import io.netty.channel.ChannelOption;
import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import reactor.netty.http.client.HttpClient;
import reactor.netty.resources.ConnectionProvider;

import java.time.Duration;

/**
 * 上游 HTTP 客户端（连接池 + 超时）。
 *
 * <p><b>性能关键点：连接复用。</b>经典 Nginx 快，很大一部分来自与上游的
 * Keep-Alive 长连接池——省掉每个请求的 TCP 三次握手（跨机房时还要省掉 TLS 握手）。
 * 若每次都新建连接，QPS 与延迟都会显著劣化。</p>
 *
 * <p><b>超时三件套</b>：连接（connect）、响应（response）、取连接等待（pendingAcquire）。
 * 三者缺一不可：只有 connect 超时的话，连接池被占满时请求会静默排队到天荒地老。</p>
 */
@Component
public class ProxyClientFactory {

    private static final Logger log = LoggerFactory.getLogger(ProxyClientFactory.class);

    private static final String POOL_NAME = "elr-edge-upstream";

    private final ElrNginxProperties properties;
    private final HttpClient httpClient;
    private final ConnectionProvider connectionProvider;

    public ProxyClientFactory(ElrNginxProperties properties) {
        this.properties = properties;

        this.connectionProvider = ConnectionProvider.builder(POOL_NAME)
                .maxConnections(Math.max(16, properties.getProxy().getMaxConnections()))
                .pendingAcquireTimeout(Duration.ofMillis(properties.getProxy().getPendingAcquireTimeoutMs()))
                .maxIdleTime(Duration.ofMillis(properties.getProxy().getMaxIdleTimeMs()))
                .evictInBackground(Duration.ofSeconds(30))
                .lifo()
                .build();

        this.httpClient = HttpClient.create(connectionProvider)
                .option(ChannelOption.CONNECT_TIMEOUT_MILLIS, properties.getProxy().getConnectTimeoutMs())
                .option(ChannelOption.TCP_NODELAY, true)
                .responseTimeout(Duration.ofMillis(properties.getProxy().getResponseTimeoutMs()))
                .keepAlive(true)
                // 不自动加 Accept-Encoding：压缩协商属于客户端与上游之间的事，中间层不得篡改
                .compress(false)
                // 重定向语义必须原样交给客户端，边缘不能替客户端跳转
                .followRedirect(false)
                .httpResponseDecoder(spec -> spec
                        .maxInitialLineLength(8192)
                        .maxHeaderSize(16384)
                        .maxChunkSize(16384));

        log.info("上游客户端已就绪：pool={}, maxConnections={}, connectTimeout={}ms, responseTimeout={}ms",
                POOL_NAME, properties.getProxy().getMaxConnections(),
                properties.getProxy().getConnectTimeoutMs(), properties.getProxy().getResponseTimeoutMs());
    }

    public HttpClient httpClient() {
        return httpClient;
    }

    public ElrNginxProperties getProperties() {
        return properties;
    }

    @PreDestroy
    public void shutdown() {
        try {
            connectionProvider.dispose();
            log.info("上游客户端连接池已释放");
        } catch (Exception e) {
            log.debug("释放上游连接池异常（忽略）：{}", e.getMessage());
        }
    }
}

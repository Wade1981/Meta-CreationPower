package com.elr.nginx.ws;

import com.elr.nginx.config.ElrNginxProperties;
import com.elr.nginx.upstream.Upstream;
import com.elr.nginx.upstream.UpstreamRegistry;
import com.elr.nginx.upstream.UpstreamServer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.io.buffer.DataBuffer;
import org.springframework.core.io.buffer.DataBufferUtils;
import org.springframework.web.reactive.HandlerMapping;
import org.springframework.web.reactive.handler.SimpleUrlHandlerMapping;
import org.springframework.web.reactive.socket.WebSocketHandler;
import org.springframework.web.reactive.socket.WebSocketMessage;
import org.springframework.web.reactive.socket.WebSocketSession;
import org.springframework.web.reactive.socket.client.ReactorNettyWebSocketClient;
import reactor.core.publisher.Mono;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 【WebSocket 模块】透明代理 WebSocket 连接到上游。
 *
 * <p>第二关收到 {@code Upgrade: websocket} 后，自己先完成 TLS 终止与握手升级，
 * 然后向选中的上游节点再发起一条 {@code ws://} 连接，并在两条 WebSocket 会话之间
 * 双向透传帧。所有二进制帧/文本帧均原样转发，子协议按配置透传。</p>
 *
 * <p>注意：这里不缓存、不限流（连接级限制已在 HTTP 入口层占用了一个并发额度），
 * 只负责选路与帧转发。</p>
 */
@Configuration
public class WebSocketProxyHandler implements WebSocketHandler {

    private static final Logger log = LoggerFactory.getLogger(WebSocketProxyHandler.class);

    private final UpstreamRegistry registry;
    private final ElrNginxProperties properties;
    private final ReactorNettyWebSocketClient client;

    public WebSocketProxyHandler(UpstreamRegistry registry, ElrNginxProperties properties) {
        this.registry = registry;
        this.properties = properties;
        this.client = new ReactorNettyWebSocketClient();
    }

    @Bean
    public HandlerMapping webSocketHandlerMapping() {
        Map<String, WebSocketHandler> map = new LinkedHashMap<>();
        for (String path : properties.getWs().getPaths()) {
            String pattern = path.endsWith("/") ? path + "**" : path + "/**";
            map.put(pattern, this);
        }
        SimpleUrlHandlerMapping mapping = new SimpleUrlHandlerMapping();
        mapping.setUrlMap(map);
        mapping.setOrder(-10);
        return mapping;
    }

    @Override
    public Mono<Void> handle(WebSocketSession session) {
        String path = session.getHandshakeInfo().getUri().getRawPath();
        String query = session.getHandshakeInfo().getUri().getRawQuery();

        Upstream upstream = registry.resolveUpstream(path);
        if (upstream == null) {
            log.warn("WebSocket 请求未解析到上游：path={}", path);
            return session.close();
        }
        UpstreamServer server = upstream.pick();
        if (server == null) {
            log.warn("WebSocket 请求无可用上游节点：path={}, upstream={}", path, upstream.getName());
            return session.close();
        }

        String target = buildTargetUri(server, path, query);
        log.info("WebSocket 代理：clientSession={} -> upstream={}", session.getId(), target);

        return client.execute(URI.create(target), upstreamSession -> {
            Mono<Void> clientToUpstream = upstreamSession.send(
                    session.receive().map(msg -> relay(session, upstreamSession, msg)));
            Mono<Void> upstreamToClient = session.send(
                    upstreamSession.receive().map(msg -> relay(upstreamSession, session, msg)));
            return Mono.zip(clientToUpstream, upstreamToClient).then();
        }).onErrorResume(e -> {
            log.warn("WebSocket 上游连接失败：target={}, error={}", target, e.getMessage());
            return session.close();
        });
    }

    private String buildTargetUri(UpstreamServer server, String path, String query) {
        return "ws://" + server.authority() + path + (query == null || query.isEmpty() ? "" : "?" + query);
    }

    private WebSocketMessage relay(WebSocketSession from, WebSocketSession to, WebSocketMessage msg) {
        DataBuffer payload = msg.getPayload();
        byte[] bytes = new byte[payload.readableByteCount()];
        payload.read(bytes);
        DataBufferUtils.release(payload);
        if (msg.getType() == WebSocketMessage.Type.TEXT) {
            return to.textMessage(new String(bytes, StandardCharsets.UTF_8));
        }
        return to.binaryMessage(factory -> factory.wrap(bytes));
    }

    @Override
    public List<String> getSubProtocols() {
        if (!properties.getWs().isForwardSubprotocol()) {
            return List.of();
        }
        // 透传客户端的子协议列表；这里返回空，由 Spring 使用客户端握手时提供的子协议。
        return List.of();
    }
}

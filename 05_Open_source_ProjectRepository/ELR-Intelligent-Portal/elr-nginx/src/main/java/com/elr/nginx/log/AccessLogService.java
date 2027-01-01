package com.elr.nginx.log;

import com.elr.nginx.config.ElrNginxProperties;
import jakarta.annotation.PostConstruct;
import jakarta.annotation.PreDestroy;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;

/**
 * 【日志模块】结构化访问日志。
 *
 * <p><b>为什么不用同步写：</b>磁盘 I/O 的抖动会直接变成请求延迟尖刺。
 * 这里用有界队列 + 后台线程批量落盘：**队列满时丢弃并计数，绝不阻塞请求线程**——
 * 宁可少记几条日志，也不能让日志把整个边缘拖慢。</p>
 *
 * <p><b>输出格式</b>（单行 key=value，便于 Filebeat/Loki 直接解析，无需正则）：</p>
 * <pre>
 * ts=2026-09-12T10:20:30.123+08:00 rid=8f3c ip=203.0.113.7 method=GET path=/api/user/profile
 * status=200 upstream=127.0.0.1:8080 bytes=1024 rt=12ms cache=HIT try=1 ua="..."
 * </pre>
 *
 * <p><b>隐私：</b>默认不记录 query 串（其中可能含令牌、验证码、手机号），需要时显式开启。</p>
 */
@Component
public class AccessLogService {

    private static final Logger log = LoggerFactory.getLogger(AccessLogService.class);

    private static final DateTimeFormatter TS_FORMAT = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss.SSSXXX");

    private final ElrNginxProperties properties;
    private final BlockingQueue<String> queue;

    private final AtomicLong written = new AtomicLong();
    private final AtomicLong dropped = new AtomicLong();

    private volatile boolean running = true;
    private Thread writer;
    private BufferedWriter out;

    public AccessLogService(ElrNginxProperties properties) {
        this.properties = properties;
        this.queue = new ArrayBlockingQueue<>(Math.max(256, properties.getAccessLog().getQueueCapacity()));
    }

    @PostConstruct
    public void init() {
        if (!properties.getAccessLog().isEnabled()) {
            log.info("访问日志已关闭（elr.nginx.access-log.enabled=false）");
            return;
        }
        try {
            Path path = Path.of(properties.getAccessLog().getFile()).toAbsolutePath().normalize();
            Path parent = path.getParent();
            if (parent != null) {
                Files.createDirectories(parent);
            }
            this.out = Files.newBufferedWriter(path, StandardCharsets.UTF_8,
                    StandardOpenOption.CREATE, StandardOpenOption.APPEND, StandardOpenOption.WRITE);
        } catch (IOException e) {
            // 日志不可写不应导致边缘不可用：退化为仅输出到控制台
            log.error("访问日志文件不可写，将仅输出到应用日志：{}", e.getMessage());
            this.out = null;
            return;
        }

        this.writer = new Thread(this::drainLoop, "elr-edge-access-log");
        this.writer.setDaemon(true);
        this.writer.start();
        log.info("访问日志已开启：file={}, queueCapacity={}",
                properties.getAccessLog().getFile(), queue.size());
    }

    @PreDestroy
    public void shutdown() {
        running = false;
        if (writer != null) {
            writer.interrupt();
        }
        flushRemaining();
        if (out != null) {
            try {
                out.flush();
                out.close();
            } catch (IOException e) {
                log.debug("关闭访问日志失败（忽略）：{}", e.getMessage());
            }
        }
    }

    /** 记录一条访问日志。永不抛出异常、永不阻塞。 */
    public void record(AccessLogEntry entry) {
        if (!properties.getAccessLog().isEnabled()) {
            return;
        }
        String line = format(entry);
        if (out == null) {
            log.info("ACCESS {}", line);
            return;
        }
        if (!queue.offer(line)) {
            dropped.incrementAndGet();
        }
    }

    /** 结构化日志行。 */
    public String format(AccessLogEntry e) {
        StringBuilder sb = new StringBuilder(256);
        sb.append("ts=").append(OffsetDateTime.now().format(TS_FORMAT))
                .append(" rid=").append(nullSafe(e.requestId()))
                .append(" ip=").append(nullSafe(e.clientIp()))
                .append(" method=").append(nullSafe(e.method()))
                .append(" path=").append(quoteIfNeeded(pathOf(e)))
                .append(" status=").append(e.status())
                .append(" upstream=").append(nullSafe(e.upstream()))
                .append(" bytes=").append(e.bytes())
                .append(" rt=").append(e.rtMs()).append("ms")
                .append(" cache=").append(nullSafe(e.cache()))
                .append(" try=").append(e.attempt())
                .append(" tls=").append(e.tls() ? "on" : "off");
        if (e.userAgent() != null && !e.userAgent().isBlank()) {
            sb.append(" ua=").append('"').append(truncate(e.userAgent(), 180).replace("\"", "'")).append('"');
        }
        if (e.error() != null && !e.error().isBlank()) {
            sb.append(" error=").append(quoteIfNeeded(truncate(e.error(), 200)));
        }
        return sb.toString();
    }

    private String pathOf(AccessLogEntry e) {
        String path = e.path() == null ? "-" : e.path();
        if (properties.getAccessLog().isIncludeQuery() && e.query() != null && !e.query().isBlank()) {
            return path + "?" + e.query();
        }
        return path;
    }

    public Map<String, Object> stats() {
        return Map.of(
                "enabled", properties.getAccessLog().isEnabled(),
                "file", properties.getAccessLog().getFile(),
                "written", written.get(),
                "dropped", dropped.get(),
                "queueDepth", queue.size());
    }

    public long getWritten() { return written.get(); }
    public long getDropped() { return dropped.get(); }

    // ------------------------------------------------------------------
    // 后台落盘
    // ------------------------------------------------------------------

    private void drainLoop() {
        long flushInterval = Math.max(100L, properties.getAccessLog().getFlushIntervalMs());
        List<String> batch = new ArrayList<>(256);
        while (running) {
            try {
                String first = queue.poll(flushInterval, TimeUnit.MILLISECONDS);
                if (first == null) {
                    continue;
                }
                batch.clear();
                batch.add(first);
                queue.drainTo(batch, 512);
                writeBatch(batch);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                break;
            } catch (Exception e) {
                log.warn("写访问日志失败（已忽略本批次）：{}", e.getMessage());
            }
        }
    }

    private void writeBatch(List<String> batch) throws IOException {
        if (out == null) {
            return;
        }
        for (String line : batch) {
            out.write(line);
            out.write('\n');
        }
        out.flush();
        written.addAndGet(batch.size());
    }

    private void flushRemaining() {
        if (out == null) {
            return;
        }
        List<String> batch = new ArrayList<>();
        queue.drainTo(batch);
        if (!batch.isEmpty()) {
            try {
                writeBatch(batch);
            } catch (IOException e) {
                log.debug("退出前冲刷访问日志失败（忽略）：{}", e.getMessage());
            }
        }
    }

    private static String nullSafe(String value) {
        return value == null || value.isBlank() ? "-" : value;
    }

    private static String quoteIfNeeded(String value) {
        if (value == null || value.isEmpty()) {
            return "-";
        }
        return value.indexOf(' ') >= 0 ? '"' + value.replace("\"", "'") + '"' : value;
    }

    private static String truncate(String value, int max) {
        return value.length() <= max ? value : value.substring(0, max) + "…";
    }

    /** 一条访问日志的字段。 */
    public record AccessLogEntry(String requestId, String clientIp, String method, String path, String query,
                                 int status, String upstream, long bytes, long rtMs,
                                 String cache, int attempt, boolean tls, String userAgent, String error) {
    }
}

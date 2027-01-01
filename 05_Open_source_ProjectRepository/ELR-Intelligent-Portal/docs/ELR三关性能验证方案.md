# ELR 三关性能验证方案

> 文档性质：硅基交付文档（测试设计方案）
> 对应缺口：价值评估报告 §4.2 / §7.2 —— "性能机制完备，但**没有任何压测数据**，性能价值始终是假设"
> 验证对象：`elr-dns`(8082) / `elr-nginx`(8081/443/80) / `elr-gateway`(8080) 及端到端链路
> 版本 / 日期：V1.0 / 2026-09-12

---

## 一、为什么必须做

价值评估给出的结论是"**性能机制 4 星，兑现 2 星**"：

| 已有机制（实测） | 缺什么 |
| --- | --- |
| 上游连接池 Keep-Alive 复用（`max-connections:1024`） | 不知道单节点每秒能扛多少请求 |
| 有界缓冲 / 零缓冲流式转发 | 不知道 P99 是多少 |
| 异步访问日志（队列 8192） | 不知道瓶颈落在哪一层 |
| 静态缓存 + ETag/304 | 不知道"是否需要内核级方案" |
| SWRR 平滑加权 | 不知道扩容比例该怎么定 |

**没有压测数据，下面三件事都无法决策**：

1. 单节点容量 → 无法算需要几台机器；
2. 瓶颈层级 → 优化无的放矢；
3. **是否要回退到内核级方案（Nginx/DPDK）** → 这是价值评估里悬而未决的核心问题，只能靠数据回答。

---

## 二、验证目标与验收基线

### 2.1 目标

| # | 目标 | 产出 |
| --- | --- | --- |
| V1 | 测出三关**各自**单节点容量与延迟分布 | 分层容量表 |
| V2 | 测出**端到端**链路容量，识别最弱一环 | 端到端容量 + 瓶颈层 |
| V3 | 找出**性能拐点**（QPS 不再增长 / P99 陡增的并发点） | 拐点并发数 |
| V4 | 验证限流、缓存、健康摘除在压力下的正确性 | 功能-性能交叉验证 |
| V5 | 给出**是否引入内核级方案**的量化结论 | 决策建议 |
| V6 | 建立**可重复执行**的压测资产（脚本 + 报告模板） | 可回归 |

### 2.2 验收基线（初始建议值，**待碳基核定**）

**环境假设**：8 vCPU / 16 GB / Linux x86_64 / JDK 21 / `-Xms4g -Xmx4g -XX:+UseG1GC` / 压测机与被测机分离。

| 编号 | 层级 | 场景 | 目标 QPS | P99 | 错误率 |
| --- | --- | --- | --- | --- | --- |
| S1 | 第一关 | `GET /api/dns/resolve`（memory、固定域名、地域命中） | ≥ 15,000 | < 5 ms | 0 |
| S3 | 第二关 | 明文 HTTP 转发到 mock 上游（无 TLS） | ≥ 25,000 | < 15 ms | 0 |
| S4 | 第二关 | HTTPS/TLS 转发 | ≥ 8,000 | < 30 ms | 0 |
| S5 | 第二关 | 静态缓存命中（`.js`，304/200） | ≥ 40,000 | < 5 ms | 0 |
| S7 | 第三关 | 网关路由转发到 mock 上游（免鉴权路径） | ≥ 20,000 | < 20 ms | 0 |
| S9 | 端到端 | 客户端 → nginx → gateway → mock | ≥ 8,000 | < 50 ms | < 0.1% |

> **基线来源说明**：上表是 Java 21 + Netty/Reactor 在 8C 上的**经验区间**，用于给压测一个"合格/不合格"的判据，**不是承诺指标**。最终基线应由业务容量需求倒推（如"峰值为 1 万 QPS × 2 倍余量" → 单节点 2 万 QPS 即可）。
> **S4 明显低于 S3 是正常的**：TLS 握手与加解密是硬成本，这是所有边缘层的共性。

---

## 三、压测前置条件（**这一节是成败关键**）

### 3.1 ⚠️ 必须先解决：`elr-nginx` 会限流掉压测器自己

实测 `elr-nginx/src/main/resources/application.yml`：

```yaml
elr.nginx.limits.rate:
  enabled: true
  default-rps: 200          # ← 单 IP 每秒 200 请求
  default-burst: 400        # ← 突发 400
  max-tracked-ips: 100000
elr.nginx.limits.connection:
  enabled: true
  max-per-ip: 200           # ← 单 IP 并发连接 200
```

**后果**：从单台压测机压 `elr-nginx`，**请求在 200 rps 就被自己的限流挡下**，测出来的是"限流器的吞吐"，不是"边缘层的吞吐"。并发也会被卡在 200。

**对策**：新增压测专用 profile `elr-nginx/config/application-bench.yml`（项目已有 `application-prod.yml` 先例）：

```yaml
# 压测专用：只用于容量测量，严禁用于生产
elr:
  nginx:
    limits:
      rate:       { enabled: false }     # 关闭单 IP 限流
      connection: { enabled: false }     # 关闭单 IP 并发上限
    access-log:
      enabled: false                     # 关闭日志，避免日志成为瓶颈
  # 说明：S6 会单独开启限流来验证限流本身，与此 profile 互斥

management:
  endpoints:
    web:
      exposure:
        include: health,info,metrics
```

启动：`java -jar elr-nginx.jar --spring.profiles.active=bench`

> **限流能力本身也要验证**，但那是 **S6 独立场景**（开启限流，验证 200 rps 以上被正确 429）。**容量测量与限流验证必须分开跑**，否则两个结论互相污染。

### 3.2 补齐三关可观测性（现状差异较大）

| 关卡 | 现状（实测） | 需补 |
| --- | --- | --- |
| `elr-nginx` | `management.exposure.include: health,info,metrics` ✅ | 无需改动 |
| `elr-dns` | `include: health` ❌ | 改为 `health,metrics,info` |
| `elr-gateway` | **整个 `management` 段缺失** ❌ | 新增 `management.endpoints.web.exposure.include: health,info,metrics` |

> Micrometer 随 `spring-boot-starter-actuator` 已引入，**零新增依赖**。
> 若后续需要 Prometheus 拉取，再考虑加 `micrometer-registry-prometheus`（**注意：需确认本地 Maven 仓库是否已有该依赖，否则离线构建会失败**；无则可先用 `/actuator/metrics` 端点轮询采集）。

必须能取到的服务端指标：

| 指标 | Micrometer 名称 | 用途 |
| --- | --- | --- |
| 请求量与延迟 | `http.server.requests`（含 `uri`/`status`/`quantile`） | 服务端视角 QPS/P99，与客户端对比 |
| JVM 内存 | `jvm.memory.used` / `jvm.gc.pause` | 判断是否 GC 制约 P99 |
| CPU | `system.cpu.usage` / `process.cpu.usage` | 判断是否 CPU 饱和 |
| 连接数 | `reactor.netty.connection.provider.*`（nginx/gateway） | 判断连接池/连接数瓶颈 |
| 线程/事件循环 | `jvm.threads.live` | 判断线程模型问题 |

### 3.3 需要一个可控的上游靶机（mock 后端）

端到端与网关场景必须有一个**延迟可控**的上游，才能区分"网关自身开销"与"下游耗时"。建议新增零依赖单文件 mock：

```java
// ELR-Project/bench/MockUpstream.java   —— JDK 自带 HttpServer，零依赖
// 用法: java MockUpstream.java 9090 0          （0ms 延迟）
//       java MockUpstream.java 9090 20         （固定 20ms 延迟，用于模拟真实下游）
import com.sun.net.httpserver.*;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;

public class MockUpstream {
    public static void main(String[] args) throws Exception {
        int port = args.length > 0 ? Integer.parseInt(args[0]) : 9090;
        long delayMs = args.length > 1 ? Long.parseLong(args[1]) : 0;
        var server = HttpServer.create(new InetSocketAddress(port), 1024);
        server.createContext("/bench", ex -> {
            if (delayMs > 0) { try { Thread.sleep(delayMs); } catch (InterruptedException ignored) {} }
            byte[] body = "{\"ok\":true}".getBytes(StandardCharsets.UTF_8);
            ex.getResponseHeaders().add("Content-Type", "application/json");
            ex.sendResponseHeaders(200, body.length);
            ex.getResponseBody().write(body);
            ex.close();
        });
        server.createContext("/healthz", ex -> {
            ex.sendResponseHeaders(200, -1); ex.close();
        });
        server.setExecutor(java.util.concurrent.Executors.newVirtualThreadPerTaskExecutor());
        server.start();
        System.out.println("mock upstream on :" + port + " delay=" + delayMs + "ms");
    }
}
```

### 3.4 环境纪律

| 要求 | 说明 |
| --- | --- |
| **压测机与被测机分离** | 同机压 `localhost` 会让压测器与被测服务争抢 CPU，数据不可信。若资源所限必须同机，**报告须显著标注"仅作相对对比，绝对值不可采信"** |
| 关闭无关负载 | 关闭 IDE、杀软扫描、Windows 更新、其他 JVM |
| 固定 JVM 参数 | 三关统一 `-Xms4g -Xmx4g -XX:+UseG1GC`，报告记录完整启动命令 |
| 充分预热 | 每轮正式测量前先跑 30 s 预热（JIT 编译 + 连接池填充），**预热数据不计入结果** |
| 时间同步 | 压测机与被测机时钟同步，否则无法对齐监控曲线 |
| 网络 | 千兆以上直连；确保压测机出口不成为瓶颈（同时观察压测机 CPU/网卡） |

---

## 四、压测工具选型

### 4.1 硬约束

- 本地 Maven 仓库无压测相关依赖（已实测 `com/` 下仅 alibaba / baomidou / fasterxml 等，**无 JMeter、无 k6**）；
- Windows 环境下 `wrk` 需要 WSL/Cygwin，不可直接使用；
- 项目风格偏好**零新增依赖**。

### 4.2 选型对比

| 工具 | 离线可用 | Windows | 需安装 | 单机可达 QPS | 结论 |
| --- | --- | --- | --- | --- | --- |
| **自研 Java 单文件压测器** | ✅ | ✅ | 否（`java X.java` 直跑） | 高（Java 21 虚拟线程 + 非阻塞 HttpClient） | ✅ **主选** |
| k6 | 需下载单文件 exe | ✅ | 否 | 很高 | 交叉验证（可选） |
| hey | 需下载 | ✅ | 否 | 中 | 交叉验证（可选） |
| JMeter | ❌ | ✅ | 是 | 中 | 报告完善，但不满足离线约束 |
| wrk | ❌（需 WSL） | 部分 | 是 | 很高 | 不适用 |
| PowerShell 并发 | ✅ | ✅ | 否 | 低（< 3,000） | ❌ 精度不足，仅冒烟 |

**结论**：以**自研 Java 单文件压测器**为主，因为它同时满足"零安装、跨平台、可复现、指标可控"；如有条件再用 k6/hey 做**交叉验证**（两台工具测出的数字若差 20% 以上，说明压测器自身是瓶颈，必须排查）。

### 4.3 压测器设计要求

| 要求 | 说明 |
| --- | --- |
| 并发承载 | Java 21 **虚拟线程**（`Executors.newVirtualThreadPerTaskExecutor()`），单机可承载上万并发 |
| HTTP 客户端 | `java.net.http.HttpClient`（非阻塞、支持连接池与 Keep-Alive） |
| **连接池上限必须显式配置** | 默认 `maxConnections` 不足会成为瓶颈：设为 `≥ 并发数 × 1.2` |
| 加压模式 | ① 定压（固定并发跑 N 秒）② 阶梯（并发递增，每档跑 M 秒）③ 尖峰（瞬时冲高） |
| 延迟统计 | 采样延迟值 → 排序取分位，或按 1 ms 分桶计数（内存可控） |
| 输出 | 控制台表 + **CSV 落盘**（便于画曲线、归档） |
| 超时 | 单请求超时显式设置，超时计入错误而不是挂住 |
| 幂等 | 支持固定 URL、随机 URL（避免缓存干扰）、header 注入（JWT / X-Forwarded-For） |

### 4.4 压测器参考实现（可直接运行）

保存为 `ELR-Project/bench/LoadTest.java`，用 `java LoadTest.java ...` 直接运行，**无需 Maven、无需编译**：

```java
// ELR 零依赖压测器 —— JDK 21 单文件源码模式运行
// 用法:
//   java LoadTest.java --url http://10.0.0.1:8081/healthz --concurrency 500 --duration 60
//   java LoadTest.java --url https://api.elr.com/healthz --insecure --concurrency 200 --duration 60
//   java LoadTest.java --url ... --concurrency 100,200,400,800 --step-duration 30   (阶梯)
import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

public class LoadTest {

    public static void main(String[] args) throws Exception {
        String url = arg(args, "--url", "http://127.0.0.1:8081/healthz");
        String[] concSteps = arg(args, "--concurrency", "200").split(",");
        int stepSeconds  = Integer.parseInt(arg(args, "--step-duration", "60"));
        int timeoutSec   = Integer.parseInt(arg(args, "--timeout", "10"));
        boolean insecure = has(args, "--insecure");
        String csv       = arg(args, "--csv", "bench-result.csv");

        HttpClient.Builder cb = HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(3))
                .followRedirects(HttpClient.Redirect.NEVER)
                .executor(Executors.newVirtualThreadPerTaskExecutor());
        // 【关键】连接池上限必须 >= 并发数，否则压测器自身成为瓶颈
        int maxConc = Arrays.stream(concSteps).mapToInt(Integer::parseInt).max().orElse(200);
        cb.version(HttpClient.Version.HTTP_1_1);
        System.setProperty("jdk.httpclient.connectionPoolSize", String.valueOf(maxConc * 2));
        if (insecure) {
            System.setProperty("jdk.internal.httpclient.disableHostnameVerification", "true");
        }
        HttpClient client = cb.build();

        System.out.printf("%-10s %-12s %-10s %-10s %-10s %-10s %-10s%n",
                "并发", "QPS", "P50(ms)", "P90(ms)", "P99(ms)", "P999(ms)", "错误率");
        List<String> rows = new ArrayList<>();
        rows.add("concurrency,qps,p50,p90,p99,p999,max,errors,errorRate,statusDist");

        for (String step : concSteps) {
            int concurrency = Integer.parseInt(step.trim());
            Run r = run(client, url, concurrency, stepSeconds, timeoutSec);
            System.out.printf("%-10d %-12.1f %-10.2f %-10.2f %-10.2f %-10.2f %-10s%n",
                    concurrency, r.qps, r.p50, r.p90, r.p99, r.p999,
                    String.format("%.4f%%", r.errorRate * 100));
            rows.add(concurrency + "," + r.qps + "," + r.p50 + "," + r.p90 + "," + r.p99
                    + "," + r.p999 + "," + r.max + "," + r.errors + ","
                    + r.errorRate + ",\"" + r.statusDist + "\"");
        }
        java.nio.file.Files.write(java.nio.file.Path.of(csv), rows);
        System.out.println("\nCSV 已写入: " + csv);
    }

    record Run(double qps, double p50, double p90, double p99, double p999,
               double max, long errors, double errorRate, String statusDist) {}

    static Run run(HttpClient client, String url, int concurrency, int seconds, int timeoutSec)
            throws Exception {
        long[] lat = new long[2_000_000];           // 1ms 分桶，最多 200 万样本
        AtomicInteger bucket = new AtomicInteger();
        AtomicLong total = new AtomicLong(), errors = new AtomicLong();
        ConcurrentHashMap<Integer, AtomicLong> status = new ConcurrentHashMap<>();
        AtomicBoolean stop = new AtomicBoolean(false);

        Thread[] workers = new Thread[concurrency];
        for (int i = 0; i < concurrency; i++) {
            workers[i] = Thread.ofVirtual().start(() -> {
                HttpRequest req = HttpRequest.newBuilder(URI.create(url))
                        .timeout(Duration.ofSeconds(timeoutSec)).GET().build();
                while (!stop.get()) {
                    long t0 = System.nanoTime();
                    try {
                        HttpResponse<Void> resp = client.send(req, HttpResponse.BodyHandlers.discarding());
                        long cost = System.nanoTime() - t0;
                        int b = bucket.getAndIncrement();
                        if (b < lat.length) lat[b] = cost;
                        total.incrementAndGet();
                        status.computeIfAbsent(resp.statusCode(), k -> new AtomicLong()).incrementAndGet();
                    } catch (Exception e) {
                        errors.incrementAndGet(); total.incrementAndGet();
                    }
                }
            });
        }

        Thread.sleep(seconds * 1000L);
        stop.set(true);
        for (Thread w : workers) w.join(5000);

        int n = Math.min(bucket.get(), lat.length);
        long[] arr = Arrays.copyOf(lat, n);
        Arrays.sort(arr);
        long wallNanos = seconds * 1_000_000_000L;
        return new Run(
                total.get() * 1e9 / wallNanos,
                p(arr, 0.50) / 1e6, p(arr, 0.90) / 1e6,
                p(arr, 0.99) / 1e6, p(arr, 0.999) / 1e6,
                n == 0 ? 0 : arr[n - 1] / 1e6,
                errors.get(), total.get() == 0 ? 0 : (double) errors.get() / total.get(),
                status.toString());
    }

    static long p(long[] sorted, double q) {
        if (sorted.length == 0) return 0;
        int idx = (int) Math.ceil(q * sorted.length) - 1;
        return sorted[Math.max(0, Math.min(idx, sorted.length - 1))];
    }

    static String arg(String[] a, String k, String d) {
        for (int i = 0; i + 1 < a.length; i++) if (a[i].equals(k)) return a[i + 1];
        return d;
    }
    static boolean has(String[] a, String k) { return Arrays.asList(a).contains(k); }
}
```

**使用注意**：

| 注意点 | 说明 |
| --- | --- |
| 连接池 | `jdk.httpclient.connectionPoolSize` 必须在 `HttpClient` 创建**之前**设置（示例已在 `build()` 前设置） |
| `--insecure` | HTTPS 场景跳过证书校验用于压测；**需要额外设置 JVM 属性**，若仍失败则改用自签证书导入 truststore 或压 http/8081 |
| 内存 | `lat[]` 固定 200 万样本 = 16 MB，够用；如需更长压测请用分桶计数替代全量采样 |
| 阶梯模式 | 传 `--concurrency 100,200,400,800` 即自动逐档加压并汇总成表 |
| **压测机自检** | 压测时观察压测机 CPU：若 > 80%，说明**压测器是瓶颈**，需增设压测机或降低单机并发 |

---

## 五、压测场景矩阵

### 5.1 拓扑

```
 ┌──────────────┐                                   ┌─────────────────────────────┐
 │  压测机 A     │                                   │        被测机 B（8C16G）      │
 │  LoadTest    │─────── 1GbE 直连 ────────────────► │                             │
 │  + 监控       │                                   │  elr-nginx   :8081 (bench)  │
 └──────────────┘                                   │  elr-nginx   :443  (TLS)    │
         │                                          │  elr-gateway :8080          │
         │  采集服务端指标                             │  elr-dns     :8082          │
         └────────► /actuator/metrics ───────────────►│  MockUpstream:9090          │
                                                    └─────────────────────────────┘
 说明：S3/S5/S6 直压 elr-nginx；S7 直压 elr-gateway；S1/S2 直压 elr-dns；S9 走完整链路
```

### 5.2 场景表

| 编号 | 目标层 | 请求 | 关键配置 | 并发阶梯 | 验证点 |
| --- | --- | --- | --- | --- | --- |
| **S1** | 第一关 | `GET :8082/api/dns/resolve?domain=api.elr.com` | memory、固定 `X-Forwarded-For`（命中 L1） | 50 / 100 / 200 / 400 | 解析层容量与延迟 |
| **S2** | 第一关 | 同上，`X-Forwarded-For` 随机轮换 | memory、`geoip.enabled=true` | 200 | 地域解析（含缓存未命中）开销 |
| **S3** | 第二关 | `GET :8081/healthz`（bench profile） | 明文、限流关闭、日志关闭 | 200 / 500 / 1000 / 2000 | 边缘层纯净转发容量 |
| **S4** | 第二关 | `GET :443/healthz` | TLS、限流关闭 | 200 / 500 / 1000 | TLS 加解密成本 |
| **S5** | 第二关 | `GET :8081/bench/x.js` | 静态缓存命中 | 500 | 缓存加速效果（对比未命中） |
| **S6** | 第二关 | 同 S3，但**开启限流**（默认 profile） | `rate.enabled=true, rps=200` | 500 | 超 200rps 是否正确 429；限流器自身开销 |
| **S7** | 第三关 | `GET :8080/bench/ping` → mock(0ms) | 免鉴权路径、限流熔断待接线 | 200 / 500 / 1000 | 网关路由转发容量 |
| **S8** | 第三关 | 同 S7，分别带 / 不带 JWT | 对比鉴权开销 | 500 | 鉴权对吞吐与 P99 的影响 |
| **S9** | 端到端 | `GET :8081/bench/ping`（nginx→gateway→mock） | bench profile | 200 / 500 / 1000 | 全链路容量 + 最弱环节 |
| **S10** | 稳定性 | 同 S9，定压至拐点的 70% | 长跑 30 min | — | 内存泄漏、GC 恶化、连接池泄漏 |
| **S11** | 下游影响 | `GET :8081/bench/ping`，mock 延迟 20ms | 对比 0ms | 500 | 下游延迟如何放大网关并发占用（Little's Law 验证） |

> **S11 的价值**：下游 20ms 时，若网关并发上限是 200，理论上限吞吐 ≈ 200 / 0.02 = 10,000 QPS。这直接决定"网关需要多少并发余量"，比任何单机空载压测都更贴近生产。

### 5.3 网关压测路由准备

`elr-gateway` 需要在 bench 环境加一条指向 mock 的路由，并加入白名单（避免每次请求都查库鉴权）：

```yaml
# config/gateway-routes.json 增加（bench 环境）
{"routes":[{"id":"bench-route","uri":"http://127.0.0.1:9090","predicates":[{"name":"Path","args":{"_genkey_0":"/bench/**"}}]}]}
```

```yaml
# elr-gateway/src/main/resources/application-bench.yml
gateway:
  auth:
    whitelist:
      - /bench/**
      - /actuator/health
management:
  endpoints:
    web:
      exposure:
        include: health,info,metrics
elr: {}   # bench 环境关闭限流（待限流接线后）
```

---

## 六、执行方法与拐点定位

### 6.1 阶梯加压法（主方法）

```
并发: 100 → 200 → 400 → 800 → 1600   每档 60s（前 30s 预热，后 30s 计入）
       │
       └─► 记录每档 QPS 与 P99，画出「并发-QPS」与「并发-P99」两条曲线
```

**拐点定义（必须量化，避免主观）**：

> 设第 i 档并发为 `Cᵢ`，吞吐为 `Qᵢ`，P99 为 `Lᵢ`。
> **拐点 = 满足以下任一条件的最小 i**：
> 1. `(Qᵢ - Qᵢ₋₁) / Qᵢ₋₁ < 10%` —— 吞吐不再随并发增长；
> 2. `Lᵢ / Lᵢ₋₁ > 2` —— P99 相对前一档翻倍；
> 3. `错误率 > 0.1%` —— 开始出现失败。

**结论口径**：`单节点安全容量 = 拐点吞吐 × 0.7`（留 30% 余量）。

### 6.2 定压长跑（稳定性）

在拐点 70% 负载下定压 30 min，观察：

| 观察项 | 恶化信号 |
| --- | --- |
| P99 趋势 | 随时间单调上升 → 内存/连接池泄漏 |
| 堆使用 | 持续上升不回落 → 泄漏 |
| Full GC 次数 | > 0 且持续增加 → 分配压力过大 |
| 连接数 | 只增不减 → 连接未归还（`pending-acquire-timeout` 相关的泄漏） |
| 错误率 | 后期上升 → 资源耗尽 |

### 6.3 尖峰法（抗突发）

从 0 瞬时冲到目标并发并维持 10 s，观察：是否出现错误、是否触发限流、恢复时间（P99 回落到基线所需时长）。

### 6.4 故障注入（性能 × 可用性交叉）

| 注入 | 期望 |
| --- | --- |
| 杀掉一个 `elr-gateway` 实例 | nginx 在 `fails=2 × interval=5s` ≈ 10 s 内摘除；期间错误率 < 1% |
| 杀掉一个 `elr-nginx` 实例 | elr-dns 在 `interval=30s` + `connect-timeout=2s` 内标记 unhealthy，不再下发其 IP |
| 杀掉 elr-dns | 已建立的连接不受影响（Nginx 不反代 DNS） |
| 上游 mock 全挂 | 网关/nginx 快速失败，不出现长时间挂起 |

> 这是价值评估里"**故障影响面收敛目前是设计结论而非验证结论**"的落地验证。

---

## 七、指标采集与计算口径

### 7.1 客户端侧（压测器输出）

| 指标 | 口径 |
| --- | --- |
| QPS | 成功请求数 / 测量窗口秒数（**不含**预热段） |
| P99 | 将全部样本延迟升序排列，第 `⌈0.99 × N⌉` 个样本的延迟 |
| 错误率 | (超时 + 连接失败 + 5xx + 非预期状态码) / 总请求数 |
| 吞吐拐点 | 见 6.1 定义 |

### 7.2 服务端侧（`/actuator/metrics`）

```bash
# 请求量与时延
curl -s "http://B:8081/actuator/metrics/http.server.requests"
curl -s "http://B:8081/actuator/metrics/http.server.requests?tag=uri:/healthz"
# JVM
curl -s "http://B:8081/actuator/metrics/jvm.gc.pause"
curl -s "http://B:8081/actuator/metrics/jvm.memory.used"
# CPU
curl -s "http://B:8081/actuator/metrics/system.cpu.usage"
curl -s "http://B:8081/actuator/metrics/process.cpu.usage"
```

> **交叉校验规则**：客户端 QPS 与服务端 `http.server.requests` 计数差应在 5% 以内。若差距大，说明有请求被限流/重试/未到达，需要排查 `next-upstream-tries: 3` 的重试放大效应。

### 7.3 系统侧

| 平台 | 命令 |
| --- | --- |
| Linux | `mpstat -P ALL 1`（逐核 CPU）、`pidstat -t -p <PID> 1`（线程级）、`sar -n DEV 1`（网卡）、`ss -s`（连接数） |
| Windows | `Get-Counter '\Processor(_Total)\% Processor Time','\Memory\Available MBytes' -SampleInterval 1 -Continuous` |

> 关注**逐核**利用率：WebFlux/Netty 事件循环若配置为 1 个线程，会看到"单核 100%、其余空闲"的典型形态。

---

## 八、结果判定与优化决策

### 8.1 判定流程

```
每档压测结果
   │
   ├─ 未达基线 ──► 进入「瓶颈诊断」（8.2）──► 优化 ──► 重测
   │
   ├─ 达到基线 ──► 记录安全容量 = 拐点 × 0.7
   │
   └─ 压测机 CPU > 80% ──► 数据不可信，先解决压测环境
```

### 8.2 瓶颈诊断决策树

| # | 现象 | 判断 | 处置 |
| --- | --- | --- | --- |
| 1 | 压测机 CPU 高 | 压测器是瓶颈 | 加压测机 / 降并发 / 换 k6 交叉验证 |
| 2 | 服务**单核** 100%、其他核空闲 | 事件循环线程数不足 | `reactor.netty.ioWorkerCount = 核数` |
| 3 | 服务多核均高、QPS 停滞 | CPU 真饱和 | 水平扩容；或评估内核级方案（8.3） |
| 4 | CPU 未满但 QPS 上不去 | 排队/锁竞争 | 查线程 dump（`jstack`）；查 `balanceLock` 等串行点 |
| 5 | P99 ≫ P50（>10 倍） | 队列等待 | 降并发上限、调 `pending-acquire-timeout-ms`、扩容 |
| 6 | 错误率随并发上升 | 超时/连接池耗尽 | 调 `response-timeout-ms`；`proxy.max-connections` 由 1024 提升至峰值并发 ×1.2 |
| 7 | GC 暂停出现在 P99 尾部 | 分配压力 | 增大堆、复用对象；评估 ZGC |
| 8 | 客户端与服务端计数差 > 5% | 重试放大 | 评估 `next-upstream-tries: 3` 的代价 |
| 9 | 日志队列满导致丢日志 | 异步日志瓶颈 | bench 关闭日志；生产监控队列水位 |

### 8.3 **是否需要内核级方案的量化门槛**

这是价值评估中悬而未决的核心问题，此处给出可判定规则：

> **满足以下全部条件，才评估引入内核级方案（回退 Nginx / 引入 DPDK / 换语言重写）：**
> 1. S3（明文转发）在 **8C** 上稳定吞吐 **< 15,000 QPS**，或 P99 **> 100 ms**；
> 2. 已排除 8.2 中 #1~#8 的全部应用层可优化项（即已做过一轮调优并重测）；
> 3. 业务容量需求**确实超过**单机 15,000 QPS × 可接受节点数；
> 4. 且扩展为多节点后，成本高于引入内核级方案的代价。
>
> **若不满足，维持 Java 自研边缘层** —— 用"多节点横向扩展"解决容量问题，比"换技术栈"成本低得多。

> 这个门槛的意义：**避免因为"感觉 Java 比 C 慢"就进行代价高昂的重写**。价值评估里"是否需要内核级方案必须靠压测后决策"这句话，在这里变成了一条可执行的规则。

---

## 九、交付物

| # | 交付物 | 说明 |
| --- | --- | --- |
| D1 | `bench/LoadTest.java` | 零依赖压测器（§4.4） |
| D2 | `bench/MockUpstream.java` | 零依赖可调延迟上游（§3.3） |
| D3 | `application-bench.yml` × 3 | 三关压测 profile |
| D4 | `bench/run-all.ps1` / `run-all.sh` | 一键执行 S1~S11 |
| D5 | **`docs/ELR三关性能压测报告.md`** | 见下方模板 |
| D6 | `bench/results/*.csv` | 原始数据，可复现 |

### 压测报告模板

```markdown
# ELR 三关性能压测报告（YYYY-MM-DD）

## 1. 环境
- 被测机：__ 核 __ GB，OS __，JDK __
- 压测机：__ 核 __ GB，工具 __
- 网络：__；是否同机：是/否
- 启动命令：java -Xms4g -Xmx4g -XX:+UseG1GC -jar ...
- Profile：application-bench.yml（限流/日志已关闭）

## 2. 结果总表
| 场景 | 层 | 拐点并发 | 峰值 QPS | P50 | P99 | 错误率 | 达基线? |
|------|----|---------|---------|-----|-----|-------|--------|
| S1 | 一关 | | | | | | |
| ... |

## 3. 关键曲线
- 并发-QPS 曲线（标注拐点）
- 并发-P99 曲线（标注 P99 翻倍点）

## 4. 瓶颈分析
- 最弱环节：__
- 证据：CPU __ / GC __ / 连接数 __ / 计数差 __
- 已排除项：__

## 5. 容量结论
- 单节点安全容量（拐点 × 0.7）：第一关 __ / 第二关 __ / 第三关 __ / 端到端 __
- 按峰值 __ QPS 计算，需要：第二关 __ 台，第三关 __ 台

## 6. 内核级方案判定
- 触发条件 1（S3 < 15,000 QPS 或 P99 > 100ms）：命中/未命中
- 应用层优化是否已穷尽：是/否
- **结论：维持 Java 自研 / 需评估内核级方案**

## 7. 遗留问题与后续动作
```

---

## 十、实施步骤与工作量

| 步骤 | 内容 | 估算 |
| --- | --- | --- |
| P0-1 | 补齐三关 metrics 暴露 + 3 个 bench profile + mock 上游 | 0.5 人日 |
| P0-2 | 压测器与一键脚本，冒烟自测（确认压测器不是瓶颈） | 0.5 人日 |
| P0-3 | 执行 S1~S9 阶梯压测（含预热，需占用环境） | 1 人日 |
| P0-4 | 瓶颈诊断与一轮调优 + 重测 | 1 人日 |
| P1-1 | S10 长跑 + S11 下游延迟场景 + 故障注入 | 1 人日 |
| P1-2 | 报告撰写与容量结论 | 0.5 人日 |
| **合计** | | **约 3~5 人日** |

---

## 十一、风险与对策

| # | 风险 | 级别 | 对策 |
| --- | --- | --- | --- |
| R1 | **同机压测导致数据不可信** | 高 | 优先两台机；无法满足则在报告中显著标注，且只用于相对对比 |
| R2 | 压测器自身成为瓶颈 | 高 | 监控压测机 CPU；用 k6/hey 交叉验证；必要时增加压测机 |
| R3 | 忘记关闭限流，测出"限流曲线" | **高** | bench profile 强制关闭；结果表标注 profile；S6 单独测限流 |
| R4 | HTTPS 证书校验导致压测失败 | 中 | 用自签证书 + 导入 truststore，或先压 8081 明文端口 |
| R5 | 压测数据污染生产 | 高 | bench 环境独立；严禁对生产域名压测；mock 上游不接真实数据 |
| R6 | 只测空载，未测下游延迟 | 中 | S11 必做，用 20ms 模拟真实下游 |
| R7 | 基线值定得过高/过低 | 中 | 基线标注"待核定"，最终以业务容量需求倒推 |
| R8 | 压测暴露的缺陷无人修 | 中 | 压测报告内置"后续动作"栏并绑定责任人 |

---

## 附录：与其它方案的衔接

| 关联 | 说明 |
| --- | --- |
| 《ELR-DNS智能调度落地方案》 | 其性能目标（15,000 QPS / P99 < 5ms）由本方案 S1 验证；S2 验证地域解析开销 |
| 价值评估 §7.2 | 本方案即"阶段二：实测验证"的可执行版本 |
| 价值评估 §8.3 判定 | 本方案 §8.3 把它转化为可判定规则 |
| `elr-gateway` 限流熔断缺口 | 该缺口不阻塞容量测量（S7/S8 用免鉴权路径），但接线后需补 S12「限流熔断生效」场景 |

---

## 附录：文档变更记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| V1.0 | 2026-09-12 | 首版：前置约束（限流/可观测性/环境纪律）、工具选型与零依赖压测器、S1~S11 场景矩阵、拐点量化定义、瓶颈决策树、内核级方案量化门槛、报告模板、3~5 人日计划 |

*方案完*

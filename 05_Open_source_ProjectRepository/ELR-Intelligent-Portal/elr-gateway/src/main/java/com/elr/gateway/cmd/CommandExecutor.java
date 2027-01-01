package com.elr.gateway.cmd;

import com.elr.gateway.config.CliMessageConfig;
import com.elr.gateway.config.MessageConfig;
import com.elr.gateway.config.ElrGatewayProperties;
import com.elr.gateway.entity.GatewayRouteEntity;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.service.DynamicRouteService;
import com.elr.gateway.utils.LocalRoutePersistence;
import jakarta.annotation.PreDestroy;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.SpringApplication;
import org.springframework.context.ApplicationContext;
import org.springframework.stereotype.Component;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.List;
import java.util.Map;
import java.util.HashMap;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Slf4j
@Component
@RequiredArgsConstructor
public class CommandExecutor implements ApplicationRunner {

    private final DynamicRouteService dynamicRouteService;
    private final LocalRoutePersistence localPersistence;
    private final ElrGatewayProperties gatewayProperties;
    private final ApplicationContext applicationContext;

    @Value("${server.port:8080}")
    private int serverPort;

    @Value("${spring.application.name:elr-gateway}")
    private String appName;

    private final Map<String, String> configStore = new ConcurrentHashMap<>();
    private PrintWriter writer;

    @Override
    public void run(ApplicationArguments args) {
        writer = new PrintWriter(new OutputStreamWriter(System.out, StandardCharsets.UTF_8), true);
        initConfigStore();
    }

    private void initConfigStore() {
        configStore.put("port", String.valueOf(serverPort));
        configStore.put("app-name", appName);
        configStore.put("data-source", gatewayProperties.getRoute().isRemoteSyncEnabled() ? "remote" : "local");
        configStore.put("encrypt-enabled", String.valueOf(gatewayProperties.getRoute().isEncryptEnabled()));

        var remote = gatewayProperties.getRoute().getRemote();
        if (remote.isEnabled()) {
            configStore.put("db-host", remote.getHost());
            configStore.put("db-port", String.valueOf(remote.getPort()));
            configStore.put("db-name", remote.getDatabase());
        }
    }

    public void help() {
        writer.println();
        String[] welcomeLines = CliMessageConfig.getWelcomeLines();
        for (String line : welcomeLines) {
            writer.println(line);
        }
    }

    public void status() {
        writer.println();
        writer.println("╔══════════════════════════════════════════════════════════╗");
        writer.println("║                    网关状态                                ║");
        writer.println("╠══════════════════════════════════════════════════════════╣");

        writer.printf("║  应用名称:     %-36s ║%n", appName);
        writer.printf("║  运行端口:     %-36d ║%n", serverPort);
        writer.printf("║  路由数量:     %-36d ║%n", dynamicRouteService.getRouteCount());
        writer.printf("║  数据源:       %-36s ║%n",
            gatewayProperties.getRoute().isRemoteSyncEnabled() ? "远程数据库" : "本地文件");
        writer.printf("║  加密存储:     %-36s ║%n",
            gatewayProperties.getRoute().isEncryptEnabled() ? "已启用" : "已禁用");
        writer.printf("║  本地文件:     %-36s ║%n",
            gatewayProperties.getRoute().getLocalFilePath());

        boolean healthy = checkHealth();
        writer.printf("║  健康状态:     %-36s ║%n", healthy ? "✓ 正常" : "✗ 异常");

        writer.println("╚══════════════════════════════════════════════════════════╝");
    }

    private boolean checkHealth() {
        try {
            URL url = new URL("http://localhost:" + serverPort + "/actuator/health");
            HttpURLConnection conn = (HttpURLConnection) url.openConnection();
            conn.setConnectTimeout(1000);
            conn.setReadTimeout(1000);
            int code = conn.getResponseCode();
            conn.disconnect();
            return code == 200;
        } catch (Exception e) {
            return false;
        }
    }

    public void listRoutes(String[] args) {
        List<GatewayRouteEntity> routes = localPersistence.loadRoutes();

        if (routes.isEmpty()) {
            writer.println("\n暂无路由配置");
            return;
        }

        if (args.length > 0) {
            String routeId = args[0];
            routes.stream()
                .filter(r -> r.getRouteId().equals(routeId))
                .findFirst()
                .ifPresentOrElse(
                    this::printRouteDetail,
                    () -> writer.println("未找到路由: " + routeId)
                );
        } else {
            writer.println();
            writer.println("╔══════════════════════════════════════════════════════════════════════════════════════════╗");
            writer.println("║                                    路由列表                                            ║");
            writer.println("╠══════════════════════════════════════════════════════════════════════════════════════════╣");
            writer.println("║  ID            名称              路径              目标服务              状态   权限    ║");
            writer.println("╠══════════════════════════════════════════════════════════════════════════════════════════╣");

            for (GatewayRouteEntity route : routes) {
                writer.printf("║  %-12s %-16s %-17s %-20s %-5s %-5s    ║%n",
                    truncate(route.getRouteId(), 12),
                    truncate(route.getRouteName(), 16),
                    truncate(route.getPathPattern(), 17),
                    truncate(route.getServiceName(), 20),
                    route.getStatus() != null && route.getStatus() ? "启用" : "禁用",
                    route.getRequireAuth() != null && route.getRequireAuth() ? "需要" : "公开"
                );
            }
            writer.println("╚══════════════════════════════════════════════════════════════════════════════════════════╝");
            writer.printf("\n共 %d 条路由\n", routes.size());
        }
    }

    private void printRouteDetail(GatewayRouteEntity route) {
        writer.println();
        writer.println("╔══════════════════════════════════════════════════════════╗");
        writer.println("║                    路由详情                              ║");
        writer.println("╠══════════════════════════════════════════════════════════╣");
        writer.printf("║  路由ID:       %-36s ║%n", route.getRouteId());
        writer.printf("║  路由名称:     %-36s ║%n", route.getRouteName());
        writer.printf("║  路径规则:     %-36s ║%n", route.getPathPattern());
        writer.printf("║  服务名称:     %-36s ║%n", route.getServiceName());
        writer.printf("║  服务地址:     %-36s ║%n",
            route.getServiceHost() + ":" + route.getServicePort());
        writer.printf("║  服务路径:     %-36s ║%n", route.getServicePath());
        writer.printf("║  协议:         %-36s ║%n", route.getProtocol());
        writer.printf("║  认证要求:     %-36s ║%n",
            route.getRequireAuth() != null && route.getRequireAuth() ? "需要认证" : "无需认证");
        writer.printf("║  状态:         %-36s ║%n",
            route.getStatus() != null && route.getStatus() ? "已启用" : "已禁用");
        writer.printf("║  优先级:       %-36d ║%n",
            route.getPriority() != null ? route.getPriority() : 0);
        writer.printf("║  描述:         %-36s ║%n", route.getDescription());
        writer.println("╚══════════════════════════════════════════════════════════╝");
    }

    public void config(String[] args) {
        if (args.length >= 3 && "set".equals(args[0])) {
            String key = args[1];
            String value = args[2];
            setConfig(key, value);
        } else {
            showConfig();
        }
    }

    private void showConfig() {
        writer.println();
        writer.println("╔══════════════════════════════════════════════════════════╗");
        writer.println("║                    当前配置                               ║");
        writer.println("╠══════════════════════════════════════════════════════════╣");

        writer.println("║  [网关配置]");
        writer.printf("║    端口:         %-36s ║%n", configStore.get("port"));
        writer.printf("║    应用名称:     %-36s ║%n", configStore.get("app-name"));
        writer.printf("║    加密存储:     %-36s ║%n", configStore.get("encrypt-enabled"));

        writer.println("║  [数据源配置]");
        writer.printf("║    数据源类型:   %-36s ║%n",
            "local".equals(configStore.get("data-source")) ? "本地文件" : "远程数据库");

        if (gatewayProperties.getRoute().getRemote().isEnabled()) {
            writer.println("║  [数据库配置]");
            writer.printf("║    主机:         %-36s ║%n", configStore.get("db-host"));
            writer.printf("║    端口:         %-36s ║%n", configStore.get("db-port"));
            writer.printf("║    数据库:       %-36s ║%n", configStore.get("db-name"));
        }

        writer.println("║  [路由配置]");
        writer.printf("║    本地文件:     %-36s ║%n", gatewayProperties.getRoute().getLocalFilePath());
        writer.printf("║    刷新间隔:     %-36d 秒║%n", gatewayProperties.getRoute().getRefreshInterval());

        writer.println("╚══════════════════════════════════════════════════════════╝");
    }

    private void setConfig(String key, String value) {
        configStore.put(key, value);
        writer.println("配置已更新: " + key + " = " + value);

        if ("port".equals(key)) {
            writer.println("注意: 端口变更需要重启网关生效");
        }
    }

    public void database(String[] args) {
        if (args.length == 0) {
            showDbConfig();
        } else if ("enable".equals(args[0])) {
            enableRemoteDatabase();
        } else if ("disable".equals(args[0])) {
            disableRemoteDatabase();
        } else if ("set".equals(args[0]) && args.length >= 3) {
            setDbConfig(args[1], args[2]);
        } else if ("test".equals(args[0])) {
            testDatabaseConnection();
        } else {
            writer.println("用法: db [enable|disable|set|test]");
        }
    }

    private void showDbConfig() {
        var remote = gatewayProperties.getRoute().getRemote();
        boolean enabled = remote.isEnabled();

        writer.println();
        writer.println("╔══════════════════════════════════════════════════════════╗");
        writer.println("║                  数据库配置                                 ║");
        writer.println("╠══════════════════════════════════════════════════════════╣");
        writer.printf("║  远程数据库状态: %-35s ║%n", enabled ? "已启用" : "已禁用");

        if (enabled) {
            writer.println("║                                                      ║");
            writer.printf("║  主机: %-47s ║%n", remote.getHost());
            writer.printf("║  端口: %-47d ║%n", remote.getPort());
            writer.printf("║  数据库: %-45s ║%n", remote.getDatabase());
            writer.printf("║  用户名: %-46s ║%n", remote.getUsername());
            writer.printf("║  密码: %-48s ║%n", "********");
            writer.println("║                                                      ║");
            writer.println("║  命令:                                                 ║");
            writer.println("║    db set host <value>    设置主机                    ║");
            writer.println("║    db set port <value>    设置端口                    ║");
            writer.println("║    db set database <val>  设置数据库名                ║");
            writer.println("║    db set username <val>  设置用户名                  ║");
            writer.println("║    db set password <val>  设置密码                    ║");
            writer.println("║    db disable             禁用远程数据库               ║");
            writer.println("║    db test                测试连接                     ║");
            writer.println("║    sync                   同步路由数据                 ║");
        } else {
            writer.println("║                                                      ║");
            writer.println("║  当前使用本地文件存储路由配置                           ║");
            writer.println("║                                                      ║");
            writer.println("║  命令:                                                 ║");
            writer.println("║    db enable           启用远程数据库                  ║");
        }
        writer.println("╚══════════════════════════════════════════════════════════╝");
    }

    private void enableRemoteDatabase() {
        gatewayProperties.getRoute().setRemoteSyncEnabled(true);
        gatewayProperties.getRoute().getRemote().setEnabled(true);
        configStore.put("data-source", "remote");
        writer.println("远程数据库已启用");
        writer.println("请使用 'db set' 命令配置数据库连接信息");
        writer.println("配置完成后使用 'sync' 命令同步数据");
    }

    private void disableRemoteDatabase() {
        gatewayProperties.getRoute().setRemoteSyncEnabled(false);
        gatewayProperties.getRoute().getRemote().setEnabled(false);
        configStore.put("data-source", "local");
        writer.println("远程数据库已禁用，当前使用本地文件存储");
    }

    private void setDbConfig(String key, String value) {
        var remote = gatewayProperties.getRoute().getRemote();

        switch (key.toLowerCase()) {
            case "host" -> {
                remote.setHost(value);
                configStore.put("db-host", value);
            }
            case "port" -> {
                remote.setPort(Integer.parseInt(value));
                configStore.put("db-port", value);
            }
            case "database", "db" -> {
                remote.setDatabase(value);
                configStore.put("db-name", value);
            }
            case "username", "user" -> remote.setUsername(value);
            case "password", "pwd" -> remote.setPassword(value);
            case "driver" -> remote.setDriverClassName(value);
            default -> {
                writer.println("未知配置项: " + key);
                return;
            }
        }

        writer.println("数据库配置已更新: " + key + " = " + value);
    }

    @SuppressWarnings({"deprecation", "resource"})
    private void testDatabaseConnection() {
        writer.println("正在测试数据库连接...");
        try {
            var remote = gatewayProperties.getRoute().getRemote();

            String url = String.format("jdbc:mysql://%s:%d/%s?useUnicode=true&characterEncoding=utf8&useSSL=false&serverTimezone=Asia/Shanghai",
                remote.getHost(), remote.getPort(), remote.getDatabase());

            long start = System.currentTimeMillis();
            try (java.sql.Connection conn = java.sql.DriverManager.getConnection(url, remote.getUsername(), remote.getPassword())) {
                long elapsed = System.currentTimeMillis() - start;
                writer.printf("✓ 连接成功! (耗时: %dms)%n", elapsed);
            }
        } catch (Exception e) {
            writer.println("✗ 连接失败: " + e.getMessage());
        }
    }

    public void syncFromRemote() {
        if (!gatewayProperties.getRoute().getRemote().isEnabled()) {
            writer.println("远程数据库未启用，请先使用 'db enable' 启用");
            return;
        }

        writer.println("正在从远程数据库同步路由配置...");
        boolean success = dynamicRouteService.syncFromRemoteDatabase("localhost", 3306, "elr_gateway", "root", "root", "com.mysql.cj.jdbc.Driver");

        if (success) {
            writer.println("✓ 同步成功!");
            writer.println("已从远程数据库获取 " + dynamicRouteService.getRouteCount() + " 条路由");
        } else {
            writer.println("✗ 同步失败，请检查数据库连接配置");
        }
    }

    public void reloadRoutes() {
        writer.println("正在重载路由配置...");
        dynamicRouteService.refreshRoutes();
        writer.println("✓ 重载完成，当前路由数: " + dynamicRouteService.getRouteCount());
    }

    public void log(String[] args) {
        int lines = 50;
        String keyword = null;
        boolean errorsOnly = false;
        boolean cspOnly = false;
        String logType = "";

        // 检查是否是log set命令
        if (args.length >= 2 && "set".equals(args[0])) {
            if (args.length >= 3) {
                String operation = args[1];
                String type = args.length >= 4 ? args[2] : "";
                // 检查是否有<csp>前缀
                boolean isCsp = false;
                if (type.equals("<csp>")) {
                    isCsp = true;
                    type = "";
                } else if (type.startsWith("<csp>")) {
                    isCsp = true;
                    type = type.substring(5); // 移除<csp>前缀
                }
                handleLogSet(operation, type, args, isCsp);
            } else {
                writer.println("用法: log set <show|record|test> [type]");
            }
            return;
        }

        for (String arg : args) {
            if (arg.matches("\\d+")) {
                lines = Integer.parseInt(arg);
            } else if ("error".equalsIgnoreCase(arg)) {
                errorsOnly = true;
            } else if (arg.equals("<csp>")) {
                cspOnly = true;
                logType = "";
            } else if (arg.startsWith("<csp>")) {
                cspOnly = true;
                logType = arg.substring(5); // 移除<csp>前缀
            } else {
                keyword = arg;
            }
        }

        viewLog(lines, keyword, errorsOnly, cspOnly, logType);
    }

    private final Map<String, String> logSettings = new ConcurrentHashMap<>();

    private void handleLogSet(String operation, String type, String[] args, boolean isCsp) {
        // 构造原始命令字符串（需要加上"log"前缀）
        String originalCommand = "log " + String.join(" ", args);
        
        // 使用正则表达式解析命令
        // show命令: log set show <type> 或 log set show -
        // record命令: log set record <type> 或 log set record <csp> - <startTime> - <endTime> files 或 log set record - <startTime> - <endTime> files
        // test命令: log set test <type> 或 log set test -
        String showPattern = "^log set show (-|<[^>]+>)?$";
        String recordPattern = "^log set record (-|<[^>]+>)?$";
        String testPattern = "^log set test (-|<[^>]+>)?$";
        
        Pattern showRegex = Pattern.compile(showPattern);
        Pattern recordRegex = Pattern.compile(recordPattern);
        Pattern testRegex = Pattern.compile(testPattern);
        
        Matcher showMatcher = showRegex.matcher(originalCommand);
        Matcher recordMatcher = recordRegex.matcher(originalCommand);
        Matcher testMatcher = testRegex.matcher(originalCommand);
        
        switch (operation.toLowerCase()) {
            case "show":
                if ("-".equals(type)) {
                    logSettings.remove("show");
                    writer.println("已取消日志显示类型设置，现在显示所有类型的日志");
                } else if (showMatcher.find()) {
                    String showType = showMatcher.group(1);
                    if (showType == null || "-".equals(showType)) {
                        logSettings.remove("show");
                        writer.println("已取消日志显示类型设置，现在显示所有类型的日志");
                    } else {
                        logSettings.put("show", showType);
                        writer.println("设置日志显示类型: " + showType);
                    }
                } else {
                    logSettings.put("show", type.isEmpty() ? "all" : type);
                    writer.println("设置日志显示类型: " + (type.isEmpty() ? "所有类型" : type));
                }
                break;
            case "record":
                if ("-".equals(type)) {
                    logSettings.remove("record");
                    writer.println("已取消日志记录类型设置，现在记录所有类型的日志");
                } else {
                    // 使用正则表达式解析时间范围
                    // 模式1: log set record <csp> - <startTime> - <endTime> files
                    // 模式2: log set record - <startTime> - <endTime> files
                    String cspPattern = "^log set record <csp> - (\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}) - (\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}) files$";
                    String noCspPattern = "^log set record - (\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}) - (\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}) files$";
                    
                    Pattern cspRegex = Pattern.compile(cspPattern);
                    Pattern noCspRegex = Pattern.compile(noCspPattern);
                    
                    Matcher cspMatcher = cspRegex.matcher(originalCommand);
                    Matcher noCspMatcher = noCspRegex.matcher(originalCommand);
                    
                    String startTime = null;
                    String endTime = null;
                    boolean deleteFiles = false;
                    
                    if (cspMatcher.find()) {
                        // 匹配到<csp>模式
                        startTime = cspMatcher.group(1);
                        endTime = cspMatcher.group(2);
                        deleteFiles = true;
                        isCsp = true;
                    } else if (noCspMatcher.find()) {
                        // 匹配到非<csp>模式
                        startTime = noCspMatcher.group(1);
                        endTime = noCspMatcher.group(2);
                        deleteFiles = true;
                    }
                    
                    final String finalStartTime = startTime;
                    final String finalEndTime = endTime;
                    final boolean finalDeleteFiles = deleteFiles;
                    final boolean finalIsCsp = isCsp;
                    
                    if (finalStartTime != null && finalEndTime != null) {
                        // 启动独立线程执行删除操作
                        new Thread(() -> {
                            String targetFolder = finalIsCsp ? "csp文件夹" : "所有日志文件夹";
                            writer.println("开始删除" + targetFolder + "中时间段 " + finalStartTime + " 到 " + finalEndTime + " 的 " + type + " 类型日志和日志文件...");
                            writer.println("删除操作在后台执行，不会影响网关运行");
                            
                            try {
                                // 1. 删除日志文件中的指定内容
                                writer.println("正在处理日志文件内容...");
                                boolean contentDeleted = deleteLogByTimeRangeAndType(finalStartTime, finalEndTime, type, finalIsCsp);
                                
                                // 2. 删除指定时间范围内的日志文件
                                if (finalDeleteFiles) {
                                    writer.println("正在处理日志文件...");
                                    int filesDeleted = deleteLogFilesByTimeRange(finalStartTime, finalEndTime, finalIsCsp);
                                }
                                
                                writer.println("删除完成！");
                                if (contentDeleted) {
                                    writer.println("已删除日志文件中的指定内容");
                                }
                            } catch (Exception e) {
                                writer.println("删除过程中发生错误: " + e.getMessage());
                            }
                        }).start();
                        return;
                    }
                    
                    // 如果没有匹配到时间范围格式，设置日志记录类型
                    if (recordMatcher.find()) {
                        String recordType = recordMatcher.group(1);
                        if (recordType == null || "-".equals(recordType)) {
                            logSettings.remove("record");
                            writer.println("已取消日志记录类型设置，现在记录所有类型的日志");
                        } else {
                            logSettings.put("record", recordType);
                            writer.println("设置日志记录类型: " + recordType);
                        }
                    } else {
                        logSettings.put("record", type.isEmpty() ? "all" : type);
                        writer.println("设置日志记录类型: " + (type.isEmpty() ? "所有类型" : type));
                    }
                }
                break;
            case "test":
                if ("-".equals(type)) {
                    logSettings.remove("test");
                    writer.println("已取消日志测试类型设置，现在测试所有类型的异常");
                } else if (testMatcher.find()) {
                    String testType = testMatcher.group(1);
                    if (testType == null || "-".equals(testType)) {
                        logSettings.remove("test");
                        writer.println("已取消日志测试类型设置，现在测试所有类型的异常");
                    } else {
                        logSettings.put("test", testType);
                        writer.println("设置日志测试类型: " + testType);
                    }
                } else {
                    logSettings.put("test", type.isEmpty() ? "all" : type);
                    writer.println("设置日志测试类型: " + (type.isEmpty() ? "所有异常" : type));
                }
                break;
            default:
                writer.println("未知的日志操作: " + operation);
                writer.println("用法: log set <show|record|test> [type]");
                break;
        }
    }

    private boolean deleteLogByTimeRange(String startTime, String endTime) {
        return deleteLogByTimeRangeAndType(startTime, endTime, "", false);
    }

    private boolean deleteLogByTimeRangeAndType(String startTime, String endTime, String logType) {
        return deleteLogByTimeRangeAndType(startTime, endTime, logType, false);
    }

    private boolean deleteLogByTimeRangeAndType(String startTime, String endTime, String logType, boolean isCsp) {
        try {
            Path basePath = Paths.get("logs");
            if (isCsp) {
                basePath = Paths.get("logs", "csp");
            }

            // 打印当前工作目录和目标目录
            writer.println("当前工作目录: " + Paths.get(".").toAbsolutePath());
            writer.println("目标目录: " + basePath.toAbsolutePath());

            // 检查目录是否存在
            if (!Files.exists(basePath) || !Files.isDirectory(basePath)) {
                writer.println("未找到" + (isCsp ? "csp" : "logs") + "目录");
                return false;
            }

            // 查找所有文件，包括非.log文件
            var allFiles = Files.walk(basePath)
                .filter(Files::isRegularFile)
                .toList();
            writer.println("找到 " + allFiles.size() + " 个文件");
            for (Path file : allFiles) {
                writer.println("文件: " + file.getFileName() + ", 后缀: " + file.toString().substring(file.toString().lastIndexOf(".") + 1));
            }

            // 查找所有日志文件
            var logFiles = Files.walk(basePath)
                .filter(Files::isRegularFile)
                .filter(p -> {
                    String fileName = p.toString();
                    // 对于csp文件夹，接受所有非.lck和非.idx文件
                    if (isCsp) {
                        return !fileName.endsWith(".lck") && !fileName.endsWith(".idx");
                    }
                    // 对于非csp文件夹，只接受.log文件
                    return fileName.endsWith(".log");
                })
                .toList();

            writer.println("找到 " + logFiles.size() + " 个日志文件");
             //java.util.List<Path> filesToDelete = new java.util.ArrayList<>();
            for (Path file : logFiles) {
                writer.println("日志文件: " + file.getFileName());
            }

            if (logFiles.isEmpty()) {
                writer.println("未找到日志文件");
                return false;
            }
            java.time.LocalDateTime startDateTime=null;
            java.time.LocalDateTime endDateTime=null;
            String cleanStartTime = "";
            String cleanEndTime = "";

            // 解析时间范围
            try{
                // 清理开始时间字符串，移除开头的"-"和空格
                cleanStartTime = startTime.replaceAll("^[\s-]+", "").trim();
                // 清理结束时间字符串，移除开头的"-"和空格
                cleanEndTime = endTime.replaceAll("^[\s-]+", "").trim();
                
                startDateTime = java.time.LocalDateTime.parse(cleanStartTime, java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));
                endDateTime = java.time.LocalDateTime.parse(cleanEndTime, java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));
                writer.println("开始时间："+startDateTime);
                writer.println("结束时间："+endDateTime);
            }catch (Exception e){
                writer.println("时间范围时间格式错误: " + e.getMessage());
                // 打印原始时间字符串，帮助调试
                writer.println("原始开始时间: '" + startTime + "'");
                writer.println("原始结束时间: '" + endTime + "'");
                return false;
            }

          //writer.println("开始时间“ + logFiles.size() + " 个日志文件");
            // 收集符合条件的文件
            java.util.List<Path> filesToDelete = new java.util.ArrayList<>();
            int totalDeleted = 0;
            
            // 首先检查所有文件，收集需要删除的文件
            for (Path logPath : logFiles) {
                writer.println("正在检查日志文件: " + logPath.getFileName());
                
                // 对于csp文件夹，使用文件的最后修改时间来判断
                if (isCsp) {
                    try {
                        java.nio.file.attribute.FileTime fileTime = Files.getLastModifiedTime(logPath);
                        java.time.LocalDateTime fileDateTime = java.time.LocalDateTime.ofInstant(fileTime.toInstant(), java.time.ZoneId.systemDefault());
                        
                        writer.println("文件修改时间: " + fileDateTime);
                        writer.println("删除时间范围: " + startDateTime + " 到 " + endDateTime);
                        
                        // 检查文件是否在指定的时间范围内
                        if (!fileDateTime.isBefore(startDateTime) && !fileDateTime.isAfter(endDateTime)) {
                            filesToDelete.add(logPath);
                            writer.println("添加到删除列表: " + logPath.getFileName());
                        }
                    } catch (Exception e) {
                        writer.println("检查文件时间失败: " + e.getMessage());
                    }
                }
                
                // 对于非csp文件夹，按原来的方式处理（基于日志内容的时间戳）
                else {
                    try {
                        // 读取所有日志行
                        var allLines = Files.readAllLines(logPath, StandardCharsets.UTF_8);
                        var filteredLines = new java.util.ArrayList<String>();
                        int deletedCount = 0;

                        // 过滤掉指定时间段和类型的日志
                        for (String line : allLines) {
                            boolean shouldKeep = true;
                            
                            // 检查时间范围
                            if (line.length() >= 19) {
                                try {
                                    String logTime = line.substring(0, 19);
                                    if (isInTimeRange(logTime, cleanStartTime, cleanEndTime)) {
                                        // 检查日志类型
                                        if (logType.isEmpty() || line.contains(logType.toUpperCase())) {
                                            shouldKeep = false;
                                            deletedCount++;
                                            // 显示删除的日志行
                                            if (deletedCount <= 10) { // 只显示前10条，避免输出过多
                                                writer.println("删除日志: " + line.trim());
                                            }
                                        }
                                    }
                                } catch (Exception e) {
                                    // 忽略解析失败的行
                                    writer.println("查找时间范围异常: " + e.getMessage());
                                }
                            }
                            
                            if (shouldKeep) {
                                filteredLines.add(line);
                            }
                        }

                        // 写回过滤后的日志
                        Files.write(logPath, filteredLines, StandardCharsets.UTF_8);
                        
                        writer.println("已处理日志文件: " + logPath.getFileName());
                        writer.println("删除了 " + deletedCount + " 条 " + logType + " 类型的日志");
                        if (deletedCount > 10) {
                            writer.println("（只显示前10条删除的日志）");
                        }
                        
                        totalDeleted += deletedCount;
                    } catch (Exception e) {
                        writer.println("处理日志文件失败: " + e.getMessage());
                    }
                }
            }
            
            // 启动删除线程删除文件
            if (!filesToDelete.isEmpty()) {
                writer.println("启动删除线程，删除 " + filesToDelete.size() + " 个文件...");
                
                new Thread(() -> {
                    int deletedCount = 0;
                    for (Path file : filesToDelete) {
                        try {
                            writer.println("删除文件: " + file.getFileName());
                            Files.delete(file);
                            deletedCount++;
                            writer.println("已删除文件: " + file.getFileName());
                        } catch (Exception e) {
                            writer.println("删除文件失败: " + file.getFileName() + ", 错误: " + e.getMessage());
                        }
                    }
                    writer.println("删除线程完成，成功删除 " + deletedCount + " 个文件");
                }).start();
            }
            
            writer.println("总共删除了 " + totalDeleted + " 条 " + logType + " 类型的日志");
            if (!filesToDelete.isEmpty()) {
                writer.println("正在删除 " + filesToDelete.size() + " 个日志文件（在后台线程中执行）");
            }
            
            return true;
        } catch (Exception e) {
            writer.println("删除日志失败: " + e.getMessage());
            return false;
        }
    }

    private boolean isInTimeRange(String logTime, String startTime, String endTime) {
        try {
            // 假设时间格式为 "2026-04-21 14:49:46"
            java.time.LocalDateTime logDateTime = java.time.LocalDateTime.parse(logTime, java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss"));
            java.time.LocalDateTime startDateTime = java.time.LocalDateTime.parse(startTime, java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));
            java.time.LocalDateTime endDateTime = java.time.LocalDateTime.parse(endTime, java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));
            return !logDateTime.isBefore(startDateTime) && !logDateTime.isAfter(endDateTime);
        } catch (Exception e) {
            return false;
        }
    }

    private int deleteLogFilesByTimeRange(String startTime, String endTime) throws Exception {
        return deleteLogFilesByTimeRange(startTime, endTime, false);
    }

    private int deleteLogFilesByTimeRange(String startTime, String endTime, boolean isCsp) throws Exception {
        int deletedCount = 0;
        
        // 清理时间字符串，移除开头的"-"和空格
        String cleanStartTime = startTime.replaceAll("^[\s-]+", "").trim();
        String cleanEndTime = endTime.replaceAll("^[\s-]+", "").trim();
        
        // 解析时间范围
        java.time.LocalDateTime startDateTime = java.time.LocalDateTime.parse(cleanStartTime, java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));
        java.time.LocalDateTime endDateTime = java.time.LocalDateTime.parse(cleanEndTime, java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm"));
        
        // 检查logs目录
        Path baseDir = Paths.get("logs");
        if (isCsp) {
            baseDir = Paths.get("logs", "csp");
        }
        
        if (Files.exists(baseDir) && Files.isDirectory(baseDir)) {
            // 遍历目录中的所有文件
            try (var files = Files.walk(baseDir)) {
                var logFiles = files
                    .filter(Files::isRegularFile)
                    .filter(p -> {
                        String fileName = p.toString();
                        // 对于csp文件夹，接受所有非.lck和非.idx文件
                        if (isCsp) {
                            return !fileName.endsWith(".lck") && !fileName.endsWith(".idx");
                        }
                        // 对于非csp文件夹，只接受.log文件
                        return fileName.endsWith(".log");
                    })
                    .toList();
                
                writer.println("找到 " + logFiles.size() + " 个日志文件");
                
                for (Path file : logFiles) {
                    try {
                        // 获取文件的最后修改时间
                        java.nio.file.attribute.FileTime fileTime = Files.getLastModifiedTime(file);
                        java.time.LocalDateTime fileDateTime = java.time.LocalDateTime.ofInstant(fileTime.toInstant(), java.time.ZoneId.systemDefault());
                        
                        // 检查文件是否在指定的时间范围内
                        if (!fileDateTime.isBefore(startDateTime) && !fileDateTime.isAfter(endDateTime)) {
                            // 删除文件
                            Files.delete(file);
                            deletedCount++;
                            writer.println("已删除日志文件: " + file.getFileName());
                        }
                    } catch (Exception e) {
                        writer.println("删除文件失败 " + file.getFileName() + ": " + e.getMessage());
                    }
                }
            }
        }
        
        // 如果不是csp模式，检查当前目录中的日志文件
        if (!isCsp) {
            Path currentDir = Paths.get(".");
            try (var files = Files.walk(currentDir, 1)) {
                var logFiles = files
                    .filter(Files::isRegularFile)
                    .filter(p -> p.toString().endsWith(".log"))
                    .toList();
                
                for (Path file : logFiles) {
                    try {
                        // 获取文件的最后修改时间
                        java.nio.file.attribute.FileTime fileTime = Files.getLastModifiedTime(file);
                        java.time.LocalDateTime fileDateTime = java.time.LocalDateTime.ofInstant(fileTime.toInstant(), java.time.ZoneId.systemDefault());
                        
                        // 检查文件是否在指定的时间范围内
                        if (!fileDateTime.isBefore(startDateTime) && !fileDateTime.isAfter(endDateTime)) {
                            // 删除文件
                            Files.delete(file);
                            deletedCount++;
                            writer.println("已删除日志文件: " + file.getFileName());
                        }
                    } catch (Exception e) {
                        writer.println("删除文件失败 " + file.getFileName() + ": " + e.getMessage());
                    }
                }
            }
        }
        
        return deletedCount;
    }

    private void viewLog(int lines, String keyword, boolean errorsOnly) {
        viewLog(lines, keyword, errorsOnly, false, "");
    }

    private void viewLog(int lines, String keyword, boolean errorsOnly, boolean cspOnly, String logType) {
        try {
            Path basePath = Paths.get("logs");
            if (cspOnly) {
                basePath = Paths.get("logs", "csp");
            }

            // 查找所有日志文件
            var logFiles = Files.walk(basePath)
                .filter(Files::isRegularFile)
                .filter(p -> p.toString().endsWith(".log"))
                .toList();

            if (logFiles.isEmpty()) {
                writer.println("未找到日志文件");
                return;
            }

            // 对于csp模式，显示所有日志文件的内容
            if (cspOnly) {
                for (Path logPath : logFiles) {
                    writer.println("\n=== 日志文件: " + logPath + " ===\n");

                    try (BufferedReader reader = new BufferedReader(
                            new InputStreamReader(new java.io.FileInputStream(logPath.toFile()), StandardCharsets.UTF_8))) {
                        var allLines = reader.lines().toList();
                        var filteredLines = allLines;

                        if (errorsOnly) {
                            filteredLines = allLines.stream()
                                .filter(l -> l.contains("ERROR") || l.contains("WARN"))
                                .toList();
                        } else if (keyword != null) {
                            filteredLines = allLines.stream()
                                .filter(l -> l.contains(keyword))
                                .toList();
                        } else if (!logType.isEmpty()) {
                            filteredLines = allLines.stream()
                                .filter(l -> l.contains(logType.toUpperCase()))
                                .toList();
                        }

                        int start = Math.max(0, filteredLines.size() - lines);
                        filteredLines.subList(start, filteredLines.size())
                            .forEach(writer::println);
                    }
                }
            } else {
                // 非csp模式，使用默认的日志文件
                Path logPath = Paths.get("logs", appName + ".log");

                if (!Files.exists(logPath)) {
                    logPath = logFiles.get(0);
                }

                writer.println("\n=== 日志文件: " + logPath + " ===\n");

                try (BufferedReader reader = new BufferedReader(
                        new InputStreamReader(new java.io.FileInputStream(logPath.toFile()), StandardCharsets.UTF_8))) {
                    var allLines = reader.lines().toList();
                    var filteredLines = allLines;

                    if (errorsOnly) {
                        filteredLines = allLines.stream()
                            .filter(l -> l.contains("ERROR") || l.contains("WARN"))
                            .toList();
                    } else if (keyword != null) {
                        filteredLines = allLines.stream()
                            .filter(l -> l.contains(keyword))
                            .toList();
                    } else if (!logType.isEmpty()) {
                        filteredLines = allLines.stream()
                            .filter(l -> l.contains(logType.toUpperCase()))
                            .toList();
                    }

                    int start = Math.max(0, filteredLines.size() - lines);
                    filteredLines.subList(start, filteredLines.size())
                        .forEach(writer::println);
                }
            }

        } catch (Exception e) {
            writer.println("读取日志失败: " + e.getMessage());
        }
    }

    public void addRoute(String[] args) {
        if (args.length > 0) {
            writer.println("添加路由功能开发中...");
        } else {
            writer.println("请使用以下格式添加路由:");
            writer.println("add-route <routeId> <path> <serviceHost> <port> [options]");
        }
    }

    public void deleteRoute(String[] args) {
        if (args.length == 0) {
            writer.println("用法: del-route <routeId>");
            return;
        }

        String routeId = args[0];
        writer.println("确认删除路由 " + routeId + "? (y/n)");

        dynamicRouteService.deleteRoute(routeId);
        writer.println("✓ 路由已删除: " + routeId);
    }

    public void setPort(String[] args) {
        if (args.length == 0) {
            writer.println("用法: set-port <port>");
            return;
        }

        try {
            int port = Integer.parseInt(args[0]);
            if (port < 1 || port > 65535) {
                writer.println("端口号必须在 1-65535 之间");
                return;
            }
            configStore.put("port", String.valueOf(port));
            writer.println("端口已设置为: " + port);
            writer.println("注意: 端口变更需要重启网关生效");
        } catch (NumberFormatException e) {
            writer.println("无效的端口号: " + args[0]);
        }
    }

    public void databaseSchema() {
        writer.println();
        writer.println("╔══════════════════════════════════════════════════════════════════════╗");
        writer.println("║                    数据库表结构                                   ║");
        writer.println("╠══════════════════════════════════════════════════════════════════════╣");

        try {
            DatabaseManager.withConnection(connection -> {
                var metaData = connection.getMetaData();

                // 查询所有表
                var rs = metaData.getTables(null, null, "%", new String[]{"TABLE"});

                // 先收集所有表名
                java.util.List<String> tableNames = new java.util.ArrayList<>();
                while (rs.next()) {
                    String tableName = rs.getString(3);
                    tableNames.add(tableName);
                }
                rs.close();

                int tableCount = tableNames.size();

                // 遍历所有表并显示
                for (int i = 0; i < tableCount; i++) {
                    String tableName = tableNames.get(i);

                    writer.printf("║  表%d: %s %s ║\n", (i + 1), tableName, getTableDescription(tableName));

                    // 查询表的列信息
                    var columns = metaData.getColumns(null, null, tableName, "%");
                    while (columns.next()) {
                        String columnName = columns.getString(4);
                        String columnType = columns.getString(6);
                        int columnSize = columns.getInt(7);

                        String typeWithSize = columnType;
                        if (columnSize > 0 && !columnType.equals("INTEGER") && !columnType.equals("BOOLEAN")) {
                            typeWithSize += "(" + columnSize + ")";
                        }

                        writer.printf("║    - %-20s %-20s %s ║\n",
                            columnName, typeWithSize, getColumnDescription(tableName, columnName));
                    }
                    columns.close();

                    // 在表之间添加分隔线，除了最后一张表
                    if (i < tableCount - 1) {
                        writer.println("╠══════════════════════════════════════════════════════════════════════╣");
                    }
                }

                if (tableCount == 0) {
                    writer.println("║  暂无表数据                                                ║");
                }
                return null;
            });
        } catch (Exception e) {
            writer.println("║  查询数据库表结构失败: " + e.getMessage() + "                           ║");
            // 打印详细的错误信息
            e.printStackTrace();
        }

        writer.println("╚══════════════════════════════════════════════════════════════════════╝");
    }
    
    private String getTableDescription(String tableName) {
        Map<String, String> descriptions = Map.of(
            "gateway_admin", "(管理员表)",
            "sync_record", "(同步记录表)",
            "gateway_services", "(微服务表)",
            "gateway_clients", "(调用对象表)",
            "gateway_client_routes", "(客户端路由表)",
            "gateway_routes", "(路由配置表)",
            "gateway_api_keys", "(API密钥表)"
        );
        return descriptions.getOrDefault(tableName, "");
    }
    
    private String getColumnDescription(String tableName, String columnName) {
        Map<String, Map<String, String>> descriptions = new HashMap<>();
        
        // 管理员表
        Map<String, String> adminMap = new HashMap<>();
        adminMap.put("id", "主键");
        adminMap.put("username", "用户名");
        adminMap.put("password", "密码");
        adminMap.put("token", "令牌");
        adminMap.put("secret_key", "密钥");
        adminMap.put("role", "角色");
        adminMap.put("permissions", "权限列表");
        adminMap.put("enabled", "是否启用");
        adminMap.put("create_time", "创建时间");
        adminMap.put("update_time", "更新时间");
        adminMap.put("last_login_time", "最后登录时间");
        descriptions.put("gateway_admin", adminMap);
        
        // 同步记录表
        Map<String, String> syncMap = new HashMap<>();
        syncMap.put("id", "主键");
        syncMap.put("sync_type", "同步类型");
        syncMap.put("data_type", "数据类型");
        syncMap.put("data_id", "数据ID");
        syncMap.put("sync_data", "同步数据");
        syncMap.put("sync_status", "同步状态");
        syncMap.put("secret_key", "密钥");
        syncMap.put("create_time", "创建时间");
        syncMap.put("sync_time", "同步时间");
        descriptions.put("sync_record", syncMap);
        
        // 微服务表
        Map<String, String> serviceMap = new HashMap<>();
        serviceMap.put("id", "主键");
        serviceMap.put("service_id", "服务ID");
        serviceMap.put("service_name", "服务名称");
        serviceMap.put("service_desc", "服务描述");
        serviceMap.put("service_url", "服务地址");
        serviceMap.put("service_port", "服务端口");
        serviceMap.put("protocol", "协议");
        serviceMap.put("status", "状态");
        serviceMap.put("create_time", "创建时间");
        serviceMap.put("update_time", "更新时间");
        descriptions.put("gateway_services", serviceMap);
        
        // 调用对象表
        Map<String, String> clientMap = new HashMap<>();
        clientMap.put("id", "主键");
        clientMap.put("client_id", "客户端ID");
        clientMap.put("client_name", "客户端名称");
        clientMap.put("client_desc", "客户端描述");
        clientMap.put("client_type", "客户端类型");
        clientMap.put("service_id", "服务ID");
        clientMap.put("access_token", "访问令牌");
        clientMap.put("token_expiry", "令牌过期时间");
        clientMap.put("status", "状态");
        clientMap.put("create_time", "创建时间");
        clientMap.put("update_time", "更新时间");
        descriptions.put("gateway_clients", clientMap);
        
        // 客户端路由表
        Map<String, String> clientRouteMap = new HashMap<>();
        clientRouteMap.put("id", "主键");
        clientRouteMap.put("client_id", "客户端ID");
        clientRouteMap.put("route_id", "路由ID");
        clientRouteMap.put("allowed_methods", "允许的方法");
        clientRouteMap.put("access_level", "访问级别");
        clientRouteMap.put("create_time", "创建时间");
        descriptions.put("gateway_client_routes", clientRouteMap);
        
        // 路由配置表
        Map<String, String> routeMap = new HashMap<>();
        routeMap.put("id", "主键");
        routeMap.put("route_id", "路由ID");
        routeMap.put("route_name", "路由名称");
        routeMap.put("service_name", "服务名称");
        routeMap.put("service_host", "服务主机");
        routeMap.put("service_port", "服务端口");
        routeMap.put("service_path", "服务路径");
        routeMap.put("service_url", "服务URL");
        routeMap.put("protocol", "协议");
        routeMap.put("load_balancer", "负载均衡");
        routeMap.put("path_pattern", "路径模式");
        routeMap.put("method_pattern", "方法模式");
        routeMap.put("headers_pattern", "头部模式");
        routeMap.put("filters", "过滤器");
        routeMap.put("predicates", "谓词");
        routeMap.put("require_auth", "是否需要认证");
        routeMap.put("rate_limit", "限流");
        routeMap.put("whitelist", "白名单");
        routeMap.put("status", "状态");
        routeMap.put("priority", "优先级");
        routeMap.put("description", "描述");
        routeMap.put("metadata", "元数据");
        routeMap.put("version", "版本");
        routeMap.put("created_at", "创建时间");
        routeMap.put("updated_at", "更新时间");
        routeMap.put("created_by", "创建人");
        routeMap.put("updated_by", "更新人");
        routeMap.put("deleted", "删除状态");
        descriptions.put("gateway_routes", routeMap);
        
        // API密钥表
        Map<String, String> apiKeyMap = new HashMap<>();
        apiKeyMap.put("id", "主键");
        apiKeyMap.put("key_id", "密钥ID");
        apiKeyMap.put("key_secret", "密钥");
        apiKeyMap.put("key_name", "密钥名称");
        apiKeyMap.put("service_name", "服务名称");
        apiKeyMap.put("client_type", "客户端类型");
        apiKeyMap.put("permissions", "权限");
        apiKeyMap.put("ip_whitelist", "IP白名单");
        apiKeyMap.put("rate_limit", "限流");
        apiKeyMap.put("status", "状态");
        apiKeyMap.put("expires_at", "过期时间");
        apiKeyMap.put("created_at", "创建时间");
        apiKeyMap.put("updated_at", "更新时间");
        apiKeyMap.put("last_used_at", "最后使用时间");
        apiKeyMap.put("use_count", "使用次数");
        descriptions.put("gateway_api_keys", apiKeyMap);
        
        Map<String, String> tableDescriptions = descriptions.get(tableName);
        return tableDescriptions != null ? tableDescriptions.getOrDefault(columnName, "") : "";
    }

    public void showKeys() {
        writer.println();
        writer.println("╔══════════════════════════════════════════════════════════════════════╗");
        writer.println("║                    管理员密钥列表                                  ║");
        writer.println("╠══════════════════════════════════════════════════════════════════════╣");
        
        try {
            var admins = applicationContext.getBean(com.elr.gateway.service.AdminService.class).getAllAdmins();
            
            if (admins.isEmpty()) {
                writer.println("║  暂无管理员数据                                                ║");
            } else {
                for (var admin : admins) {
                    writer.printf("║  用户名: %-15s 角色: %-15s                     ║%n", 
                        admin.getUsername(), admin.getRole());
                    writer.printf("║  密钥: %-56s ║%n", 
                        truncate(admin.getSecretKey(), 56));
                    writer.println("║                                                                      ║");
                }
            }
        } catch (Exception e) {
            writer.println("║  获取密钥列表失败: " + e.getMessage() + "                    ║");
        }
        
        writer.println("╚══════════════════════════════════════════════════════════════════════╝");
    }

    public void syncDataToRemote() {
        if (!gatewayProperties.getRoute().getRemote().isEnabled()) {
            writer.println("远程数据库未启用，请先使用 'db enable' 启用");
            return;
        }

        writer.println("正在同步数据到远程数据库...");
        
        try {
            var syncService = applicationContext.getBean(com.elr.gateway.persistence.SyncService.class);
            int pendingCount = syncService.getPendingSyncCount();
            
            writer.println("待同步记录数: " + pendingCount);
            
            if (pendingCount > 0) {
                writer.println("正在同步...");
                boolean success = syncService.syncToRemote();
                if (success) {
                    writer.println("✓ 同步成功!");
                } else {
                    writer.println("✗ 同步失败，请检查数据库连接");
                }
            } else {
                writer.println("没有待同步的数据");
            }
        } catch (Exception e) {
            writer.println("✗ 同步失败: " + e.getMessage());
        }
    }

    public void shutdown() {
        writer.println("\n正在关闭网关...");
        SpringApplication.exit(applicationContext, () -> 0);
    }

    @PreDestroy
    public void onDestroy() {
        writer.println("\n网关已关闭");
    }

    private String truncate(String str, int maxLen) {
        if (str == null) return "";
        return str.length() <= maxLen ? str : str.substring(0, maxLen - 2) + "..";
    }
}

package com.elr.gateway.cmd;

import com.elr.gateway.config.CliMessageConfig;
import com.elr.gateway.config.MessageConfig;
import com.elr.gateway.persistence.DatabaseManager;
import com.elr.gateway.service.AdminService;
import com.elr.gateway.service.SessionManager;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Component;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.PrintWriter;
import java.io.PipedInputStream;
import java.io.PipedOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.sql.ResultSet;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

@Component
public class GatewayCommandLine {

    private static final Logger log = LoggerFactory.getLogger(GatewayCommandLine.class);

    private static final String PROMPT = "[elr-gateway] $ ";
    private static final String LOGIN_REQUIRED = "[elr-gateway] 请先登录 $ ";

    @Autowired
    private CommandExecutor commandExecutor;

    @Autowired
    private AdminService adminService;

    @Autowired
    private SessionManager sessionManager;

    private volatile boolean running = true;
    private BufferedReader reader;
    private PrintWriter writer;
    private ExecutorService executor;
    private SessionManager.SessionInfo currentSession;
    
    // 输出监听器接口
    public interface OutputListener {
        void onOutput(String output);
    }
    
    // 输出监听器列表
    private List<OutputListener> outputListeners = new ArrayList<>();
    
    // 自定义 PrintStream 用于捕获标准输出
    private class CustomPrintStream extends java.io.PrintStream {
        public CustomPrintStream(java.io.OutputStream out) {
            super(out);
        }
        
        @Override
        public void println(String x) {
            super.println(x);
            notifyOutputListeners(x);
        }
        
        @Override
        public void print(String s) {
            super.print(s);
            notifyOutputListeners(s);
        }
    }
    
    // 通知所有监听器
    private void notifyOutputListeners(String output) {
        for (OutputListener listener : outputListeners) {
            listener.onOutput(output);
        }
    }
    
    // 添加输出监听器
    public void addOutputListener(OutputListener listener) {
        outputListeners.add(listener);
    }
    
    // 移除输出监听器
    public void removeOutputListener(OutputListener listener) {
        outputListeners.remove(listener);
    }

    @EventListener(ApplicationReadyEvent.class)
    public void start() {
        writer = new PrintWriter(new OutputStreamWriter(System.out, StandardCharsets.UTF_8), true);
        
        // 设置输出监听器，用于在被动输出后重新显示命令提示
        setupOutputListener();
        
        executor = Executors.newSingleThreadExecutor();
        executor.submit(this::runInteractive);
    }
    
    private void setupOutputListener() {
        try {
            // 创建管道流用于捕获标准输出
            PipedOutputStream pipedOut = new PipedOutputStream();
            PipedInputStream pipedIn = new PipedInputStream(pipedOut);
            
            // 保存原始的标准输出
            java.io.PrintStream originalOut = System.out;
            
            // 创建自定义的 PrintStream
            CustomPrintStream customOut = new CustomPrintStream(
                new java.io.OutputStream() {
                    @Override
                    public void write(int b) throws IOException {
                        pipedOut.write(b);
                        originalOut.write(b);
                    }
                }
            );
            
            // 设置系统输出为自定义 PrintStream
            System.setOut(customOut);
            
            // 创建并启动输出监控线程
            Thread outputMonitorThread = new Thread(() -> {
                try (BufferedReader reader = new BufferedReader(new InputStreamReader(pipedIn, StandardCharsets.UTF_8))) {
                    String line;
                    while ((line = reader.readLine()) != null) {
                        // 检测到被动输出，通知监听器
                        notifyOutputListeners(line);
                    }
                } catch (IOException e) {
                    // 忽略异常
                }
            });
            outputMonitorThread.setDaemon(true);
            outputMonitorThread.start();
            
            // 添加输出监听器
            addOutputListener(new OutputListener() {
                private long lastOutputTime = 0;
                private final long outputDelay = 1000; // 1秒延迟，避免频繁显示提示
                
                @Override
                public void onOutput(String output) {
                    // 只处理非空输出
                    if (output != null && !output.trim().isEmpty()) {
                        long currentTime = System.currentTimeMillis();
                        
                        // 检测是否是 Sentinel 相关输出
                        boolean isSentinelOutput = output.startsWith("INFO: Sentinel") || output.startsWith("[main] INFO") || output.startsWith("[Thread-");
                        
                        // 如果是 Sentinel 输出，且有足够的间隔，则在独立线程中显示命令提示
                        if (isSentinelOutput && currentTime - lastOutputTime > outputDelay) {
                            // 在独立线程中显示命令提示，避免阻塞主线程
                            new Thread(() -> {
                                try {
                                    String prompt = (currentSession != null) ? PROMPT : LOGIN_REQUIRED;
                                    writer.print(prompt);
                                    writer.flush();
                                    lastOutputTime = currentTime;
                                } catch (Exception e) {
                                    // 忽略异常
                                    ///writer.print(PROMPT+":"+e.getMessage);
                                   //riter.print(PROMPT+e.getMessage());
                                    log.error("捕获异常：{}", e.getMessage());
                                      writer.flush();
                                }
                            }).start();
                        }
                    }
                }
            });
        } catch (IOException e) {
            log.error("设置输出监控失败: {}", e.getMessage());
        }
    }

    private void runInteractive() {
        reader = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        printWelcome();
        currentSession = null;
        
        while (running) {
            try {
                // 显示命令提示
                String prompt = (currentSession != null) ? PROMPT : LOGIN_REQUIRED;
                writer.print(prompt);
                writer.flush();
                
                // 读取用户输入
                String line = reader.readLine();
                if (line == null) {
                    break;
                }
                line = line.trim();
                if (line.isEmpty()) {
                    continue;
                }
                
                // 执行命令
                executeCommand(line);
            } catch (Exception e) {
                log.error(MessageConfig.get("cli.command.execute.error") + ": {}", e.getMessage());
            }
        }
    }

    private void printWelcome() {
        StringBuilder sb = new StringBuilder();
        sb.append("\n");

        String[] welcomeLines = CliMessageConfig.getWelcomeLines();
        for (String line : welcomeLines) {
            sb.append(line).append("\n");
        }

        try {
            com.elr.gateway.entity.GatewayAdmin admin = adminService.getByUsername("admin");
            if (admin != null) {
                sb.append("\n登录管理员：").append(admin.getUsername()).append("\n");
                sb.append("管理员身份：").append("SUPER_ADMIN".equals(admin.getRole()) ? "超级管理员" : admin.getRole()).append("\n");

                String token = adminService.getSuperAdminToken();
                sb.append("管理员令牌：").append(token).append("\n");

                if (admin.getSecretKey() != null && !admin.getSecretKey().isEmpty()) {
                    sb.append("管理员密钥：密钥已经存在（请用keys命令查看）\n");
                } else {
                    sb.append("管理员密钥：密钥不存在，已自动生成\n");
                }
            }
        } catch (Exception e) {
            log.error("显示管理员信息失败: {}", e.getMessage());
        }

        sb.append("\n首次启动请使用 login 命令登录CLI会话\n");
        writer.println(sb.toString());
    }

    private void printCliHeader() {
        writer.println();
        String[] welcomeLines = CliMessageConfig.getWelcomeLines();
        for (String line : welcomeLines) {
            writer.println(line);
        }
    }

    private void executeCommand(String input) {
        String[] parts = input.split("\\s+");
        String command = parts[0].toLowerCase();
        String[] args = parts.length > 1 ? java.util.Arrays.copyOfRange(parts, 1, parts.length) : new String[0];

        try {
            switch (command) {
                case "help", "?" -> { commandExecutor.help(); }
                case "status" -> { printCliHeader(); commandExecutor.status(); }
                case "routes" -> { printCliHeader(); commandExecutor.listRoutes(args); }
                case "config" -> { printCliHeader(); commandExecutor.config(args); }
                case "db" -> {
                    printCliHeader();
                    if (args.length > 0 && "schema".equals(args[0])) {
                        requireLogin();
                        commandExecutor.databaseSchema();
                    } else {
                        commandExecutor.database(args);
                    }
                }
                case "keys" -> {
                    printCliHeader();
                    requireLogin();
                    commandExecutor.showKeys();
                }
                case "sync" -> {
                    printCliHeader();
                    requireLogin();
                    if (args.length > 0 && "data".equals(args[0])) {
                        commandExecutor.syncDataToRemote();
                    } else {
                        commandExecutor.syncFromRemote();
                    }
                }
                case "reload" -> {
                    printCliHeader();
                    requireLogin();
                    commandExecutor.reloadRoutes();
                }
                case "log" -> { printCliHeader(); commandExecutor.log(args); }
                case "exit", "quit", "shutdown" -> {
                    commandExecutor.shutdown();
                    running = false;
                    System.exit(0);
                }
                case "clear" -> writer.print("\033[H\033[2J]");
                case "login" -> { printCliHeader(); handleLogin(args); }
                case "logout" -> { printCliHeader(); handleLogout(); }
                case "add-route" -> {
                    printCliHeader();
                    requireLogin();
                    commandExecutor.addRoute(args);
                }
                case "del-route" -> {
                    printCliHeader();
                    requireLogin();
                    commandExecutor.deleteRoute(args);
                }
                case "set-port" -> {
                    printCliHeader();
                    requireLogin();
                    commandExecutor.setPort(args);
                }
                default -> writer.println(MessageConfig.getUnknownCommand() + ": " + command + "\n" + MessageConfig.getInputHelp());
            }
        } catch (RuntimeException e) {
            writer.println("错误: " + e.getMessage());
        } catch (Exception e) {
            writer.println(MessageConfig.getCommandExecuteFailed() + ": " + e.getMessage());
            log.error(MessageConfig.get("cli.command.execute.error"), e);
        }
    }

    private void requireLogin() {
        if (currentSession == null) {
            throw new RuntimeException("请先登录后再执行此操作");
        }
    }

    private void handleLogin(String[] args) {
        if (args.length < 2) {
            writer.println("用法: login <用户名> <密码> [令牌]");
            return;
        }

        String username = args[0];
        String password = args[1];
        String token = args.length > 2 ? args[2] : null;

        try {
            com.elr.gateway.entity.GatewayAdmin admin = adminService.login(username, password);
            String adminId = username;
            try {
                ResultSet rs = com.elr.gateway.persistence.DatabaseManager.executeQuery(
                    "SELECT id FROM gateway_admin WHERE username = ?", username);
                if (rs.next()) {
                    adminId = rs.getString("id");
                }
                rs.close();
            } catch (Exception e) {
                log.error("获取管理员ID失败: {}", e.getMessage());
            }
            currentSession = sessionManager.createSession(adminId, username, admin.getRole(), "CLI");
            writer.println();
            writer.println("登录成功！");
            writer.println("会话令牌：" + currentSession.getSessionToken());
            writer.println("过期时间：" + currentSession.getExpireTime());
            writer.println();
            writer.println("登录管理员：" + admin.getUsername());
            writer.println("管理员身份：" + ("SUPER_ADMIN".equals(admin.getRole()) ? "超级管理员" : admin.getRole()));
            writer.println("管理员令牌：" + admin.getToken());
            if (admin.getSecretKey() != null && !admin.getSecretKey().isEmpty()) {
                writer.println("管理员密钥：密钥已经存在（请用keys命令查看）");
            } else {
                writer.println("管理员密钥：密钥不存在，已自动生成");
            }
            writer.println();
        } catch (Exception e) {
            writer.println("登录失败: " + e.getMessage());
        }
    }

    private void handleLogout() {
        if (currentSession != null) {
            sessionManager.destroySession(currentSession.getSessionToken());
            writer.println("已登出CLI会话");
            currentSession = null;
        } else {
            writer.println("当前没有活跃的CLI会话");
        }
    }

    public void shutdown() {
        running = false;
        if (executor != null) {
            executor.shutdownNow();
        }
    }
}
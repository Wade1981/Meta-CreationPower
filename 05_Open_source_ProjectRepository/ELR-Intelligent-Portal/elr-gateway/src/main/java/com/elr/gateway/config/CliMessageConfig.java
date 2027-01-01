package com.elr.gateway.config;

import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.annotation.PostConstruct;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Component;

import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Map;

@Slf4j
@Component
public class CliMessageConfig {

    private static Map<String, Object> config;
    private static final ObjectMapper objectMapper = new ObjectMapper();

    @PostConstruct
    public void init() {
        loadConfig();
    }

    private void loadConfig() {
        try {
            ClassPathResource resource = new ClassPathResource("cli-messages.json");
            try (InputStream inputStream = resource.getInputStream();
                 InputStreamReader reader = new InputStreamReader(inputStream, StandardCharsets.UTF_8)) {
                config = objectMapper.readValue(reader, Map.class);
                
               
            }
        } catch (Exception e) {
            log.error("加载CLI消息配置失败: {}", e.getMessage());
            config = Map.of();
        }
    }

    public static String getWelcomeTitle() {
        return new CliMessageConfig().getNestedValue("welcome.title", "欢迎使用ELR API 网关 - 命令行管理器 v1.0");
    }

    public static String[] getWelcomeLines() {
        try {
            Object lines = new CliMessageConfig().getNestedValue("welcome.lines", null);
            if (lines instanceof java.util.List) {
                return ((java.util.List<?>) lines).toArray(new String[0]);
            }
        } catch (Exception e) {
            // 使用静态日志输出
            org.slf4j.LoggerFactory.getLogger(CliMessageConfig.class).warn("获取欢迎信息行失败: {}", e.getMessage());
        }
        return getDefaultWelcomeLines();
    }

    private static String[] getDefaultWelcomeLines() {
        return new String[]{
            "╔══════════════════════════════════════════════════════════════════════╗",
            "║                 欢迎使用ELR API 网关 - 命令行管理器 v1.0        ║ ",
            "╠══════════════════════════════════════════════════════════════════════╣",
            "║ help         - 显示帮助信息                                          ║",
            "║ status       - 查看网关运行状态                                      ║",
            "║ routes       - 查看所有路由                                          ║",
            "║ routes <id>  - 查看指定路由详情                                      ║",
            "║ add-route    - 添加新路由                                            ║",
            "║ del-route <id> - 删除路由                                            ║",
            "║ reload       - 重载路由配置                                          ║",
            "║ config       - 显示当前配置                                          ║",
            "║ config set   - 设置配置项                                            ║",
            "║ set-port <port> - 设置网关端口                                       ║",
            "║ db enable    - 启用远程数据库                                        ║",
            "║ db disable   - 禁用远程数据库                                        ║",
            "║ db set       - 设置数据库配置                                        ║",
            "║ db test      - 测试数据库连接                                        ║",
            "║ db schema    - 查看数据库表结构                                      ║",
            "║ keys         - 查看管理员密钥                                        ║",
            "║ sync         - 从远程数据库同步路由                                  ║",
            "║ sync data    - 同步数据到远程                                        ║",
            "║ log          - 查看最近日志                                          ║",
            "║ log error    - 查看错误日志                                          ║",
            "║ log <keyword> - 搜索日志关键字                                       ║",
            "║ log set show <type> - 设置日志显示类型                               ║",
            "║ log set record <type> - 设置日志记录类型                             ║",
            "║ log set test <type> - 设置日志测试类型（无类型表示所有异常）         ║",
            "║ clear        - 清屏                                                  ║",
            "║ login        - 登录CLI会话                                           ║",
            "║ logout       - 登出CLI会话                                           ║",
            "║ quit         - 退出CLI会话                                           ║",
            "╚══════════════════════════════════════════════════════════════════════╝",
        };
    }

    @SuppressWarnings("unchecked")
    private String getNestedValue(String key, String defaultValue) {
        if (config == null) {
            return defaultValue;
        }
        String[] parts = key.split("\\.");
        Object current = config;
        for (String part : parts) {
            if (current instanceof Map) {
                current = ((Map<String, Object>) current).get(part);
                // 移除日志输出，避免在静态方法中使用非静态log变量
            } else {
                return defaultValue;
            }
        }
        return current != null ? current.toString() : defaultValue;
    }

    public String getCommand(String commandKey) {
        return getNestedValue("commands." + commandKey, "");
    }

    public String getStatus(String statusKey) {
        return getNestedValue("status." + statusKey, "");
    }

    public String getMessage(String messageKey) {
        return getNestedValue(messageKey, "");
    }

    // 静态方法调用实例方法的封装
    public static String getCommandStatic(String commandKey) {
        return new CliMessageConfig().getCommand(commandKey);
    }

    public static String getStatusStatic(String statusKey) {
        return new CliMessageConfig().getStatus(statusKey);
    }

    public static String getMessageStatic(String messageKey) {
        return new CliMessageConfig().getMessage(messageKey);
    }
}

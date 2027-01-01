package com.elr.gateway.config;

import org.springframework.context.annotation.Configuration;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Properties;

@Configuration
public class MessageConfig {

    private static final Properties messages = new Properties();

    static {
        try {
            InputStream inputStream = MessageConfig.class.getClassLoader().getResourceAsStream("messages_zh_CN.properties");
            if (inputStream != null) {
                try (Reader reader = new InputStreamReader(inputStream, StandardCharsets.UTF_8)) {
                    messages.load(reader);
                }
            }
        } catch (Exception e) {
            System.err.println("警告: 无法加载消息配置文件");
        }
    }

    public static String get(String key) {
        return messages.getProperty(key, key);
    }

    public static String get(String key, String defaultValue) {
        return messages.getProperty(key, defaultValue);
    }

    public static String getAppTitle() {
        return get("app.title");
    }

    public static String getAppCoreFeatures() {
        return get("app.core-features");
    }

    public static String getWarnEncoding() {
        return get("app.warn.encoding");
    }

    public static String getCliTitle() {
        return get("cli.title");
    }

    public static String getCliSubtitle() {
        return get("cli.subtitle");
    }

    public static String getCliWelcome() {
        return get("cli.welcome");
    }

    public static String getCliFailSetEncoding() {
        return get("cli.fail.set.encoding");
    }

    public static String getUnknownCommand() {
        return get("cli.unknown.command");
    }

    public static String getInputHelp() {
        return get("cli.input.help");
    }

    public static String getCommandExecuteFailed() {
        return get("cli.command.execute.failed");
    }

    public static String getCliHelp() {
        return get("cli.help");
    }

    public static String getCliStatus() {
        return get("cli.status");
    }

    public static String getCliRoutes() {
        return get("cli.routes");
    }

    public static String getCliReload() {
        return get("cli.reload");
    }

    public static String getCliConfig() {
        return get("cli.config");
    }

    public static String getCliDatabase() {
        return get("cli.database");
    }

    public static String getCliSync() {
        return get("cli.sync");
    }

    public static String getCliLog() {
        return get("cli.log");
    }

    public static String getCliExit() {
        return get("cli.exit");
    }

    public static String getCliRoutesDetail() {
        return get("cli.routes.detail");
    }

    public static String getCliAddRoute() {
        return get("cli.add.route");
    }

    public static String getCliDelRoute() {
        return get("cli.del.route");
    }

    public static String getCliConfigSet() {
        return get("cli.config.set");
    }

    public static String getCliSetPort() {
        return get("cli.set.port");
    }

    public static String getCliDatabaseEnable() {
        return get("cli.database.enable");
    }

    public static String getCliDatabaseDisable() {
        return get("cli.database.disable");
    }

    public static String getCliDatabaseSet() {
        return get("cli.database.set");
    }

    public static String getCliDatabaseTest() {
        return get("cli.database.test");
    }

    public static String getCliLogError() {
        return get("cli.log.error");
    }

    public static String getCliLogSearch() {
        return get("cli.log.search");
    }

    public static String getCliClear() {
        return get("cli.clear");
    }

    public static String getCliHelpDesc() {
        return get("cli.help.desc");
    }

    public static String getCliStatusDesc() {
        return get("cli.status.desc");
    }

    public static String getCliRoutesDesc() {
        return get("cli.routes.desc");
    }

    public static String getCliRoutesDetailDesc() {
        return get("cli.routes.detail.desc");
    }

    public static String getCliAddRouteDesc() {
        return get("cli.add.route.desc");
    }

    public static String getCliDelRouteDesc() {
        return get("cli.del.route.desc");
    }

    public static String getCliReloadDesc() {
        return get("cli.reload.desc");
    }

    public static String getCliConfigDesc() {
        return get("cli.config.desc");
    }

    public static String getCliConfigSetDesc() {
        return get("cli.config.set.desc");
    }

    public static String getCliSetPortDesc() {
        return get("cli.set.port.desc");
    }

    public static String getCliDatabaseDesc() {
        return get("cli.database.desc");
    }

    public static String getCliDatabaseEnableDesc() {
        return get("cli.database.enable.desc");
    }

    public static String getCliDatabaseDisableDesc() {
        return get("cli.database.disable.desc");
    }

    public static String getCliDatabaseSetDesc() {
        return get("cli.database.set.desc");
    }

    public static String getCliDatabaseTestDesc() {
        return get("cli.database.test.desc");
    }

    public static String getCliSyncDesc() {
        return get("cli.sync.desc");
    }

    public static String getCliLogDesc() {
        return get("cli.log.desc");
    }

    public static String getCliLogErrorDesc() {
        return get("cli.log.error.desc");
    }

    public static String getCliLogSearchDesc() {
        return get("cli.log.search.desc");
    }

    public static String getCliClearDesc() {
        return get("cli.clear.desc");
    }

    public static String getCliExitDesc() {
        return get("cli.exit.desc");
    }
}

Add-Type -AssemblyName System.Web
$jsonPath = "\scripts\messages_zh_CN.json"
$utf8Bom = New-Object System.Text.UTF8Encoding $true
$sw = New-Object System.IO.StreamWriter($jsonPath, $false, $utf8Bom)

$jsonData = @{
    welcome = @{
        title = "欢迎使用ELR API 网关 - 命令行管理器 v1.0"
        help_title = "命令帮助"
        help_basic = "基础命令"
        help_routes = "路由管理"
        help_config = "配置管理"
        help_db = "数据库管理"
        help_logs = "日志管理"
        goodbye = "再见！"
        lines = @(
            "+--------------------------------------------------------------------+",
            "|  欢迎使用ELR API 网关 - 命令行管理器 v1.0                    |",
            "+--------------------------------------------------------------------+",
            "| help         - 显示帮助信息                                         |",
            "| status       - 查看网关运行状态                                      |",
            "| routes       - 查看所有路由                                          |",
            "| routes id    - 查看指定路由详情                                      |",
            "| add-route    - 添加新路由 (交互式)                                    |",
            "| del-route id - 删除路由                                              |",
            "| reload       - 重载路由配置                                          |",
            "| config       - 显示当前配置                                          |",
            "| config set   - 设置配置项                                            |",
            "| set-port     - 设置网关端口                                          |",
            "| db           - 显示数据库配置                                        |",
            "| db enable    - 启用远程数据库                                        |",
            "| db disable   - 禁用远程数据库                                        |",
            "| db set       - 设置数据库配置                                        |",
            "| db test      - 测试数据库连接                                        |",
            "| sync         - 从远程数据库同步路由                                  |",
            "| log          - 查看最近日志                                          |",
            "| log error    - 查看错误日志                                          |",
            "| log keyword  - 搜索日志关键字                                        |",
            "| clear        - 清屏                                                  |",
            "| exit         - 退出管理终端                                          |",
            "+--------------------------------------------------------------------+"
        )
        enter_shell = "您可以通过以下命令进入交互式命令行:"
        or = "或"
        running = "网关正在后台运行！"
    }
    commands = @{
        help = "显示帮助信息"
        status = "查看网关运行状态"
        clear = "清屏"
        exit = "退出管理终端"
        routes_list = "查看所有路由"
        routes_detail = "查看指定路由详情"
        add_route = "添加新路由 (交互式)"
        del_route = "删除路由"
        reload = "重载路由配置"
        config_show = "显示当前配置"
        config_set = "设置配置项"
        set_port = "设置网关端口"
        db_show = "显示数据库配置"
        db_set = "设置数据库配置"
        db_enable = "启用远程数据库"
        db_disable = "禁用远程数据库"
        sync = "从远程数据库同步路由"
        log_show = "查看最近日志"
        log_lines = "查看最近N行日志"
        log_error = "查看错误日志"
        log_search = "搜索日志关键字"
    }
    status = @{
        title = "网关状态"
        status_label = "状态"
        running = "运行中"
        stopped = "已停止"
        app_name = "应用名称"
        pid = "进程ID"
        port = "端口"
        api = "API地址"
        health = "健康状态"
        up = "正常"
    }
    start = @{
        title = "正在启动ELR网关..."
        check_jar = "检查JAR文件..."
        jar_ok = "成功"
        jar_fail = "失败"
        jar_notfound = "JAR文件未找到"
        jar_tip = "请运行: mvn clean package -DskipTests"
        check_running = "检查网关是否正在运行..."
        yes = "是"
        no = "否"
        already_running = "网关已经在运行中！"
        check_java = "检查Java环境..."
        java_notfound = "Java未找到"
        ensure_logs = "确保日志目录..."
        starting = "正在启动网关..."
        background = "正在后台启动网关..."
        waiting = "进程已启动，等待8秒..."
        success = "网关启动成功！"
        failed = "网关启动失败！"
        not_responding = "网关在端口"
        check_logs = "请查看 logs/elr-gateway.log 获取更多信息"
        failed_process = "启动进程失败"
    }
    stop = @{
        title = "正在停止ELR网关..."
        graceful = "尝试通过HTTP API优雅关闭..."
        check_health = "检查网关健康状态..."
        running_ok = "网关正在运行，尝试优雅关闭..."
        calling_shutdown = "正在调用 /actuator/shutdown..."
        shutdown_ok = "通过API优雅关闭网关成功！"
        waiting_stop = "等待5秒..."
        stopped_graceful = "网关已优雅停止！"
        still_running = "网关仍在运行，尝试其他方法..."
        shutdown_failed = "HTTP API关闭失败"
        trying_other = "正在尝试其他方法..."
        cannot_reach = "无法连接到网关健康端点。网关可能运行不正常。"
        check_pid = "检查PID文件..."
        pid_found = "找到PID文件"
        stopping_java = "正在停止Java进程 (PID"
        graceful_fail = "优雅停止失败，尝试强制..."
        forcing = "进程仍在运行，强制关闭..."
        process_ok = "进程已停止"
        check_port = "检查端口"
        port_in_use = "端口被占用，PID为"
        stopped = "网关已停止。"
        stopping_process = "正在停止进程..."
        final_cleanup = "最终清理..."
    }
    api = @{
        error = "API请求失败"
        cannot_connect = "无法连接到网关"
        please_start = "请确保网关已启动"
        success = "成功"
        error_prefix = "错误"
        tip = "提示"
        info = "信息"
        warn = "警告"
    }
    cmd = @{
        unknown = "未知命令"
        help_tip = "输入 help 查看可用命令"
        prompt = "[elr-gateway] $ "
        cannot_connect_shell = "无法连接到网关"
        please_start_shell = "请先启动网关"
    }
    routes = @{
        title = "路由列表"
        count = "共"
        detail_title = "路由详情"
        id = "路由ID"
        service = "目标服务"
        pattern = "路径模式"
        add_title = "添加新路由"
        prompt_id = "请输入路由ID"
        prompt_url = "请输入目标服务URL (如: lb://elr-service)"
        prompt_pattern = "请输入路径模式 (如: /service/**)"
        add_success = "路由添加成功"
        del_prompt = "请指定要删除的路由ID"
        del_usage = "del-route id"
        del_success = "路由删除成功"
        reload_success = "路由重载成功"
    }
    config = @{
        title = "当前配置"
        app_name = "应用名称"
        port = "端口"
        datasource = "数据源"
        set_success = "配置设置成功"
        restart_tip = "注意：部分配置需要重启生效"
        setport_prompt = "请指定端口号"
        setport_usage = "set-port port"
        setport_success = "端口设置成功"
    }
    db = @{
        title = "数据库配置"
        enabled = "已启用"
        disabled = "已禁用"
        enable_success = "远程数据库已启用"
        disable_success = "远程数据库已禁用"
        test_success = "数据库连接测试成功"
        set_success = "数据库配置已更新"
        host = "主机"
        dbport = "端口"
        database = "数据库"
        status = "状态"
    }
    sync = @{
        success = "路由同步成功"
    }
    log = @{
        title = "最近日志"
        error_title = "错误日志"
        search_title = "搜索结果"
        keyword = "关键词"
        count = "共"
        lines = "条"
        recent_N = "查看最近"
        notfound = "日志文件未找到"
    }
    usage = @{
        title = "使用方法"
        actions = "可用操作"
        start = "启动网关"
        stop = "停止网关"
        restart = "重启网关"
        status = "显示网关状态"
        log = "显示最近日志"
        shell = "启动交互式命令行 (默认)"
        help = "显示此帮助"
    }
}

$jsonStr = $jsonData | ConvertTo-Json -Depth 10
$sw.Write($jsonStr)
$sw.Close()
Write-Host "JSON file saved successfully"
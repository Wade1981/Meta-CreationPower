package com.elr.gateway.config;

import com.elr.gateway.service.AdminService;
import com.elr.gateway.utils.SensitiveDataMasker;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;

@Slf4j
@Component
public class StartupRunner implements ApplicationRunner {

    @Autowired
    private AdminService adminService;

    @Override
    public void run(ApplicationArguments args) {
        log.info("========== 网关启动完成，开始初始化 ==========");

        String token = adminService.getSuperAdminToken();
        log.info("========== 超级管理员令牌已生成 ==========");
        // 安全：仅记录不可逆指纹，避免日志泄露可用令牌
        log.info("令牌指纹: {}", SensitiveDataMasker.fingerprint(token));

        log.info("========== 网关启动初始化完成 ==========");

        // 显示管理员信息（不输出令牌明文）
        System.out.println();
        System.out.println("登录管理员：admin");
        System.out.println("管理员身份：超级管理员");
        System.out.println("管理员令牌指纹：" + SensitiveDataMasker.fingerprint(token));
        System.out.println();
        System.out.print("[elr-gateway] $ ");
    }
}

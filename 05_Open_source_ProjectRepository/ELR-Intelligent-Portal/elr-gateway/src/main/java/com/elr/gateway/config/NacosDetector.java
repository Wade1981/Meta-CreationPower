package com.elr.gateway.config;

import org.springframework.stereotype.Component;
import org.springframework.web.client.RestTemplate;
import org.springframework.http.ResponseEntity;

import jakarta.annotation.PostConstruct;

@Component
public class NacosDetector {
    private boolean nacosAvailable = false;
    private String nacosUrl;
    
    @PostConstruct
    public void detect() {
        // 尝试连接 Nacos
        try {
            // 默认检测地址
            String[] nacosUrls = {
                "http://localhost:8848",
                "http://127.0.0.1:8848",
                "http://nacos:8848"
            };
            
            for (String url : nacosUrls) {
                if (checkNacos(url)) {
                    nacosAvailable = true;
                    nacosUrl = url;
                    break;
                }
            }
        } catch (Exception e) {
            nacosAvailable = false;
        }
    }
    
    private boolean checkNacos(String url) {
        try {
            RestTemplate restTemplate = new RestTemplate();
            ResponseEntity<String> response = restTemplate.getForEntity(
                url + "/nacos/v1/ns/instance/list?serviceName=test", 
                String.class
            );
            return response.getStatusCode().is2xxSuccessful();
        } catch (Exception e) {
            return false;
        }
    }
    
    public boolean isNacosAvailable() {
        return nacosAvailable;
    }
    
    public String getNacosUrl() {
        return nacosUrl;
    }
}
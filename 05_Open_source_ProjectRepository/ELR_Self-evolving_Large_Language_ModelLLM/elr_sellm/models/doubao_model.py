#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
豆包模型支持模块
"""

import json
import requests
from typing import Dict, Any, Optional

class DoubaoModel:
    """豆包模型封装"""
    
    def __init__(self, api_key: str = None, secret_key: str = None):
        self.api_key = api_key or ""
        self.secret_key = secret_key or ""
        self.access_token = ""
        self.token_expire_time = 0
    
    def _get_access_token(self):
        """获取访问令牌"""
        if not self.api_key or not self.secret_key:
            return False
        
        import time
        if self.access_token and time.time() < self.token_expire_time:
            return True
        
        url = "https://aip.baidubce.com/oauth/2.0/token"
        params = {
            "grant_type": "client_credentials",
            "client_id": self.api_key,
            "client_secret": self.secret_key
        }
        
        try:
            response = requests.post(url, params=params)
            data = response.json()
            
            if "access_token" in data:
                self.access_token = data["access_token"]
                self.token_expire_time = time.time() + data.get("expires_in", 3600)
                return True
        except Exception as e:
            print(f"[豆包] 获取token失败: {e}")
        
        return False
    
    def generate(self, prompt: str, max_tokens: int = 512) -> Optional[str]:
        """生成回复"""
        if not self._get_access_token():
            return None
        
        url = "https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/completions"
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.access_token}"
        }
        
        data = {
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "max_tokens": max_tokens,
            "temperature": 0.7
        }
        
        try:
            response = requests.post(url, headers=headers, json=data, timeout=30)
            result = response.json()
            
            if "result" in result:
                return result["result"]
            elif "error_msg" in result:
                print(f"[豆包] 错误: {result['error_msg']}")
        except Exception as e:
            print(f"[豆包] 请求失败: {e}")
        
        return None

class DoubaoLocalModel:
    """本地豆包模型封装（使用HuggingFace）"""
    
    def __init__(self):
        self.model = None
        self.tokenizer = None
    
    def load_model(self, model_name: str = "Doubao/Doubao-7B-Chat"):
        """加载模型"""
        try:
            from transformers import AutoTokenizer, AutoModelForCausalLM
            
            self.tokenizer = AutoTokenizer.from_pretrained(
                model_name,
                trust_remote_code=True
            )
            self.model = AutoModelForCausalLM.from_pretrained(
                model_name,
                trust_remote_code=True,
                torch_dtype="auto"
            )
            self.model.eval()
            print(f"[豆包] 模型加载成功: {model_name}")
            return True
        except Exception as e:
            print(f"[豆包] 模型加载失败: {e}")
            return False
    
    def generate(self, prompt: str, max_tokens: int = 512) -> Optional[str]:
        """生成回复"""
        if not self.model or not self.tokenizer:
            return None
        
        try:
            inputs = self.tokenizer(prompt, return_tensors="pt")
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=max_tokens,
                temperature=0.7,
                do_sample=True
            )
            return self.tokenizer.decode(outputs[0], skip_special_tokens=True)
        except Exception as e:
            print(f"[豆包] 生成失败: {e}")
            return None

# 示例配置
if __name__ == "__main__":
    print("豆包模型测试")
    
    # 测试API方式（需要配置API Key）
    # doubao = DoubaoModel(api_key="your_api_key", secret_key="your_secret_key")
    # result = doubao.generate("你好，介绍一下自己")
    # print(f"API结果: {result}")
    
    # 测试本地模型
    local_model = DoubaoLocalModel()
    # local_model.load_model()
    # result = local_model.generate("你好")
    # print(f"本地模型结果: {result}")

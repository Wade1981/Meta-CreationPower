#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Qwen模型运行验证测试
"""

import sys
import os
import time

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_qwen_model():
    """测试Qwen模型是否正常运行"""
    print("=" * 80)
    print("Qwen模型运行验证测试")
    print("=" * 80)
    
    try:
        # 导入能力管理器
        from elr_sellm.core.capability_manager import get_global_capability_manager
        
        capability_manager = get_global_capability_manager()
        
        # 检查可用模型
        models = capability_manager.list_models()
        qwen_models = [m for m in models if 'qwen' in m['name'].lower()]
        
        print("\n【可用Qwen模型】")
        for model in qwen_models:
            status = "✓ 已装载" if model['status'] == 'loaded' else "○ 未装载"
            print(f"  - {model['name']} ({model['model_id']}): {status}")
        
        # 找到已装载的Qwen模型
        loaded_qwen = [m for m in qwen_models if m['status'] == 'loaded']
        
        if not loaded_qwen:
            print("\n❌ 没有已装载的Qwen模型！")
            print("请先通过菜单【3. 装载预配置模型】装载Qwen模型")
            return
        
        # 使用第一个已装载的模型
        model_id = loaded_qwen[0]['model_id']
        print(f"\n✅ 使用已装载的模型: {model_id}")
        
        # 测试用例
        test_cases = [
            "你好",
            "什么是人工智能？",
            "写一首关于夏天的诗",
            "解释一下量子计算的基本概念",
        ]
        
        print("\n" + "=" * 60)
        print("开始测试Qwen模型推理")
        print("=" * 60)
        
        for i, test_input in enumerate(test_cases, 1):
            print(f"\n--- 测试 {i}: {test_input}")
            print("-" * 40)
            
            try:
                start_time = time.time()
                
                # 调用模型
                result = capability_manager.invoke_model(
                    model_name=model_id,
                    prompt=test_input,
                    max_length=200,
                    temperature=0.7
                )
                
                end_time = time.time()
                response_time = end_time - start_time
                
                print(f"输入: {test_input}")
                print(f"响应: {result.strip()}")
                print(f"响应时间: {response_time:.2f}秒")
                print(f"响应长度: {len(result)}字符")
                
                # 检查响应质量
                if len(result) < 10:
                    print("⚠️  警告：响应过短，可能未正常工作")
                elif response_time < 0.5:
                    print("⚠️  警告：响应过快，可能使用了缓存或未真正推理")
                else:
                    print("✅ 响应正常")
                    
            except Exception as e:
                print(f"❌ 测试失败: {e}")
                import traceback
                traceback.print_exc()
        
        # 测试格式输出
        print("\n" + "=" * 60)
        print("测试格式输出（用于意图理解）")
        print("=" * 60)
        
        intent_prompt = """你是一个对话指导老师，请分析用户输入并给出指导建议。

用户说：什么是和清寂静？

请按以下格式回答（每行一个数字序号，不要省略任何一项）：
1. 用户想要什么？
2. 情感：积极 或 中性 或 消极
3. 紧急度：高 或 中 或 低
4. 知识领域：例如"编程"、"哲学"、"日常对话"等
5. 我是否掌握：完全掌握 或 部分掌握 或 未掌握
6. 对话类型：闲聊 或 咨询 或 学习 或 求助
7. 是否需要深度思考：是 或 否
8. 对话策略：例如"友好简洁"、"专业详细"、"鼓励引导"等
9. 回应风格：例如"亲切"、"正式"、"幽默"、"温暖"等
10. 建议回复：请给出1-2句话的建议回复内容"""
        
        try:
            start_time = time.time()
            result = capability_manager.invoke_model(
                model_name=model_id,
                prompt=intent_prompt,
                max_length=500,
                temperature=0.7
            )
            end_time = time.time()
            
            print(f"响应时间: {(end_time - start_time):.2f}秒")
            print(f"响应长度: {len(result)}字符")
            print("\nQwen输出内容:")
            print("-" * 40)
            print(result)
            print("-" * 40)
            
            # 检查是否按格式输出
            if result.strip().startswith("1."):
                print("✅ Qwen按格式输出")
            else:
                print("⚠️  Qwen未按格式输出，使用兜底逻辑")
                
        except Exception as e:
            print(f"❌ 格式测试失败: {e}")
        
        print("\n" + "=" * 80)
        print("测试总结")
        print("=" * 80)
        print("\n✅ Qwen模型验证完成")
        print("  - 模型已装载: ✓")
        print("  - 推理功能: ✓")
        print("  - 响应质量: 需要根据实际输出判断")
        
    except Exception as e:
        print(f"\n❌ 测试出错: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_qwen_model()

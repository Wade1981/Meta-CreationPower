#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试Qwen多轮关联对话能力

测试内容：
1. 加载Qwen模型
2. 多轮对话测试 - 检查模型是否能记住上下文
3. 上下文关联测试 - 检查模型是否能关联前文内容
4. 主题连贯性测试 - 检查模型是否能保持主题连贯
"""

import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_qwen_multi_round():
    """测试Qwen多轮关联对话能力"""
    print("=" * 70)
    print("测试Qwen多轮关联对话能力")
    print("=" * 70)
    
    # 导入能力管理器
    from elr_sellm.core.capability_manager import get_global_capability_manager
    
    # 初始化能力管理器
    print("\n[步骤1] 初始化能力管理器...")
    cm = get_global_capability_manager()
    print(f"  能力管理器: {cm}")
    
    # 获取预配置模型列表并装载Qwen
    print("\n[步骤2] 装载Qwen模型...")
    preconfigured = cm.get_preconfigured_models()
    qwen_models = [m for m in preconfigured if 'qwen' in m['model_id'].lower()]
    
    if not qwen_models:
        print("  ❌ 未找到Qwen模型！")
        return
    
    qwen_model = qwen_models[0]
    model_id = qwen_model['model_id']
    model_path = qwen_model.get('default_path', None)
    print(f"  找到Qwen模型: {model_id}")
    print(f"  模型路径: {model_path}")
    
    # 使用 load_model_from_path 真正装载模型
    if model_path:
        print(f"  使用路径装载模型...")
        load_result = cm.load_model_from_path(model_path)
    else:
        load_result = cm.load_model(model_id)
    print(f"  装载结果: {load_result}")
    
    # 检查模型是否已装载（使用实际装载后的键名）
    loaded_models = list(cm.model_pool.keys())
    print(f"  已装载模型列表: {loaded_models}")
    
    # 查找包含qwen的已装载模型
    qwen_loaded = [m for m in loaded_models if 'qwen' in m.lower()]
    if not qwen_loaded:
        print("  ❌ 模型装载失败！")
        return
    
    # 使用实际装载后的模型ID
    actual_model_id = qwen_loaded[0]
    print(f"  ✅ 模型已成功装载，实际ID: {actual_model_id}")
    
    # ===== 多轮对话测试 =====
    print("\n" + "=" * 70)
    print("[测试1] 多轮对话上下文记忆测试")
    print("=" * 70)
    
    # 构建对话历史
    conversation_history = []
    
    def chat_with_context(user_input: str) -> str:
        """带上下文的对话"""
        # 构建包含历史对话的prompt
        prompt = ""
        if conversation_history:
            prompt += "以下是之前的对话历史：\n"
            for i, (q, a) in enumerate(conversation_history):
                prompt += f"用户: {q}\n助手: {a}\n"
            prompt += "\n请根据以上对话历史，回答用户的新问题。\n\n"
        
        prompt += f"用户: {user_input}\n助手:"
        
        # 调用模型
        print(f"\n[用户输入] {user_input}")
        print(f"[Prompt长度] {len(prompt)} 字符")
        
        response = cm.invoke_model(
            actual_model_id,
            prompt,
            max_length=512,
            temperature=0.7,
            debug=True
        )
        
        # 记录对话历史
        conversation_history.append((user_input, response))
        
        return response
    
    # 测试对话1：介绍自己
    print("\n--- 第1轮对话 ---")
    response1 = chat_with_context("你好，请简单介绍一下自己。")
    print(f"\n[Qwen回复]\n{response1}")
    
    # 测试对话2：询问名字（测试是否记住）
    print("\n--- 第2轮对话 ---")
    response2 = chat_with_context("你刚才说你叫什么名字？")
    print(f"\n[Qwen回复]\n{response2}")
    
    # 测试对话3：询问功能（测试关联）
    print("\n--- 第3轮对话 ---")
    response3 = chat_with_context("你提到你有什么功能？")
    print(f"\n[Qwen回复]\n{response3}")
    
    # ===== 上下文关联测试 =====
    print("\n" + "=" * 70)
    print("[测试2] 上下文关联测试")
    print("=" * 70)
    
    # 清空历史，开始新测试
    conversation_history = []
    
    # 测试对话1：设定主题
    print("\n--- 第1轮对话 ---")
    response1 = chat_with_context("我想了解厦门的天气情况。")
    print(f"\n[Qwen回复]\n{response1}")
    
    # 测试对话2：追问细节（测试关联）
    print("\n--- 第2轮对话 ---")
    response2 = chat_with_context("那夏天去厦门旅游需要注意什么？")
    print(f"\n[Qwen回复]\n{response2}")
    
    # 测试对话3：继续追问（测试连贯性）
    print("\n--- 第3轮对话 ---")
    response3 = chat_with_context("有什么推荐的景点吗？")
    print(f"\n[Qwen回复]\n{response3}")
    
    # ===== 主题连贯性测试 =====
    print("\n" + "=" * 70)
    print("[测试3] 主题连贯性测试")
    print("=" * 70)
    
    # 清空历史，开始新测试
    conversation_history = []
    
    # 测试对话1：开始主题
    print("\n--- 第1轮对话 ---")
    response1 = chat_with_context("我们来聊聊人工智能的发展历史。")
    print(f"\n[Qwen回复]\n{response1}")
    
    # 测试对话2：深入话题
    print("\n--- 第2轮对话 ---")
    response2 = chat_with_context("那深度学习是什么时候开始兴起的？")
    print(f"\n[Qwen回复]\n{response2}")
    
    # 测试对话3：关联前文
    print("\n--- 第3轮对话 ---")
    response3 = chat_with_context("你刚才提到的发展阶段，哪个阶段最重要？")
    print(f"\n[Qwen回复]\n{response3}")
    
    # ===== 分析测试结果 =====
    print("\n" + "=" * 70)
    print("[测试结果分析]")
    print("=" * 70)
    
    print("\n请检查以上回复，判断Qwen是否具备以下能力：")
    print("  1. ✅/❌ 是否能记住之前对话中提到的名字/信息")
    print("  2. ✅/❌ 是否能关联上下文，理解'那'、'刚才'等关联词")
    print("  3. ✅/❌ 是否能保持主题连贯，不偏离话题")
    print("  4. ✅/❌ 是否能根据历史对话生成合理的回复")
    
    print("\n" + "=" * 70)
    print("测试完成！")
    print("=" * 70)


def test_qwen_simple_multi_round():
    """简单多轮对话测试（无历史构建）"""
    print("=" * 70)
    print("简单多轮对话测试（测试模型自带上下文能力）")
    print("=" * 70)
    
    from elr_sellm.core.capability_manager import get_global_capability_manager
    
    cm = get_global_capability_manager()
    preconfigured = cm.get_preconfigured_models()
    qwen_models = [m for m in preconfigured if 'qwen' in m['model_id'].lower()]
    
    if not qwen_models:
        print("❌ 未找到Qwen模型！")
        return
    
    qwen_model = qwen_models[0]
    model_id = qwen_model['model_id']
    model_path = qwen_model.get('default_path', None)
    
    # 使用 load_model_from_path 真正装载模型
    if model_path:
        cm.load_model_from_path(model_path)
    else:
        cm.load_model(model_id)
    
    # 检查实际装载的模型ID
    loaded_models = list(cm.model_pool.keys())
    qwen_loaded = [m for m in loaded_models if 'qwen' in m.lower()]
    
    if not qwen_loaded:
        print("❌ 模型装载失败！")
        return
    
    actual_model_id = qwen_loaded[0]
    print(f"\n已装载模型: {actual_model_id}")
    
    # 直接对话测试（不构建历史）
    print("\n--- 测试1 ---")
    response1 = cm.invoke_model(actual_model_id, "你好，我叫张三。", max_length=256, debug=True)
    print(f"回复: {response1}")
    
    print("\n--- 测试2 ---")
    response2 = cm.invoke_model(actual_model_id, "你还记得我叫什么名字吗？", max_length=256, debug=True)
    print(f"回复: {response2}")
    
    print("\n--- 测试3 ---")
    response3 = cm.invoke_model(actual_model_id, "我想问一下厦门的天气。", max_length=256, debug=True)
    print(f"回复: {response3}")
    
    print("\n--- 测试4 ---")
    response4 = cm.invoke_model(actual_model_id, "那夏天去厦门怎么样？", max_length=256, debug=True)
    print(f"回复: {response4}")
    
    print("\n分析：")
    print("  如果回复2能正确回答'张三'，说明模型有上下文记忆能力")
    print("  如果回复4能关联回复3的话题，说明模型有上下文关联能力")
    
    print("\n测试完成！")


if __name__ == "__main__":
    print("\n请选择测试模式：")
    print("  1. 完整多轮对话测试（带历史构建）")
    print("  2. 简单多轮对话测试（测试模型自带能力）")
    
    choice = input("\n选择 (1-2): ").strip()
    
    if choice == "1":
        test_qwen_multi_round()
    elif choice == "2":
        test_qwen_simple_multi_round()
    else:
        print("无效选择，运行完整测试...")
        test_qwen_multi_round()
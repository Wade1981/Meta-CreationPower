#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Qwen模型自动装载与验证测试
"""

import sys
import os
import time

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def load_qwen_model():
    """自动装载Qwen模型"""
    from elr_sellm.core.capability_manager import get_global_capability_manager
    
    capability_manager = get_global_capability_manager()
    
    # 检查是否已装载
    models = capability_manager.list_models()
    loaded_qwen = [m for m in models if 'qwen' in m['name'].lower() and m['status'] == 'loaded']
    
    if loaded_qwen:
        print(f"✅ 已装载Qwen模型: {loaded_qwen[0]['name']}")
        return loaded_qwen[0]['model_id']
    
    # 获取预配置模型列表
    llm_models = capability_manager.get_preconfigured_models()
    llm_models = [m for m in llm_models if m.get('model_type') == 'LLM']
    
    if not llm_models:
        print("❌ 没有预配置的LLM模型")
        return None
    
    # 选择第一个Qwen模型
    qwen_config = None
    for model in llm_models:
        if 'qwen' in model['name'].lower():
            qwen_config = model
            break
    
    if not qwen_config:
        print("❌ 没有找到Qwen模型配置")
        return None
    
    model_path = qwen_config.get('default_path')
    print(f"\n尝试装载模型: {qwen_config['name']}")
    print(f"模型路径: {model_path}")
    
    # 装载模型
    try:
        success = capability_manager.load_model_from_path(model_path)
        if success:
            print("✅ 模型装载成功！")
            # 返回模型ID
            models = capability_manager.list_models()
            loaded_qwen = [m for m in models if 'qwen' in m['name'].lower() and m['status'] == 'loaded']
            if loaded_qwen:
                return loaded_qwen[0]['model_id']
        else:
            print("❌ 模型装载失败")
            return None
    except Exception as e:
        print(f"❌ 装载模型出错: {e}")
        return None

def test_qwen_inference(model_id):
    """测试Qwen模型推理"""
    from elr_sellm.core.capability_manager import get_global_capability_manager
    
    capability_manager = get_global_capability_manager()
    
    test_cases = [
        "你好",
        "什么是人工智能？",
        "写一首关于夏天的诗",
        "解释一下量子计算的基本概念",
        "什么是和清寂静？",
    ]
    
    print("\n" + "=" * 60)
    print("测试Qwen模型推理能力")
    print("=" * 60)
    
    results = []
    
    for i, test_input in enumerate(test_cases, 1):
        print(f"\n--- 测试 {i}: {test_input}")
        print("-" * 40)
        
        try:
            start_time = time.time()
            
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
            
            results.append({
                'input': test_input,
                'response': result.strip(),
                'time': response_time,
                'length': len(result)
            })
            
            if len(result) < 10:
                print("⚠️  警告：响应过短")
            elif response_time < 0.5:
                print("⚠️  警告：响应过快")
            else:
                print("✅ 响应正常")
                
        except Exception as e:
            print(f"❌ 测试失败: {e}")
    
    return results

def test_left_brain_with_qwen():
    """测试左脑使用Qwen老师"""
    print("\n" + "=" * 60)
    print("测试左脑与Qwen老师协作")
    print("=" * 60)
    
    from elr_sellm.core.left_brain import get_left_brain
    
    brain = get_left_brain()
    
    # 设置LLM模型
    models = []
    try:
        from elr_sellm.core.capability_manager import get_global_capability_manager
        cm = get_global_capability_manager()
        models = cm.list_models()
        loaded_qwen = [m for m in models if 'qwen' in m['name'].lower() and m['status'] == 'loaded']
        
        if loaded_qwen:
            model_id = loaded_qwen[0]['model_id']
            brain.set_llm_model(model_id)
            print(f"✅ 左脑已设置Qwen模型: {model_id}")
        else:
            print("❌ 没有已装载的Qwen模型")
            return
    except Exception as e:
        print(f"❌ 设置模型失败: {e}")
        return
    
    # 测试语义理解
    test_inputs = [
        "什么是和清寂静？",
        "中午好，夏天很热需要吃什么解热",
        "厦门夏天如何啊",
    ]
    
    for input_text in test_inputs:
        print(f"\n--- 测试输入: {input_text}")
        print("-" * 40)
        
        try:
            understanding = brain._semantic_understand(input_text)
            
            print(f"Qwen输出: {understanding.get('qwen_intent_understanding', '')[:100]}...")
            print(f"建议回复: {understanding.get('suggested_response') or '(无)'}")
            print(f"对话策略: {understanding.get('dialogue_strategy') or '(无)'}")
            print(f"回应风格: {understanding.get('response_style') or '(无)'}")
            
            if understanding.get('suggested_response'):
                print("✅ Qwen老师给出了建议回复")
                
                # 测试生成回复方案
                response_options = brain._generate_response_options(
                    input_text,
                    understanding['suggested_response'],
                    understanding.get('dialogue_strategy', ''),
                    understanding.get('response_style', ''),
                    understanding.get('emotion', '')
                )
                
                print(f"生成 {len(response_options)} 个回复方案")
                for idx, opt in enumerate(response_options, 1):
                    print(f"  方案{idx}: {opt}")
            else:
                print("⚠️  Qwen老师没有给出建议回复")
                
        except Exception as e:
            print(f"❌ 测试失败: {e}")
            import traceback
            traceback.print_exc()

def main():
    """主测试流程"""
    print("=" * 80)
    print("Qwen模型自动装载与验证测试")
    print("=" * 80)
    
    # 步骤1: 装载模型
    print("\n【步骤1: 装载Qwen模型】")
    model_id = load_qwen_model()
    
    if not model_id:
        print("\n❌ 无法装载Qwen模型，测试终止")
        return
    
    # 步骤2: 测试模型推理
    print("\n【步骤2: 测试Qwen模型推理】")
    test_qwen_inference(model_id)
    
    # 步骤3: 测试左脑与Qwen协作
    print("\n【步骤3: 测试左脑与Qwen老师协作】")
    test_left_brain_with_qwen()
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)

if __name__ == "__main__":
    main()

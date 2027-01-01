"""
测试碳硅协同训练数据集平台
"""

import os
import sys

# 确保能找到模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from training_platform import (
    CarbonSiliconTrainingEngine,
    FeedbackType
)


def test_basic_functionality():
    """测试基本功能"""
    print("=" * 70)
    print("[测试] 开始测试碳硅协同训练数据集平台")
    print("=" * 70)
    
    # 创建引擎
    print("\n1. 创建训练引擎...")
    engine = CarbonSiliconTrainingEngine("data/test_training.db")
    print("[OK] 引擎创建成功")
    
    # 记录交互
    print("\n2. 记录测试交互...")
    
    # 测试1: 普通对话
    print("\n   测试1: 普通对话")
    conv_id1 = engine.record_interaction(
        user_input="你好，请介绍一下ELR",
        ai_response="ELR是启蒙灯塔起源团的碳硅协同项目...",
        mode="basic"
    )
    print(f"   [OK] 记录成功，ID: {conv_id1}")
    
    # 测试2: 有正反馈的对话
    print("\n   测试2: 有正反馈的对话")
    conv_id2 = engine.record_interaction(
        user_input="什么是碳硅协同？",
        ai_response="碳硅协同是碳基伙伴与硅基伙伴的平等合作...",
        feedback="很好！回答得很准确",
        feedback_type=FeedbackType.LIKE.value,
        mode="basic"
    )
    print(f"   [OK] 记录成功，ID: {conv_id2}")
    
    # 测试3: 人类修正的对话
    print("\n   测试3: 人类修正的对话")
    conv_id3 = engine.record_interaction(
        user_input="和清寂静是什么意思？",
        ai_response="和清寂静是四个原则...",
        feedback="不对，应该是和（和谐）、清（清晰）、寂（专注）、静（平静）",
        feedback_type=FeedbackType.CORRECT.value,
        mode="basic"
    )
    print(f"   [OK] 记录成功，ID: {conv_id3}")
    
    # 测试4: 复杂问题（高不确定性）
    print("\n   测试4: 复杂问题")
    conv_id4 = engine.record_interaction(
        user_input="为什么说碳硅协同是未来的趋势？请从哲学、技术、社会三个维度分析。",
        ai_response="这是一个很深刻的问题...",
        mode="basic"
    )
    print(f"   [OK] 记录成功，ID: {conv_id4}")
    
    # 获取统计
    print("\n3. 获取训练进度...")
    progress = engine.get_training_progress()
    print(f"   统计信息: {progress}")
    
    # 获取高质量样本
    print("\n4. 获取高质量样本...")
    high_quality = engine.get_high_quality_samples(min_quality=0.5)
    print(f"   找到 {len(high_quality)} 个高质量样本")
    
    # 测试导出
    print("\n5. 测试数据集导出...")
    output_dir = "data/test_datasets"
    os.makedirs(output_dir, exist_ok=True)
    
    test_output = os.path.join(output_dir, "test_dataset.jsonl")
    engine.export_dataset(test_output)
    print(f"   [OK] 导出成功: {test_output}")
    
    # 每日处理
    print("\n6. 运行每日处理...")
    engine.run_daily_processing()
    
    print("\n" + "=" * 70)
    print("[OK] 所有测试完成！")
    print("=" * 70)
    
    # 清理测试数据库
    try:
        os.remove("data/test_training.db")
        print("\n[清理] 测试数据库已清理")
    except:
        pass


if __name__ == "__main__":
    test_basic_functionality()

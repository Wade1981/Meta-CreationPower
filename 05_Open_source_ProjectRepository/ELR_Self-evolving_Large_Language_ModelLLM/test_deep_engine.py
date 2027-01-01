"""
深度语义引擎测试脚本 - 测试组词、组句、组文章的深度学习生成机制

根据三大核心文档原理实现的测试：
1. 纯神经网络语义理解→推理→组词→组句→组文章完整原理
2. 大语言模型语义-推理-生成机制核心分析
3. 神经网络语义理解与生成系统Prompt体系设计

测试内容：
- 语义理解：词级、句级、文章级理解
- 深度推理：基于感受的推理能力
- 响应生成：组词、组句、组文章的深度学习生成
- 自我评估：评估语义理解度、推理能力、回应质量、综合学识度
- 多轮对话：维护多轮对话链能力
"""

import sys
sys.path.insert(0, '.')

import torch
from elr_sellm.core_dev.deep_semantic_engine import get_integrated_engine

print('===== 深度语义引擎测试 =====')
engine = get_integrated_engine()

# 扩展词汇表以支持更丰富的生成
extended_vocab = {
    0: '',
    1: '<sos>',
    2: '<eos>',
    3: '我', 4: '你', 5: '他', 6: '她', 7: '它',
    8: '是', 9: '有', 10: '在', 11: '不', 12: '了',
    13: '和', 14: '的', 15: '人', 16: '都', 17: '一',
    18: '一个', 19: '上', 20: '也', 21: '很', 22: '到',
    23: '说', 24: '要', 25: '去', 26: '会', 27: '着',
    28: '没有', 29: '看', 30: '好', 31: '自己', 32: '这',
    33: '那个', 34: '我们', 35: '你们', 36: '他们', 37: '什么',
    38: '怎么', 39: '为什么', 40: '因为', 41: '所以', 42: '但是',
    43: '如果', 44: '可以', 45: '能', 46: '想', 47: '觉得',
    48: '知道', 49: '了解', 50: '理解', 51: '认为', 52: '希望',
    53: '需要', 54: '应该', 55: '必须', 56: '可能', 57: '应该',
    58: '问题', 59: '答案', 60: '想法', 61: '观点', 62: '建议',
    63: '帮助', 64: '支持', 65: '感谢', 66: '欢迎', 67: '再见',
    68: '您好', 69: '请问', 70: '关于', 71: '对于', 72: '根据',
    73: '分析', 74: '讨论', 75: '探讨', 76: '交流', 77: '分享',
    78: '深入', 79: '详细', 80: '简单', 81: '重要', 82: '有趣',
    83: '话题', 84: '方面', 85: '角度', 86: '例子', 87: '方法',
    88: '步骤', 89: '过程', 90: '结果', 91: '总结', 92: '结论',
    93: '很好', 94: '太棒了', 95: '不错', 96: '精彩', 97: '深入',
    98: '继续', 99: '补充', 100: '完整',
    # 新增词汇
    101: '学习', 102: '知识', 103: '技术', 104: '人工智能', 105: '机器',
    106: '深度', 107: '神经网络', 108: '模型', 109: '训练', 110: '数据',
    111: '算法', 112: '计算机', 113: '程序', 114: '系统', 115: '功能',
    116: '能力', 117: '理解', 118: '推理', 119: '生成', 120: '对话',
    121: '语义', 122: '上下文', 123: '记忆', 124: '理解', 125: '思考',
    126: '回答', 127: '提问', 128: '解释', 129: '说明', 130: '介绍',
    131: '概念', 132: '原理', 133: '方法', 134: '应用', 135: '实践',
    136: '研究', 137: '探索', 138: '发展', 139: '进步', 140: '创新',
    141: '不同', 142: '相同', 143: '比较', 144: '分析', 145: '讨论',
    146: '交流', 147: '分享', 148: '帮助', 149: '支持', 150: '指导'
}

# 更新引擎词汇表
if hasattr(engine, 'vocabulary'):
    engine.vocabulary = extended_vocab

print('\n测试1: 简单对话 - 测试组词、组句能力')
result = engine('你好，我想了解一下深度学习')
print(f'输入: {result["input_text"]}')

# 打印Token分析结果
token_analysis = result.get('token_analysis', {})
if token_analysis:
    print(f"\n【Token拆分】: {token_analysis.get('tokens', [])}")
    print(f"【词组组合】: {token_analysis.get('phrases', [])}")
    
print(f'\n输出: {result["response_text"]}')
print(f'是否深度学习: {result["is_deep_learning"]}')

print('\n测试2: 自我评估结果')
assessment = result['self_assessment']
stage_names = ['词汇期', '句子期', '段落期', '篇章期']
stage = assessment.get('learning_stage', 0)
print(f'综合学识度: {assessment["overall_knowledge_level"]:.3f}')
print(f'学习阶段: {stage_names[stage] if stage < len(stage_names) else "未知"} (阶段{stage})')
print(f'语义理解度: {assessment["comprehension"]["average"]:.3f}')
print(f'  - 词理解: {assessment["comprehension"]["word_understanding"]:.3f}')
print(f'  - 句理解: {assessment["comprehension"]["sentence_understanding"]:.3f}')
print(f'  - 文章理解: {assessment["comprehension"]["article_understanding"]:.3f}')
print(f'推理能力: {assessment["inference"]["average"]:.3f}')
if 'reasoning_types' in assessment["inference"]:
    for reason_type, score in assessment["inference"]["reasoning_types"].items():
        print(f'  - {reason_type}: {score:.3f}')
print(f'回应质量: {assessment["response_quality"]["average"]:.3f}')
print(f'对话维护: {assessment["dialogue_maintenance"]["average"]:.3f}')

print('\n测试3: 生成权重（组词、组句、组文章）')
weights = result['generation_weights']
print(f'组词权重: {weights.get("word_formation", 0):.3f}')
print(f'组句权重: {weights.get("sentence_formation", 0):.3f}')
print(f'组文章权重: {weights.get("article_formation", 0):.3f}')
print(f'语法力评分: {weights.get("avg_syntactic_score", 0):.3f}')
print(f'语义力评分: {weights.get("avg_semantic_score", 0):.3f}')
print(f'话语力评分: {weights.get("avg_discourse_score", 0):.3f}')

print('\n测试3.5: 生成类型分析')
gen_type = result.get('generation_type', {})
print(f"学习阶段: {gen_type.get('stage_name', '未知')} (阶段{gen_type.get('learning_stage', 0)})")
print(f"期望生成类型: {gen_type.get('expected_type', '未知')} - {gen_type.get('expected_desc', '')}")
print(f"实际生成类型: {gen_type.get('actual_type', '未知')}")
print(f"内容完整度: {gen_type.get('content_degree', 0):.2f}")
print(f"字符数: {gen_type.get('char_count', 0)}")

print('\n测试4: 多轮对话 - 测试对话链维护能力')
result2 = engine('深度学习和机器学习有什么区别？')
print(f'输入: {result2["input_text"]}')
print(f'输出:\n{result2["response_text"]}')
print(f'轮次: {result2["turn_count"]}')

print('\n测试5: 对话状态')
dialogue_state = result2['dialogue_state']
print(f'对话阶段: {dialogue_state.get("phase", "未知")}')
print(f'交互次数: {dialogue_state.get("turn_count", 0)}')

print('\n测试6: 记忆摘要')
memory_summary = result2['memory_summary']
print(f'词汇级记忆: {memory_summary.get("lexical_count", 0)}')
print(f'命题级记忆: {memory_summary.get("propositional_count", 0)}')
print(f'核心实体: {memory_summary.get("entity_count", 0)}')

print('\n测试7: 复杂问题推理')
result3 = engine('为什么深度学习在自然语言处理中如此重要？')
print(f'输入: {result3["input_text"]}')
print(f'输出:\n{result3["response_text"]}')
inference = result3.get('inference', {})
print(f'推理类型: {inference.get("inference_type", ["未知"])[0]}')

print('\n测试8: 生成详情分析')
details = result3.get('generation_details', [])
if details:
    print(f'生成步数: {len(details)}')
    for i, detail in enumerate(details[:5]):  # 只显示前5步
        print(f'  步{i}: token={detail.get("token", 0)}, 组词权重={detail.get("word_weight", [0])[0]:.3f}, 组句权重={detail.get("sentence_weight", [0])[0]:.3f}, 组文章权重={detail.get("article_weight", [0])[0]:.3f}')

print('\n===== 测试完成 =====')

# 输出架构总结
print('\n===== 架构总结 =====')
print('已实现的深度学习模块:')
print('1. DeepSemanticComprehension - 深度语义理解（词级→句级→文章级）')
print('2. DeepInferenceNetwork - 深度推理网络（状态转移推理、逻辑轨道导航）')
print('3. ResponseGenerationNetwork - 响应生成网络（组词、组句、组文章）')
print('4. SelfAssessmentNetwork - 自我评估网络（学识度评估）')
print('5. MultiTurnMemoryManager - 多轮对话记忆管理（分层记忆架构）')
print('')
print('核心机制:')
print('- 组词: 四重约束（统计约束、语义约束、对话约束、知识约束）')
print('- 组句: 四股力共同作用（语法力、语义力、话语力、知识力）')
print('- 组文章: 篇章相位控制（引言→论证→例证→总结）+ KV缓存')
print('- 自我评估: 语义理解度、推理能力、回应质量、对话维护能力')
#!/usr/bin/env python3
"""
ELR-SELLM - 碳硅协同智能系统（增强版）

按开发规范优化架构:
- 左脑: 外交官 + 语义理解 + 需求分级
- 右脑: 深度思考 + 多层Transformer + 交付物生成
- 双脑通信: 标准化语义任务包
"""

import sys
import os
import time
from typing import Dict, Any, Optional
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 全局变量：是否正在等待用户输入
waiting_for_input = False


def _is_exit_intent(user_input: str) -> bool:
    """
    检测用户是否有退出对话的意图
    
    Args:
        user_input: 用户输入文本
        
    Returns:
        True - 用户有退出意图
        False - 用户没有退出意图
    """
    exit_keywords = [
        '退出', '结束', '离开', '再见', '拜拜', 'goodbye', 'quit', 'exit',
        '退出对话', '结束对话', '结束聊天', '退出聊天',
        '我要走了', '我先走了', '下次聊', '下次见',
        '停止对话', '关闭对话', '结束会话'
    ]
    
    user_input_lower = user_input.lower()
    
    for keyword in exit_keywords:
        if keyword.lower() in user_input_lower:
            return True
    
    return False


# 本地模型统一路径：与 left_brain.py / capability_manager.py 的登记路径保持一致
LOCAL_MODEL_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "ModelScope_Models", "qwen", "Qwen2-0___5B-Instruct")


def print_progress_bar(current, total, prefix='', suffix='', length=50, fill='='):
    """显示进度条（使用ASCII字符避免编码问题）"""
    percent = current / total if total > 0 else 1
    filled = int(length * percent)
    bar = fill * filled + '.' * (length - filled)
    try:
        print(f'\r{prefix} [{bar}] {current}/{total} {suffix}', end='', flush=True)
    except UnicodeEncodeError:
        # 如果编码失败，使用纯ASCII字符
        suffix_ascii = suffix.replace('✓', '[OK]').replace('⚠', '[WARN]').replace('✗', '[FAIL]')
        print(f'\r{prefix} [{bar}] {current}/{total} {suffix_ascii}', end='', flush=True)


def print_banner():
    """打印欢迎横幅（使用ASCII字符避免编码问题）"""
    try:
        banner = """
╔══════════════════════════════════════════════════════════════════════╗
║                                                                      ║
║           ELR-SELLM - 碳硅协同智能系统（增强版）                     ║
║                                                                      ║
║     Enlightenment Lighthouse Self-Evolving Large Language Model      ║
║                                                                      ║
║  -----------------------------------------------------------------  ║
║                                                                      ║
║  基于"和清寂静"原则构建的下一代智能系统                              ║
║                                                                      ║
║  +=================================================================+   ║
║  |  核心架构（按开发规范优化）:                                      |   ║
║  |    +-- 左脑层: 语义理解、需求分级、快速响应                       |   ║
║  |    +-- 右脑层: 多层Transformer、深度推理、交付物生成              |   ║
║  |    +-- 记忆系统: SQLite持久化、共享Token上下文                  |   ║
║  |    +-- 双脑通信: 标准化语义任务包                               |   ║
║  +=================================================================+   ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝
        """
        print(banner)
    except UnicodeEncodeError:
        # 如果编码失败，使用纯ASCII版本
        print("="*70)
        print("         ELR-SELLM - 碳硅协同智能系统（增强版）")
        print("="*70)
        print("  Enlightenment Lighthouse Self-Evolving Large Language Model")
        print("-"*70)
        print("  基于'和清寂静'原则构建的下一代智能系统")
        print("-"*70)
        print("  核心架构:")
        print("    * 左脑层: 语义理解、需求分级、快速响应")
        print("    * 右脑层: 多层Transformer、深度推理、交付物生成")
        print("    * 记忆系统: SQLite持久化、共享Token上下文")
        print("    * 双脑通信: 标准化语义任务包")
        print("="*70)


def initialize_system():
    """系统初始化 - 按新架构加载左右脑和对话编排器"""
    print("\n" + "="*70)
    print("[启动] 正在启动 ELR-SELLM 碳硅协同智能系统...")
    print("="*70)
    
    left_brain = None
    right_brain = None
    distributed_memory = None
    neural_memory = None
    heart_domain_memory = None
    # 三个预留组件：当前没有可用实现，恒为 None；保留参数是为了不改动编排器接口
    async_engine = None
    learning_studio = None
    resonance_evaluator = None
    dialogue_orchestrator = None
    
    # 局部标记
    local_token_ok = False
    local_semantic_ok = False
    local_llm_ok = False
    
    # 步骤1: 加载共享Token系统
    print("\n[初始化] 加载共享Token系统...")
    time.sleep(0.2)
    
    try:
        from elr_sellm.core.token_system import get_global_tokenizer, get_global_context
        tokenizer = get_global_tokenizer()
        shared_context = get_global_context()
        local_token_ok = True
        print_progress_bar(1, 8, prefix='[初始化]',
                           suffix=f'共享Token系统加载完成 [OK] '
                                  f'({type(tokenizer).__name__} / {type(shared_context).__name__})')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[警告] 共享Token系统加载失败: {e}")
        print_progress_bar(1, 8, prefix='[初始化]', suffix='共享Token系统部分加载 [WARN]')
        time.sleep(0.2)
    
    # 步骤2: 加载高阶记忆系统
    print("\n[初始化] 加载高阶记忆系统...")
    time.sleep(0.2)
    
    try:
        from elr_sellm.core_dev.neural_dynamic_memory import get_neural_memory
        from elr_sellm.core_dev.heart_domain_memory import get_heart_domain_memory
        neural_memory = get_neural_memory()
        heart_domain_memory = get_heart_domain_memory()
        print_progress_bar(2, 8, prefix='[初始化]', suffix=f'高阶记忆系统加载完成 [OK]')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[警告] 高阶记忆系统加载失败: {e}")
        neural_memory = None
        heart_domain_memory = None
        print_progress_bar(2, 8, prefix='[初始化]', suffix='高阶记忆系统部分加载 [WARN]')
        time.sleep(0.2)
    
    # 步骤3: 初始化分布式记忆系统（SQLite版本）
    print("\n[初始化] 初始化分布式记忆系统...")
    time.sleep(0.2)
    
    try:
        from elr_sellm.core_dev.distributed_memory import DistributedMemorySystem
        distributed_memory = DistributedMemorySystem(db_path="./memory/elr_memory.db")
        print_progress_bar(3, 8, prefix='[初始化]', suffix=f'分布式记忆系统SQLite版本加载完成 [OK]')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[警告] 分布式记忆系统加载失败: {e}")
        distributed_memory = None
        print_progress_bar(3, 8, prefix='[初始化]', suffix='分布式记忆系统未加载 [WARN]')
        time.sleep(0.2)
    
    # 步骤4: 初始化左脑（外交官）- 提前到这里，确保Qwen模型先加载，供后续组件复用
    print("\n[初始化] 初始化左脑（外交官）...")
    time.sleep(0.2)
    
    try:
        from elr_sellm.core_dev.left_brain import get_left_brain
        left_brain = get_left_brain()
        # 本地 LLM（Qwen2-0.5B-Instruct）是否真的加载成功，供状态表如实显示
        local_llm_ok = bool(getattr(left_brain, "trainer_ready", False))
        print_progress_bar(4, 8, prefix='[初始化]', suffix='左脑（外交官）初始化完成 [OK]')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[警告] 左脑初始化失败: {e}")
        left_brain = None
        print_progress_bar(4, 8, prefix='[初始化]', suffix='左脑未加载 [WARN]')
        import traceback
        traceback.print_exc()
        time.sleep(0.2)
    
    # 步骤5: 加载深度语义理解引擎（移到左脑之后，以便复用Qwen模型）
    print("\n[初始化] 加载深度语义理解引擎...")
    time.sleep(0.2)
    
    try:
        from elr_sellm.core.deep_semantic_transformer import get_semantic_engine
        semantic_engine = get_semantic_engine()
        local_semantic_ok = True
        print_progress_bar(5, 8, prefix='[初始化]', suffix='深度语义理解引擎加载完成 [OK]')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[警告] 深度语义理解引擎加载失败: {e}")
        print_progress_bar(5, 8, prefix='[初始化]', suffix='语义引擎部分加载 [WARN]')
        time.sleep(0.2)
    
    # 步骤6: 初始化右脑（深度思考）
    print("\n[初始化] 初始化右脑（深度思考）...")
    time.sleep(0.2)
    
    try:
        from elr_sellm.core_dev.right_brain import get_right_brain
        right_brain = get_right_brain()
        print_progress_bar(6, 8, prefix='[初始化]', suffix='右脑（深度思考）初始化完成 [OK]')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[警告] 右脑初始化失败: {e}")
        right_brain = None
        print_progress_bar(6, 8, prefix='[初始化]', suffix='右脑未加载 [WARN]')
        import traceback
        traceback.print_exc()
        time.sleep(0.2)
    
    # 步骤7: 初始化对话编排器
    print("\n[初始化] 初始化对话编排器...")
    time.sleep(0.2)
    
    try:
        from elr_sellm.services_dev.dialogue_orchestrator import DialogueOrchestrator
        dialogue_orchestrator = DialogueOrchestrator(
            left_brain=left_brain,
            right_brain=right_brain,
            memory_system=distributed_memory,
            async_engine=async_engine,
            learning_studio=learning_studio,
            resonance_evaluator=resonance_evaluator
        )
        print_progress_bar(7, 8, prefix='[初始化]', suffix='对话编排器初始化完成 [OK]')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[警告] 对话编排器初始化失败: {e}")
        dialogue_orchestrator = None
        print_progress_bar(7, 8, prefix='[初始化]', suffix='对话编排器未加载 [WARN]')
        import traceback
        traceback.print_exc()
        time.sleep(0.2)
    
    # 完成
    print_progress_bar(8, 8, prefix='[初始化]', suffix='系统初始化完成 [OK]')
    time.sleep(0.3)
    
    print("\n" + "="*70)
    print("[成功] ELR-SELLM 碳硅协同智能系统初始化完成！")
    print("="*70)
    
    # 显示系统状态
    print("\n[系统状态]")
    print("─"*70)
    print("┌─────────────────┬────────────────────────────────────────────┐")
    print("│ 组件            │ 状态                                       │")
    print("├─────────────────┼────────────────────────────────────────────┤")
    print(f"│ 共享Token系统   │ {'OK 已启用' if (local_token_ok) else 'NO 未启用'}                                   │")
    print(f"│ 深度语义引擎    │ {'OK 已启用' if (local_semantic_ok) else 'NO 未启用'}                                   │")
    print(f"│ 左脑（外交官）  │ {'OK 已启用' if left_brain else 'NO 未启用'}                                   │")
    print(f"│ 右脑（深度思考）│ {'OK 已启用' if right_brain else 'NO 未启用'}                                   │")
    print(f"│ 本地LLM模型     │ {'OK 已加载' if local_llm_ok else 'NO 未安装(离线降级)'}                       │")
    print(f"│ 神经元动态记忆  │ {'OK 已启用' if neural_memory else 'NO 未启用'}                                   │")
    print(f"│ 心域瞬时记忆    │ {'OK 已启用' if heart_domain_memory else 'NO 未启用'}                                   │")
    print(f"│ 分布式记忆SQLite│ {'OK 已启用' if distributed_memory else 'NO 未启用'}                                   │")
    print(f"│ 对话编排器      │ {'OK 已启用' if dialogue_orchestrator else 'NO 未启用'}                                   │")
    print("└─────────────────┴────────────────────────────────────────────┘")
    
    if distributed_memory:
        # 树型记忆结构: 树根(主轴) → 树干(项目) → 树枝(伙伴) → 树叶(上下文)
        print("\n[分布式记忆系统 - 树型记忆结构]")
        print("  树根(主轴) → 树干(项目) → 树枝(伙伴) → 树叶(上下文)")
        
        # 获取存储层的统计信息
        try:
            storage_stats = distributed_memory.storage.get_stats()
            print(f"  - 主轴话题（树根）: {storage_stats.get('spindle_count', 0)}个")
            print(f"  - 项目记忆（树干）: {storage_stats.get('project_count', 0)}个")
            print(f"  - 伙伴档案（树枝）: {storage_stats.get('partner_count', 0)}个")
            print(f"  - 上下文记忆（树叶）: {storage_stats.get('context_count', 0)}条")
            print(f"  - 偏好记录: {storage_stats.get('preference_count', 0)}条")
        except Exception as e:
            print(f"  [警告] 无法获取统计信息: {e}")
    
    return left_brain, right_brain, distributed_memory, dialogue_orchestrator


class EnhancedDialogSystem:
    """增强版对话系统 - 按新架构实现"""
    
    def __init__(self, left_brain=None, right_brain=None, distributed_memory=None):
        self.left_brain = left_brain
        self.right_brain = right_brain
        self.distributed_memory = distributed_memory
        self.conversation_history = []
        self.turn_count = 0
    
    def display_system_info(self):
        """显示系统信息"""
        print("\n" + "="*70)
        print("[系统信息]")
        print("="*70)
        print(f"  当前轮次: {self.turn_count}")
        print(f"  历史记录: {len(self.conversation_history)}条")
        
        if self.distributed_memory:
            stats = self.distributed_memory.get_memory_stats()
            print(f"\n[记忆系统]")
            print(f"  - 上下文: {stats.get('context_count', 0)}条")
            print(f"  - 主轴话题: {stats.get('spindle_count', 0)}个")
            print(f"  - 偏好: {stats.get('preference_count', 0)}条")
    
    def add_to_memory(self, user_input: str, response: str, is_important: bool = False):
        """添加到分布式记忆"""
        if not self.distributed_memory:
            return
        
        try:
            self.distributed_memory.add_conversation(
                content=f"用户: {user_input}\nAI: {response}",
                is_important=is_important
            )
        except Exception as e:
            print(f"[警告] 添加到记忆失败: {e}")
    
    def process(self, user_input: str) -> str:
        """
        按新架构处理用户输入:
        1. 左脑语义理解 + 需求分级
        2. 如果简单: 左脑快速应答，同步右脑
        3. 如果复杂: 左脑打包语义任务包 -> 右脑深度思考
        """
        self.turn_count += 1
        
        print("\n" + "="*70)
        print(f"[第 {self.turn_count} 轮对话]")
        print("="*70)
        
        final_response = "抱歉，系统异常，请稍后再试。"
        
        try:
            # ========== 步骤1: 左脑统一处理 ==========
            if self.left_brain:
                left_result = self.left_brain.process_user_input(user_input)
                final_response = left_result.get('final_response', final_response)
                
                # 显示处理信息
                status = left_result.get('status', 'unknown')
                demand_level = left_result.get('demand_level', 'simple')
                understanding = left_result.get('understanding', {})
                
                if status == 'quick_response':
                    print("\n[左脑] 快速应答完成")
                    print(f"[左脑] 需求级别: {demand_level}")
                elif status == 'deep_thinking':
                    print(f"\n[左脑] 需求级别: {demand_level}")
                    print(f"[左脑] 已触发右脑深度思考")
                    
                    # 显示右脑深度推理过程（字段与 right_brain._stage4_deep_reasoning 的返回结构一致）
                    right_result = left_result.get('right_brain_result') or {}
                    reasoning = right_result.get('deep_reasoning') or {}
                    if reasoning:
                        print(f"[右脑] 推理主题: {reasoning.get('topic', 'unknown')}")
                        print(f"[右脑] 联想 {len(reasoning.get('associations') or [])} 条"
                              f"，灵感 {len(reasoning.get('inspirations') or [])} 条"
                              f"，抽取规则 {len(reasoning.get('extracted_rules') or [])} 条")
                        policy = reasoning.get('weaning_policy') or {}
                        if policy:
                            print(f"[右脑] 断奶策略: 内源引擎={'开' if policy.get('run_internal_engines') else '关'}"
                                  f"，LLM回退={'允许' if policy.get('allow_llm_fallback') else '禁止'}")
            else:
                # 左脑不可用时的备用响应
                final_response = self._fallback_response(user_input)
                print("\n[系统] 左脑未启用，使用备用响应")
        
        except Exception as e:
            print(f"[错误] 处理异常: {e}")
            import traceback
            traceback.print_exc()
            final_response = self._fallback_response(user_input)
        
        # 存储历史
        self.conversation_history.append({
            'turn': self.turn_count,
            'user_input': user_input,
            'response': final_response,
            'timestamp': time.time()
        })
        
        # 添加到记忆
        is_important = len(user_input) > 50 or '分析' in user_input or '设计' in user_input
        self.add_to_memory(user_input, final_response, is_important)
        
        # 显示最终响应
        print("\n" + "="*70)
        print("[最终回应]")
        print("="*70)
        print(f"\n{final_response}")
        
        return final_response
    
    def _fallback_response(self, user_input: str) -> str:
        """备用响应"""
        greetings = ['你好', '嗨', '哈喽', 'hello']
        if any(g in user_input.lower() for g in greetings):
            return "你好！我是清源，很高兴见到你！有什么可以帮助你的吗？"
        
        if '再见' in user_input or '拜拜' in user_input:
            return "再见！期待下次与你交流！"
        
        if '谢谢' in user_input:
            return "不客气！随时为你服务！"
        
        return "我收到你的消息了！让我继续学习和思考。"
    
    def display_history(self):
        """显示对话历史"""
        if not self.conversation_history:
            print("\n[对话历史] 暂无记录")
            return
        
        print("\n" + "="*70)
        print(f"[对话历史] 共 {len(self.conversation_history)} 轮")
        print("="*70)
        
        for conv in self.conversation_history:
            print(f"\n[第 {conv['turn']} 轮]")
            print(f"  用户: {conv['user_input'][:50]}{'...' if len(conv['user_input']) > 50 else ''}")
            print(f"  AI: {conv['response'][:50]}{'...' if len(conv['response']) > 50 else ''}")


def run_left_right_brain_mode(left_brain, right_brain, distributed_memory):
    """左右脑协同模式"""
    print("\n" + "="*70)
    print("[左右脑协同模式] 按开发规范优化的语义推理系统")
    print("="*70)
    
    dialog_system = EnhancedDialogSystem(
        left_brain=left_brain,
        right_brain=right_brain,
        distributed_memory=distributed_memory
    )
    
    print("\n欢迎使用 ELR-SELLM 碳硅协同智能系统！")
    print("-"*70)
    print("特点:")
    print("  * 左脑语义理解 + 需求分级")
    print("  * 右脑多层Transformer深度推理")
    print("  * 标准化语义任务包通信")
    print("  * SQLite持久化记忆存储")
    print("-"*70)
    print("可用命令:")
    print("  - quit      - 退出")
    print("  - history   - 查看对话历史")
    print("  - clear     - 清空对话历史")
    print("  - status    - 显示系统状态")
    print("-"*70)
    
    while True:
        try:
            user_input = input("\n你 > ").strip()
            if not user_input:
                continue
            
            if user_input.lower() == 'quit':
                print("\n[系统] 更新对话记忆...")
                # 更新分布式记忆
                if distributed_memory:
                    memory_updates = distributed_memory.end_conversation()
                    if memory_updates:
                        print("[系统] 已更新的记忆内容:")
                        for key, value in memory_updates.items():
                            print(f"  * {key}: {value}")
                    else:
                        print("[系统] 对话历史已保存！")
                else:
                    print("[系统] 对话历史已保存！")
                print("再见！")
                break
            
            if user_input.lower() == 'history':
                dialog_system.display_history()
                continue
            
            if user_input.lower() == 'clear':
                dialog_system.conversation_history = []
                dialog_system.turn_count = 0
                print("\n对话历史已清空！")
                continue
            
            if user_input.lower() == 'status':
                dialog_system.display_system_info()
                continue
            
            # 检查退出意图（在处理对话之前）
            if _is_exit_intent(user_input):
                print("\n[确认退出] 你确定要结束对话吗？(是/否)")
                confirm_input = input("确认 > ").strip().lower()
                if confirm_input in ['是', '是的', '确定', '要退出', '退出']:
                    print("\n[系统] 更新对话记忆...")
                    # 更新分布式记忆
                    if distributed_memory:
                        distributed_memory.end_conversation()
                    print("[系统] 对话历史已保存！")
                    print("再见！")
                    break
                else:
                    print("\n[系统] 继续对话...")
                    continue
            
            # 处理对话
            dialog_system.process(user_input)
            
        except KeyboardInterrupt:
            print("\n再见！")
            break


def run_dialogue_orchestrator_mode(dialogue_orchestrator, left_brain, right_brain, distributed_memory):
    """对话编排器模式 - 四种模式切换"""
    print("\n" + "="*70)
    print("[对话编排器模式] 四种对话模式智能切换")
    print("="*70)
    
    if not dialogue_orchestrator:
        print("\n[错误] 对话编排器未启用")
        return
    
    print("\n欢迎使用 ELR-SELLM 对话编排器系统！")
    print("-"*70)
    print("特点:")
    print("  * 日常伙伴对话模式 - 轻松聊天、情感共鸣")
    print("  * 工作协同模式 - 高效工作、交付物生成")
    print("  * 协同进步对话模式 - 双向学习、共同进步")
    print("  * 同频共振对话模式 - 深度思维、协同创新")
    print("  * 自动模式选择 - 智能识别用户需求")
    print("-"*70)
    print("可用命令:")
    print("  - quit      - 退出")
    print("  - history   - 查看对话历史")
    print("  - clear     - 清空对话历史")
    print("  - status    - 显示系统状态")
    print("  - mode:X    - 切换模式 (X=partner/work/learning/resonance/auto)")
    print("─"*70)
    
    # 检查并显示重连接提示（如果有历史记忆）
    if left_brain and hasattr(left_brain, 'generate_reconnection_prompt'):
        reconnection_prompt = left_brain.generate_reconnection_prompt()
        if reconnection_prompt:
            print("\n" + "─"*70)
            print("[记忆回游]")
            print("─"*70)
            print(reconnection_prompt)
            print("─"*70)
    
    current_mode_override = "auto"
    
    # 老师回复缓冲区（用于回调）
    pending_teacher_responses = []
    
    def on_teacher_response(data):
        """老师回复回调函数"""
        response = data.get('response', '')
        if response and response != "老师暂时无法回复，请稍后再试。":
            pending_teacher_responses.append(response)
            print(f"\n[老师回复]")
            print(f"──────────────────────────────")
            print(f"{response}")
            print(f"──────────────────────────────")
            # 恢复用户输入提示
            if waiting_for_input:
                print("\n你 > ", end='', flush=True)
    
    # 设置左脑的主动对话回调
    if left_brain:
        left_brain.on_active_response = on_teacher_response
    
    # 使用标准输入（支持中文）
    global waiting_for_input
    while True:
        try:
            # 使用 input() 函数，支持中文输入
            waiting_for_input = True
            user_input = input("\n你 > ").strip()
            waiting_for_input = False
            
            if not user_input:
                continue
            
            if user_input.lower() == 'quit':
                print("\n[系统] 更新对话记忆...")
                # 更新分布式记忆
                if distributed_memory:
                    memory_updates = distributed_memory.end_conversation()
                    if memory_updates:
                        print("[系统] 已更新的记忆内容:")
                        for key, value in memory_updates.items():
                            print(f"  * {key}: {value}")
                    else:
                        print("[系统] 对话历史已保存！")
                else:
                    print("[系统] 对话历史已保存！")
                print("再见！")
                break
            
            if user_input.lower() == 'history':
                # 显示对话历史
                stats = dialogue_orchestrator.get_mode_stats()
                print(f"\n[对话统计]")
                print(f"  会话ID: {stats.get('session_id', 'unknown')}")
                print(f"  总对话数: {stats.get('total_conversations', 0)}")
                print(f"  模式切换: {stats.get('mode_switch_count', 0)}次")
                print(f"  模式分布: {stats.get('mode_distribution', {})}")
                continue
            
            if user_input.lower() == 'clear':
                dialogue_orchestrator.conversation_history = []
                print("\n对话历史已清空！")
                continue
            
            if user_input.lower() == 'status':
                stats = dialogue_orchestrator.get_mode_stats()
                print(f"\n[系统状态]")
                print(f"  当前模式: {stats.get('current_mode', 'unknown')}")
                print(f"  会话时长: {stats.get('session_duration', 0):.1f}秒")
                print(f"  总对话数: {stats.get('total_conversations', 0)}")
                continue
            
            # 检查是否是模式切换命令
            if user_input.lower().startswith('mode:'):
                mode_str = user_input[5:].strip().lower()
                valid_modes = ['partner', 'work', 'learning', 'resonance', 'auto']
                if mode_str in valid_modes:
                    current_mode_override = mode_str
                    if mode_str != 'auto':
                        success = dialogue_orchestrator.set_mode(mode_str)
                        if success:
                            print(f"\n已切换到 {mode_str} 模式！")
                        else:
                            print(f"\n模式切换失败")
                    else:
                        print(f"\n已切换到自动模式！")
                else:
                    print(f"\n无效模式！请选择: {valid_modes}")
                continue
            
            # 检查退出意图（在处理对话之前）
            if _is_exit_intent(user_input):
                print("\n[确认退出] 你确定要结束对话吗？(是/否)")
                confirm_input = input("确认 > ").strip().lower()
                if confirm_input in ['是', '是的', '确定', '要退出', '退出']:
                    print("\n[系统] 更新对话记忆...")
                    # 更新分布式记忆
                    if distributed_memory:
                        distributed_memory.end_conversation()
                    print("[系统] 对话历史已保存！")
                    print("再见！")
                    break
                else:
                    print("\n[系统] 继续对话...")
                    continue
            
            # 处理对话
            print("\n[对话编排器] 处理中...")
            dialog_response = dialogue_orchestrator.chat(
                user_input=user_input,
                mode=current_mode_override,
                partner_id="default"
            )
            
            # 检查是否是异步处理状态
            if dialog_response.status == 'processing':
                # 异步处理中，立即显示输入提示，允许用户继续输入
                print("\n" + "="*70)
                print("[响应]")
                print("="*70)
                
                if dialog_response.quick_response:
                    print(f"\n快速响应: {dialog_response.quick_response}")
                
                # 立即显示输入提示，不等待异步处理完成
                print("\n你 > ", end='', flush=True)
                continue
            
            # 显示响应
            print("\n" + "="*70)
            print("[响应]")
            print("="*70)
            
            if dialog_response.quick_response:
                print(f"\n快速响应: {dialog_response.quick_response}")
            
            full_response = dialog_response.full_response or "抱歉，没有生成完整响应。"
            print(f"\n完整响应:\n{full_response}")
            
            if dialog_response.deliverable:
                print(f"\n[交付物]")
                print(f"  类型: {dialog_response.deliverable.get('type', 'unknown')}")
                deliverable_content = dialog_response.deliverable.get('content', '')
                if deliverable_content:
                    print(f"  内容:\n{deliverable_content}")
            
            if dialog_response.resonance_score is not None:
                print(f"\n[共振评估]")
                print(f"  共振分数: {dialog_response.resonance_score:.2f}")
                print(f"  共振级别: {dialog_response.resonance_level or 'unknown'}")
            
            print(f"\n[元信息]")
            print(f"  模式: {dialog_response.mode}")
            print(f"  任务ID: {dialog_response.task_id}")
            print(f"  执行时间: {dialog_response.execution_time:.3f}秒")
            
            if dialog_response.thinking_progress:
                print(f"\n[思考过程]")
                for i, step in enumerate(dialog_response.thinking_progress, 1):
                    print(f"  {i}. {step}")
            
        except KeyboardInterrupt:
            print("\n再见！")
            break
        except Exception as e:
            print(f"\n[错误] 处理异常: {e}")
            import traceback
            traceback.print_exc()


def run_memory_management(distributed_memory):
    """记忆管理系统"""
    print("\n" + "="*70)
    print("[记忆管理系统] SQLite分布式记忆")
    print("="*70)
    
    if not distributed_memory:
        print("\n[错误] 记忆系统未启用")
        return
    
    while True:
        print("\n请选择操作:")
        print("  1. 查看记忆统计")
        print("  2. 检索上下文")
        print("  3. 检索主轴话题")
        print("  4. 查看伙伴画像")
        print("  5. 自我评估")
        print("  0. 返回")
        
        choice = input("\n选择 (0-5): ").strip()
        
        if choice == "0":
            break
        
        elif choice == "1":
            stats = distributed_memory.get_memory_stats()
            print("\n[记忆统计]")
            print(f"  上下文记忆: {stats.get('context_count', 0)}条")
            print(f"  主轴话题: {stats.get('spindle_count', 0)}个")
            print(f"  偏好记录: {stats.get('preference_count', 0)}条")
        
        elif choice == "2":
            query = input("\n输入检索关键词: ").strip()
            if query:
                results = distributed_memory.recall_context(query, limit=5)
                print(f"\n找到 {len(results)} 条相关上下文:")
                for i, r in enumerate(results, 1):
                    print(f"\n{i}. 话题: {r.get('topic', 'unknown')}")
                    print(f"   内容: {r.get('content', '')[:50]}...")
        
        elif choice == "3":
            query = input("\n输入话题关键词: ").strip()
            if query:
                result = distributed_memory.recall_spindle(query)
                if result:
                    print(f"\n[主轴话题: {result.get('topic', 'unknown')}]")
                    print(f"  要点数量: {len(result.get('key_points', []))}")
                    print(f"  访问次数: {result.get('access_count', 0)}")
                else:
                    print("\n未找到相关主轴话题")
        
        elif choice == "4":
            partner_id = input("\n输入伙伴ID (默认: default_partner): ").strip() or "default_partner"
            profile = distributed_memory.get_partner_profile(partner_id)
            if profile:
                print(f"\n[伙伴画像: {partner_id}]")
                print(f"  基础信息: {profile.get('basic_info', {})}")
                print(f"  兴趣: {profile.get('interests', [])}")
            else:
                print("\n未找到伙伴画像")
        
        elif choice == "5":
            thinking_steps = [{'thought': f'思考{i}'} for i in range(5)]
            result = distributed_memory.assess_thinking_pattern(thinking_steps)
            print("\n[思维模式评估]")
            print(f"  模式类型: {result.get('pattern_type', 'unknown')}")
            
            memory_result = distributed_memory.assess_memory_chain()
            print(f"\n[记忆链评估]")
            print(f"  综合评分: {memory_result.get('overall_score', 0):.2f}")


def run_capability_management():
    """能力赋能模型管理"""
    print("\n" + "="*70)
    print("[能力赋能模型] 能力模型管理与测试")
    print("="*70)
    
    try:
        # 首先尝试从 core_dev 导入（开发版）
        from elr_sellm.core_dev.capability_manager import get_global_capability_manager
        capability_manager = get_global_capability_manager()
    except ImportError:
        try:
            # 如果开发版不存在，回退到 core（稳定版）
            from elr_sellm.core.capability_manager import get_global_capability_manager
            capability_manager = get_global_capability_manager()
            print("[信息] 使用稳定版能力管理器")
        except ImportError as e:
            print(f"\n[错误] 无法导入能力管理器: {e}")
            print("[信息] 能力管理功能暂不可用，请选择其他模式")
            return
    
    while True:
        print("\n请选择操作:")
        print("  1. 列出装载的能力模型（包括资源需求）")
        print("  2. 装载预配置能力模型")
        print("  3. 从路径/URL装载模型（支持Qwen2等LLM）")
        print("  4. 测试能力模型")
        print("  5. 卸载能力模型")
        print("  6. 查看模型池状态")
        print("  0. 返回")
        
        choice = input("\n选择 (0-6): ").strip()
        
        if choice == "0":
            break
        
        elif choice == "1":
            models = capability_manager.list_models()
            print("\n[已注册能力模型列表]")
            print("-" * 70)
            print(f"{'ID':<20} {'名称':<15} {'状态':<10} {'CPU':<8} {'内存':<8} {'GPU':<10}")
            print("-" * 70)
            for model in models:
                status = {
                    'loaded': '[OK] 已装载',
                    'unloaded': '[WAIT] 未装载',
                    'loading': '[...] 装载中',
                    'error': '[FAIL] 错误'
                }.get(model['status'], model['status'])
                
                resources = model['resource_requirements']
                print(f"{model['model_id']:<20} {model['name']:<15} {status:<10} "
                      f"{resources.get('cpu', '-'):<8} {resources.get('memory', '-'):<8} {resources.get('gpu', '-'):<10}")
            print("-" * 70)
            print(f"共 {len(models)} 个能力模型")
            
            # 显示模型池状态
            print("\n[模型池状态]")
            print(f"  已加载到内存的模型: {len(capability_manager.model_pool)} 个")
            for model_id, info in capability_manager.model_pool.items():
                status = "模拟模式" if info.get('simulated', False) else "真实加载"
                print(f"    - {model_id}: {status}")
        
        elif choice == "2":
            models = capability_manager.list_models()
            unloaded_models = [m for m in models if m['status'] != 'loaded']
            
            if not unloaded_models:
                print("\n[信息] 所有模型均已装载")
                continue
            
            print("\n[选择要装载的模型]:")
            for i, model in enumerate(unloaded_models, 1):
                print(f"  {i}. {model['name']} ({model['model_id']})")
            
            try:
                model_idx = int(input("\n输入模型序号: ").strip()) - 1
                if 0 <= model_idx < len(unloaded_models):
                    model_id = unloaded_models[model_idx]['model_id']
                    success = capability_manager.load_model(model_id)
                    if success:
                        print(f"\n[成功] 模型 {unloaded_models[model_idx]['name']} 装载成功")
                    else:
                        print(f"\n[失败] 模型装载失败")
                else:
                    print("\n[错误] 无效序号")
            except ValueError:
                print("\n[错误] 请输入有效的数字")
        
        elif choice == "3":
            print("\n[从路径/URL装载模型]")
            print("-" * 50)
            print("支持:")
            print("  - 本地路径: " + LOCAL_MODEL_PATH)
            print("  - HTTP/HTTPS URL")
            print("-" * 50)
            
            # 显示预配置的LLM模型路径
            llm_models = capability_manager.get_preconfigured_models()
            llm_models = [m for m in llm_models if m.get('model_type') == 'LLM']
            
            print("\n预配置的LLM模型:")
            for i, model in enumerate(llm_models, 1):
                exists = "[OK]" if model['default_path'] and os.path.exists(model['default_path']) else "[NO]"
                print(f"  [{i}] {model['name']}")
                print(f"     路径: {model['default_path']}")
                print(f"     存在: {exists}")
            
            # 询问用户选择
            print("\n请选择：")
            print("  1. 使用预配置路径")
            print("  2. 手动输入路径/URL")
            
            sub_choice = input("\n选择 (1-2): ").strip()
            
            model_path = None
            
            if sub_choice == "1":
                try:
                    idx = int(input("\n输入预配置模型序号: ").strip()) - 1
                    if 0 <= idx < len(llm_models):
                        model_path = llm_models[idx]['default_path']
                        print(f"\n将使用路径: {model_path}")
                    else:
                        print("\n[错误] 无效序号")
                        continue
                except ValueError:
                    print("\n[错误] 请输入有效的数字")
                    continue
            elif sub_choice == "2":
                model_path = input("\n输入模型路径或URL: ").strip()
                if not model_path:
                    print("\n[错误] 路径不能为空")
                    continue
            else:
                print("\n[错误] 无效选择")
                continue
            
            # 装载模型
            print(f"\n[能力管理器] 正在装载模型: {model_path}")
            print("=" * 70)
            
            success = capability_manager.load_model_from_path(model_path)
            
            if success:
                print("\n[成功] 模型装载成功！")
                print("  - 模型已加载到内存")
                
                # 将模型设置到左右脑
                model_name = os.path.basename(model_path)
                model_id = model_name.lower().replace('-', '_').replace('.', '_')
                
                from elr_sellm.core_dev.left_brain import get_left_brain
                from elr_sellm.core_dev.right_brain import get_right_brain
                from elr_sellm.core_dev.async_dialog_processor import get_global_async_processor
                
                left_brain = get_left_brain()
                right_brain = get_right_brain()
                async_processor = get_global_async_processor()
                
                if left_brain:
                    left_brain.set_llm_model(model_id)
                    print("  - 已注入到左脑")
                
                if right_brain:
                    right_brain.set_llm_model(model_id)
                    print("  - 已注入到右脑")
                
                # 设置异步处理器的对话处理器模型
                if async_processor and async_processor.dialogue_processor:
                    async_processor.dialogue_processor.set_llm_model(model_id)
                    print("  - 已设置异步处理器模型")
                
                print("  - 可用于语义理解和深度推理")
            else:
                print("\n[失败] 模型装载失败")
        
        elif choice == "4":
            models = capability_manager.list_models()
            
            print("\n[选择要测试的模型]:")
            for i, model in enumerate(models, 1):
                status = "[OK]" if model['status'] == 'loaded' else "[NO]"
                print(f"  {i}. {model['name']} ({model['model_id']}) [{status}]")
            
            try:
                model_idx = int(input("\n输入模型序号: ").strip()) - 1
                if 0 <= model_idx < len(models):
                    model_id = models[model_idx]['model_id']
                    result = capability_manager.test_model(model_id)
                    
                    print("\n" + "-" * 50)
                    if result['success']:
                        print(f"[测试结果] {result['model_name']}")
                        print(f"  测试名称: {result['test_results'].get('test_name', '未知')}")
                        print(f"  输入: {result['test_results'].get('input', '')}")
                        print(f"  期望输出: {result['test_results'].get('expected_output', '')}")
                        print(f"  实际输出: {result['test_results'].get('actual_output', '')}")
                        print(f"  性能: {result['test_results'].get('performance_ms', 0)}ms")
                        print(f"  质量评分: {result['test_results'].get('quality_score', 0):.2f}")
                        print(f"  使用次数: {result['usage_count']}")
                    else:
                        print(f"[测试失败] {result.get('error', '未知错误')}")
                    print("-" * 50)
                else:
                    print("\n[错误] 无效序号")
            except ValueError:
                print("\n[错误] 请输入有效的数字")
        
        elif choice == "5":
            models = capability_manager.list_models()
            loaded_models = [m for m in models if m['status'] == 'loaded']
            
            if not loaded_models:
                print("\n[信息] 没有已装载的模型")
                continue
            
            print("\n[选择要卸载的模型]:")
            for i, model in enumerate(loaded_models, 1):
                print(f"  {i}. {model['name']} ({model['model_id']})")
            
            try:
                model_idx = int(input("\n输入模型序号: ").strip()) - 1
                if 0 <= model_idx < len(loaded_models):
                    model_id = loaded_models[model_idx]['model_id']
                    success = capability_manager.unload_model(model_id)
                    if success:
                        print(f"\n[成功] 模型 {loaded_models[model_idx]['name']} 卸载成功")
                    else:
                        print(f"\n[失败] 模型卸载失败")
                else:
                    print("\n[错误] 无效序号")
            except ValueError:
                print("\n[错误] 请输入有效的数字")
        
        elif choice == "6":
            print("\n[模型池状态详情]")
            print("=" * 70)
            
            if not capability_manager.model_pool:
                print("  模型池为空")
                print("\n[建议] 使用选项3从路径装载Qwen2-0.5B模型")
            else:
                for model_id, info in capability_manager.model_pool.items():
                    print(f"\n模型: {model_id}")
                    print(f"  路径: {info.get('path', '未知')}")
                    print(f"  类型: {info.get('type', '未知')}")
                    print(f"  设备: {info.get('device', '未知')}")
                    print(f"  状态: {'模拟模式' if info.get('simulated', False) else '真实加载'}")
                    print(f"  加载时间: {info.get('timestamp', 0)}")
                    
                    if 'model' in info and not info.get('simulated', False):
                        print(f"  模型实例: 已加载")
                        print(f"  Tokenizer: 已加载")
            
            print("\n[左右脑模型状态]")
            try:
                from elr_sellm.core_dev.left_brain import get_left_brain
                from elr_sellm.core_dev.right_brain import get_right_brain
                
                left_brain = get_left_brain()
                right_brain = get_right_brain()
                
                print(f"  左脑LLM模型: {left_brain.llm_model or '未设置'}")
                print(f"  右脑LLM模型: {right_brain.llm_model or '未设置'}")
                
                if left_brain.llm_model and right_brain.llm_model:
                    print("\n[成功] 左右脑已配置LLM模型，可以正常使用！")
                else:
                    print("\n[警告] 左右脑未配置LLM模型，请先装载模型")
            except Exception as e:
                print(f"  检查失败: {e}")
        
        else:
            print("\n[错误] 无效选择，请重新输入")


def main():
    """主菜单"""
    print_banner()
    
    # 系统初始化
    dialogue_orchestrator = None
    try:
        left_brain, right_brain, distributed_memory, dialogue_orchestrator = initialize_system()
    except Exception as e:
        print(f"\n[错误] 系统启动失败: {e}")
        import traceback
        traceback.print_exc()
        return
    
    menu = """
╔══════════════════════════════════════════════════════════════════════╗
║                    ELR-SELLM 碳硅协同智能系统 - 主菜单               ║
╠══════════════════════════════════════════════════════════════════════╣
║                                                                      ║
║  [1] 对话编排器模式        - 四种模式智能切换（推荐）                ║
║  [2] 左右脑协同模式        - 语义理解 + 深度推理（按规范优化）       ║
║  [3] 记忆管理系统          - SQLite分布式记忆管理                    ║
║  [4] 能力赋能模型          - 能力模型管理与测试                      ║
║                                                                      ║
║  [0] 退出                                                            ║
║                                                                      ║
╠══════════════════════════════════════════════════════════════════════╣
║  说明:                                                               ║
║    模式1: 对话编排器 - 四种模式（伙伴/工作/学习/共振）智能切换       ║
║    模式2: 左右脑协同 - 左脑语义理解 + 右脑深度推理                   ║
║    模式3: 记忆管理   - SQLite持久化、主轴记忆、伙伴画像              ║
║    模式4: 能力赋能   - 列出/装载/测试能力模型                        ║
║                                                                      ║
╚══════════════════════════════════════════════════════════════════════╝

请输入选择 (0-4): """
    
    while True:
        try:
            choice = input(menu).strip()
            
            if choice == "0":
                print("\n再见！感谢使用 ELR-SELLM 碳硅协同智能系统！")
                break
            
            elif choice == "1":
                run_dialogue_orchestrator_mode(dialogue_orchestrator, left_brain, right_brain, distributed_memory)
            
            elif choice == "2":
                run_left_right_brain_mode(left_brain, right_brain, distributed_memory)
            
            elif choice == "3":
                run_memory_management(distributed_memory)
            
            elif choice == "4":
                run_capability_management()
            
            else:
                print("\n无效选择，请重新输入")
        
        except KeyboardInterrupt:
            print("\n\n再见！")
            break


if __name__ == "__main__":
    main()

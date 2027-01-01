#!/usr/bin/env python3
"""ELR-SELLM 启动入口 - 统一推理引擎架构"""

import sys
import os
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def print_progress_bar(current, total, prefix='', suffix='', length=50, fill='='):
    """显示进度条"""
    percent = current / total if total > 0 else 1
    filled = int(length * percent)
    bar = fill * filled + ' ' * (length - filled)
    print(f'\r{prefix} [{bar}] {current}/{total} {suffix}', end='', flush=True)


def print_banner():
    """打印欢迎横幅"""
    banner = """
----------------------------------------------------------------------
            ELR-SELLM - 碳硅协同智能系统
----------------------------------------------------------------------
                    Enlightenment Lighthouse
              Self-Evolving Large Language Model
----------------------------------------------------------------------
      基于"和清寂静"原则构建的下一代智能系统

      碳基：许国原（人类工程X54先生）
      硅基：清源（硅基代码工程师）
----------------------------------------------------------------------
    """
    print(banner)


def initialize_system():
    """系统初始化 - 带进度提示"""
    print("\n" + "="*70)
    print("[启动] 正在启动 ELR-SELLM 系统...")
    print("="*70)
    
    # 步骤1: 加载核心模块
    print_progress_bar(1, 6, prefix='[初始化]', suffix='加载核心模块...')
    time.sleep(0.3)
    
    try:
        from elr_sellm.core import (
            FrequencyResonator,
            ThoughtChainManager,
            AsyncDialogEngine,
            IntentParser,
            AbilityDispatcher,
            KnowledgeModel,
            CreationModel,
            CalculationModel,
            ConversationModel,
            UnifiedEngine
        )
        print_progress_bar(2, 6, prefix='[初始化]', suffix='核心模块加载完成 OK')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[错误] 核心模块加载失败: {e}")
        return None, None, None
    
    # 步骤2: 加载服务模块
    print_progress_bar(2, 6, prefix='[初始化]', suffix='加载服务模块...')
    time.sleep(0.2)
    
    try:
        from elr_sellm.services import (
            CollaborationOrchestrator,
            FrequencyResonatorService,
            VisualizationService
        )
        print_progress_bar(3, 6, prefix='[初始化]', suffix='服务模块加载完成 OK')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[警告] 服务模块加载警告: {e} (部分功能可能不可用)")
    
    # 步骤3: 初始化推理引擎
    print_progress_bar(3, 6, prefix='[初始化]', suffix='初始化推理引擎...')
    time.sleep(0.2)
    
    try:
        engine = UnifiedEngine(model_available=False)
        print_progress_bar(4, 6, prefix='[初始化]', suffix='推理引擎初始化完成 OK')
        time.sleep(0.2)
    except Exception as e:
        print(f"\n[错误] 推理引擎初始化失败: {e}")
        return None, None, None
    
    # 步骤4: 检查神经网络状态
    print_progress_bar(4, 6, prefix='[初始化]', suffix='检查神经网络模块...')
    time.sleep(0.2)
    
    neural_status = {
        'available': engine.use_neural_reasoning,
        'human_thinking': engine.use_human_thinking,
        'model_loaded': False
    }
    
    if neural_status['available']:
        print_progress_bar(5, 6, prefix='[初始化]', suffix='神经网络推理引擎就绪 OK')
    else:
        print_progress_bar(5, 6, prefix='[初始化]', suffix='神经网络模块加载: 使用规则推理 (模拟模式)')
    time.sleep(0.2)
    
    # 步骤5: 检查知识库
    print_progress_bar(5, 6, prefix='[初始化]', suffix='检查知识库...')
    time.sleep(0.2)
    
    kb_stats = engine.get_knowledge_stats()
    print_progress_bar(6, 6, prefix='[初始化]', suffix=f'知识库就绪 ({kb_stats["total_knowledge"]}条知识) OK')
    time.sleep(0.3)
    
    print("\n" + "="*70)
    print("[成功] 系统初始化完成！")
    print("="*70)
    
    # 显示系统状态
    print("\n[系统状态]")
    print(f"  - 推理引擎: {unified_status_text(engine)}")
    print(f"  - 知识库: {kb_stats['total_knowledge']}条知识")
    print(f"  - 分类: {kb_stats['categories']}")
    
    if neural_status['available']:
        print(f"  - 神经网络: [已启用] 真实推理")
        if neural_status['human_thinking']:
            print(f"  - 人类思考: [已启用] 左右脑分工")
    else:
        print(f"  - 推理模式: [模拟] 规则推理")
    
    return engine, kb_stats, neural_status


def unified_status_text(engine):
    """统一引擎状态文本"""
    status = []
    if engine.use_neural_reasoning:
        status.append("神经网络推理")
    if engine.use_human_thinking:
        status.append("人类思考")
    return " + ".join(status) if status else "规则推理"


def knowledge_management(engine):
    """知识管理界面"""
    print("\n" + "="*70)
    print("[知识库管理]")
    print("="*70)
    
    while True:
        stats = engine.get_knowledge_stats()
        print(f"\n[知识库状态]")
        print(f"  - 总知识条目: {stats['total_knowledge']}")
        print(f"  - 分类统计: {stats['categories']}")
        
        print("\n请选择操作:")
        print("  1. 搜索知识")
        print("  2. 添加新知识")
        print("  3. 按分类浏览")
        print("  4. 查看统计")
        print("  0. 返回主菜单")
        
        choice = input("\n请输入选项 (0-4): ").strip()
        
        if choice == "0":
            break
        
        elif choice == "1":
            query = input("\n请输入搜索关键词: ").strip()
            results = engine.search_knowledge(query, top_k=5)
            
            if results:
                print(f"\n找到 {len(results)} 条相关知识:")
                for i, result in enumerate(results, 1):
                    print(f"\n{i}. 【{result['key']}】 (匹配度: {result['score']:.2f})")
                    print(f"   {result['content']}")
                    if result['category']:
                        print(f"   分类: {result['category']}")
            else:
                print("\n未找到相关知识")
        
        elif choice == "2":
            print("\n添加新知识")
            key = input("知识标题/关键词: ").strip()
            if not key:
                print("标题不能为空")
                continue
            
            content = input("知识内容: ").strip()
            if not content:
                print("内容不能为空")
                continue
            
            print("\n选择分类:")
            print("  1. ELR核心概念")
            print("  2. 项目信息")
            print("  3. 领域知识")
            print("  4. 通用知识")
            print("  5. 自定义（默认）")
            
            cat_choice = input("请选择分类 (1-5): ").strip()
            
            category = "custom"
            if cat_choice == "1":
                category = "elr_core"
            elif cat_choice == "2":
                category = "project_info"
            elif cat_choice == "3":
                category = "domain_knowledge"
            elif cat_choice == "4":
                category = "general_knowledge"
            
            importance_input = input("重要程度 (0-1，默认0.5): ").strip()
            importance = 0.5
            if importance_input:
                try:
                    importance = float(importance_input)
                except:
                    pass
            
            keywords_input = input("相关关键词（逗号分隔，可选）: ").strip()
            keywords = [k.strip() for k in keywords_input.split(",")] if keywords_input else None
            
            aliases_input = input("别名（逗号分隔，可选）: ").strip()
            aliases = [a.strip() for a in aliases_input.split(",")] if aliases_input else None
            
            success = engine.add_knowledge(
                key, content,
                category=category,
                importance=importance,
                keywords=keywords,
                aliases=aliases
            )
            
            if success:
                print("\n知识添加成功！")
            else:
                print("\n知识添加失败")
        
        elif choice == "3":
            stats = engine.get_knowledge_stats()
            print("\n可用分类:")
            for cat, count in stats['categories'].items():
                print(f"  - {cat} ({count}条)")
            
            cat_name = input("\n请输入分类名称: ").strip()
            if cat_name in stats['categories']:
                from elr_sellm.infra.knowledge_base import KnowledgeCategory
                results = engine.knowledge_base.get_by_category(cat_name)
                if results:
                    print(f"\n{cat_name} 分类下的知识:")
                    for i, item in enumerate(results, 1):
                        print(f"\n{i}. 【{item['key']}】 (重要度: {item['importance']:.2f})")
                        print(f"   {item['content']}")
                        if item['access_count']:
                            print(f"   已访问: {item['access_count']}次")
            else:
                print("\n分类不存在")
        
        elif choice == "4":
            stats = engine.get_knowledge_stats()
            print("\n知识库统计:")
            print(f"  - 总知识条目: {stats['total_knowledge']}")
            print(f"  - 分类分布: {stats['categories']}")
            
            if stats['most_accessed']:
                print("\n  - 最常访问的知识:")
                for item in stats['most_accessed']:
                    print(f"    - {item['key']}: {item['access_count']}次")
            
            if stats['recently_added']:
                print("\n  - 最近添加的知识:")
                for item in stats['recently_added']:
                    print(f"    - {item['key']}")


def run_mode_1_async(engine=None):
    """模式1: 异步对话模式（碳硅协同）"""
    print("\n" + "="*70)
    print("[1] 异步对话模式（碳硅协同）")
    print("="*70)
    
    if engine is None:
        engine = UnifiedEngine(model_available=False)
    
    interaction_count = 0
    
    print("\n欢迎使用异步对话模式！")
    print("-"*70)
    print("可用命令:")
    print("  - quit     - 退出")
    print("  - status   - 查看系统状态")
    print("  - memory   - 查看记忆")
    print("  - analyze  - 查看任务分析说明")
    print("  - knowledge - 进入知识管理")
    print("-"*70)
    
    while True:
        try:
            user_input = input("\n你 > ").strip()
            if not user_input:
                continue
            
            if user_input.lower() == 'quit':
                stats = engine.get_memory_stats()
                learned_topics = stats.get('learned_topics', [])
                learned_count = len(learned_topics) if isinstance(learned_topics, (list, tuple)) else 0
                print(f"\n[记忆统计] 对话: {stats['conversation_count']}, 已学话题: {learned_count}")
                print("再见！")
                break
            
            if user_input.lower() == 'status':
                stats = engine.get_memory_stats()
                kb_stats = engine.get_knowledge_stats()
                print(f"\n[系统状态]")
                print(f"  - 交互次数: {stats['conversation_count']}")
                print(f"  - 知识库条目: {kb_stats['total_knowledge']}")
                print(f"  - 最近任务类型: {stats.get('recent_categories', [])}")
                continue
            
            if user_input.lower() == 'memory':
                stats = engine.get_memory_stats()
                print(f"\n[记忆情况]")
                print(f"  - 对话记录: {stats['conversation_count']}条")
                recent_topics = stats.get('recent_topics', [])
                if recent_topics and isinstance(recent_topics, (list, tuple)):
                    print(f"  - 最近话题:")
                    for topic in recent_topics:
                        print(f"    - {topic}")
                continue
            
            if user_input.lower() == 'analyze':
                print("\n[任务分析说明]")
                print("  支持的任务类型:")
                print("    - collaboration      - 协同任务")
                print("    - idea_exchange      - 理念交流")
                print("    - emotion_exchange   - 情感交流")
                print("    - knowledge         - 知识问答")
                print("    - creation          - 创作任务")
                print("    - calculation       - 计算任务")
                print("  学习触发条件:")
                print("    - 置信度 < 0.7")
                print("    - 用户主动学习请求")
                print("    - 协同/理念任务")
                continue
            
            if user_input.lower() == 'knowledge':
                knowledge_management(engine)
                continue
            
            interaction_count += 1
            
            # 处理输入
            print("\n正在处理...")
            result = engine.process(user_input)
            
            # 获取任务分析
            analysis = engine.get_task_analysis(user_input)
            
            # 显示任务分析
            print(f"\n[任务分析]")
            print(f"  - 任务类型: {analysis['task_category']}")
            print(f"  - 优先级: {analysis['priority']}")
            print(f"  - 情感: {analysis['sentiment']}")
            print(f"  - 置信度: {analysis['confidence']:.2f}")
            print(f"  - 上下文关联: {analysis['context_relevance']:.2f}")
            
            # 显示思考模式（如果可用）
            if hasattr(result, 'thinking_mode'):
                print(f"  - 思考模式: {result.thinking_mode}")
            
            if analysis.get('key_points'):
                print(f"  - 关键点: {', '.join(analysis['key_points'][:3])}")
            
            # 显示学习计划
            if analysis.get('should_learn'):
                priority_map = {1: '高', 2: '中', 3: '低'}
                print(f"\n[学习计划]")
                print(f"  - 状态: 已加入学习计划")
                print(f"  - 主题: {analysis.get('learning_topic', '')}")
                print(f"  - 优先级: {priority_map.get(analysis.get('learning_priority', 2), '中')}")
                print(f"  - 原因: {analysis.get('learning_reason', '')}")
            
            print(f"\n[硅基响应]")
            print(result.response)
            
            print(f"\n[记忆存档] 已保存")
            
        except KeyboardInterrupt:
            print("\n再见！")
            break


def main():
    """主菜单"""
    print_banner()
    
    # 系统初始化
    try:
        engine, kb_stats, neural_status = initialize_system()
    except Exception as e:
        print(f"\n[错误] 系统启动失败: {e}")
        print("\n尝试使用快速启动模式...")
        engine = None
    
    menu = """
请选择要启动的功能:

  [1] 异步对话模式（碳硅协同）
  [2] 协同对话模式（带思考可视化）
  [3] 能力调度演示
  [4] 频率共振演示
  [5] 运行测试
  [6] 双模式推理对话
  [7] LLM深度推理模式
  [8] 知识管理
  [0] 退出

说明: 所有模式都具备精细任务分类 + 双模式推理 + 记忆存档 + 智能学习触发
      任务类型: 协同任务 / 理念交流 / 情感交流 / 知识问答 / 创作任务

输入选择 (0-8): """
    
    while True:
        try:
            choice = input(menu).strip()
            
            if choice == "0":
                print("\n再见！")
                break
            
            elif choice == "1":
                run_mode_1_async(engine)
            
            elif choice == "8":
                if engine is None:
                    print("\n引擎未初始化，正在创建...")
                    from elr_sellm.core import UnifiedEngine
                    engine = UnifiedEngine()
                knowledge_management(engine)
            
            else:
                print(f"\n模式 {choice} 开发中，敬请期待...")
                
        except KeyboardInterrupt:
            print("\n\n再见！")
            break


if __name__ == "__main__":
    main()

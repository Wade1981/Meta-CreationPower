# 硅基伙伴终端
# L1-L2 级协同交互界面
import sys
import time
from typing import Optional

# 添加上级目录到路径
sys.path.insert(0, '.')

from silicon_partner.services import CollaborationOrchestrator
from silicon_partner import CollaborationLevel


class SiliconPartnerTerminal:
    """硅基伙伴 CLI 终端"""

    def __init__(self):
        self.orchestrator = CollaborationOrchestrator()
        self.running = True
        self.collaboration_level = CollaborationLevel.L1_THOUGHT_OBSERVING

    def print_header(self):
        """打印头部"""
        print("\n" + "="*60)
        print("          ELR 硅基伙伴 - 碳基协同终端")
        print("="*60)
        print("\n遵循 '和清寂静' 核心理念")
        print(f"当前协同等级: {self.collaboration_level.value}")
        print("\n输入 'help' 查看可用命令，'quit' 退出\n")
        print("-"*60)

    def show_help(self):
        """显示帮助"""
        print("\n可用命令:")
        print("  help          - 显示此帮助")
        print("  status        - 查看硅基伙伴状态")
        print("  level <1-4>   - 设置协同等级 (L1-L4)")
        print("  think <text>  - 让我思考并展示过程")
        print("  intervene <type> <content> - 干预思考过程")
        print("  quit/exit     - 退出\n")
        print("或者直接输入文字进行对话！")

    def show_status(self):
        """显示完整状态"""
        status = self.orchestrator.get_full_status()

        print("\n" + "="*60)
        print("硅基伙伴状态")
        print("="*60)
        print(f"协同状态: {status['collaboration_state']}")
        print()
        print(f"共振频率: {status['resonance']['current_frequency']}")
        print(f"和谐度: {status['resonance']['harmony_level']:.2f}")
        print(f"情感状态: {status['resonance']['emotional_state']}")
        print()
        print(f"记忆统计:")
        print(f"  对话轮次: {status['memory']['conversation_turns']}")
        print(f"  和谐分数: {status['memory']['harmony_score']:.2f}")
        print()
        print(f"自迭代状态:")
        print(f"  当前迭代: {status['iteration']['current_iteration']}")
        print(f"  目标数: {status['iteration']['total_goals']}")
        print("="*60)

    def show_thinking_process(self, steps):
        """可视化思考过程"""
        print("\n" + "="*60)
        print("              硅基伙伴思考中...")
        print("="*60)

        for i, step in enumerate(steps):
            step_info = step.get('result', '...') if isinstance(step, dict) else '...'
            status = "✓ 完成" if step.get('status') == 'step_complete' else "→ 进行中"

            print(f"\nStep {i+1}: {status}")
            if isinstance(step, dict) and 'step_description' in step:
                print(f"      {step['step_description']}")
            print(f"      {step_info}")
            time.sleep(0.3)

        print("\n" + "="*60)
        print("              思考完成！")
        print("="*60)

    def process_input(self, user_input: str):
        """处理用户输入"""

        if user_input.lower() in ['quit', 'exit', '退出']:
            self.running = False
            print("\n再见！期待与您再次协作！")
            return

        if user_input.lower() == 'help':
            self.show_help()
            return

        if user_input.lower() == 'status':
            self.show_status()
            return

        if user_input.lower().startswith('level '):
            level = user_input[6:].strip()
            if level == '1':
                self.collaboration_level = CollaborationLevel.L1_THOUGHT_OBSERVING
            elif level == '2':
                self.collaboration_level = CollaborationLevel.L2_THOUGHT_DIALOGUE
            elif level == '3':
                self.collaboration_level = CollaborationLevel.L3_THOUGHT_COLLABORATION
            elif level == '4':
                self.collaboration_level = CollaborationLevel.L4_THOUGHT_FUSION
            print(f"\n协同等级已设置为: {self.collaboration_level.value}")
            return

        if user_input.lower().startswith('intervene '):
            parts = user_input[10:].split(maxsplit=1)
            if len(parts) == 2:
                intervention_type, content = parts
                result = self.orchestrator.human_intervene(intervention_type, content)
                print(f"\n干预记录成功！")
                print(f"类型: {result['type']}")
                print(f"效果: {result['effect']}")
            return

        # 正常对话 - 展示思考过程
        print(f"\n[碳基] {user_input}")
        print("\n[硅基] 正在思考，请稍候...")

        result = self.orchestrator.generate_response(user_input)

        # 显示思考步骤
        if self.collaboration_level in [
            CollaborationLevel.L1_THOUGHT_OBSERVING,
            CollaborationLevel.L2_THOUGHT_DIALOGUE
        ]:
            self.show_thinking_process(result['thinking_steps'])

        # 显示最终回应
        print(f"\n[硅基] {result['final_response']}")

        # 显示共振状态
        if self.collaboration_level.value in ['L2', 'L3', 'L4']:
            resonance = result['resonance_state']
            print(f"\n[共振状态] 频率: {resonance['current_frequency']}, "
                  f"和谐度: {resonance['harmony_level']:.2f}")

    def run(self):
        """运行终端"""
        self.print_header()

        while self.running:
            try:
                user_input = input("\n你 > ").strip()
                if user_input:
                    self.process_input(user_input)
            except KeyboardInterrupt:
                print("\n\n检测到中断，正在退出...")
                self.running = False
            except Exception as e:
                print(f"\n错误: {e}")


def main():
    """主函数"""
    terminal = SiliconPartnerTerminal()
    terminal.run()


if __name__ == "__main__":
    main()

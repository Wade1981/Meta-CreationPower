# 异步对话终端
# 碳基无需等待硅基回应，可以继续输入
import sys
import time
import threading
from typing import List, Dict, Any

sys.path.insert(0, '.')

from silicon_partner.core.async_thinking_engine import ResponseScheduler


class AsyncChatTerminal:
    """异步对话终端 - 支持碳基持续输入，硅基后台思考"""

    def __init__(self):
        self.scheduler = ResponseScheduler()
        self.running = True
        self.input_buffer = []
        self.response_thread = None
        self.lock = threading.Lock()

    def print_header(self):
        print("\n" + "="*60)
        print("        ELR 硅基伙伴 - 异步对话模式")
        print("="*60)
        print("\n【异步对话模式】")
        print("  ✓ 你可以继续输入，不需要等待回应")
        print("  ✓ 我会在后台思考，完成后自动回复")
        print("  ✓ 紧急问题会优先处理")
        print("\n输入 'quit' 退出，'status' 查看状态")
        print("-"*60)

    def response_monitor(self):
        """响应监控线程 - 持续检查是否有新响应"""
        while self.running:
            try:
                time.sleep(0.5)

                if self.scheduler.has_new_response():
                    response = self.scheduler.get_next_response()
                    if response:
                        with self.lock:
                            print(f"\n[硅基] {response['result']}")
                            print("\n你 > ", end='', flush=True)

            except Exception as e:
                print(f"\n[系统] 监控错误: {e}")

    def process_command(self, user_input: str):
        """处理特殊命令"""
        user_input = user_input.strip().lower()

        if user_input in ['quit', 'exit', '退出']:
            self.running = False
            print("\n[系统] 再见！期待下次协作！")
            return True

        if user_input == 'status':
            self.show_status()
            return True

        if user_input == 'help':
            self.show_help()
            return True

        return False

    def show_status(self):
        """显示当前状态"""
        print("\n" + "="*60)
        print("系统状态")
        print("="*60)
        print(f"任务队列: {self.scheduler.thinking_engine.task_queue.qsize()} 个待处理")
        print(f"已完成响应: {len(self.scheduler.get_all_responses())} 个")
        print(f"忙碌中: {'是' if self.scheduler.is_busy() else '否'}")
        print("="*60)

    def show_help(self):
        """显示帮助"""
        print("\n可用命令:")
        print("  quit/exit    - 退出")
        print("  status       - 查看系统状态")
        print("  help         - 显示帮助")
        print("\n其他任何内容都会作为对话输入")
        print("注意：你可以连续输入，不需要等待回应！")

    def run(self):
        """运行异步对话终端"""
        self.print_header()

        # 启动响应监控线程
        self.response_thread = threading.Thread(target=self.response_monitor, daemon=True)
        self.response_thread.start()

        print("\n开始对话（异步模式）:\n")

        try:
            while self.running:
                try:
                    user_input = input("你 > ")

                    if not user_input.strip():
                        continue

                    # 处理命令
                    if self.process_command(user_input):
                        continue

                    # 提交思考任务（立即返回）
                    result = self.scheduler.process_input(user_input)

                    print(f"\n[系统] 已收到！优先级: {result['priority']}")
                    print("你 > ", end='', flush=True)

                except KeyboardInterrupt:
                    print("\n\n[系统] 检测到中断，正在退出...")
                    self.running = False
                except EOFError:
                    print("\n[系统] 输入结束")
                    self.running = False

        finally:
            self.scheduler.thinking_engine.stop()


def main():
    terminal = AsyncChatTerminal()
    terminal.run()


if __name__ == "__main__":
    main()

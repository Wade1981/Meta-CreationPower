
"""
ELR-SELLM 碳硅协同智能系统 - 测试脚本
测试：左右脑独立线程 + 对位法协同
"""
import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from elr_sellm.core.carbon_silicon_controller import CarbonSiliconController


def run_test():
    """运行碳硅协同测试"""
    print("=" * 70)
    print("ELR-SELLM 碳硅协同智能系统")
    print("=" * 70)
    print()

    # 初始化控制器
    print("[初始化] 正在启动碳硅协同控制器...")
    controller = CarbonSiliconController()
    controller.start()
    time.sleep(0.5)

    print("\n" + "=" * 70)
    print("碳硅协同对位法 - 测试对话")
    print("=" * 70)

    try:
        while True:
            user_input = input("\n你 > ").strip()

            if not user_input:
                continue

            if user_input.lower() in ['quit', 'exit', '退出']:
                print("\n[系统] 正在停止...")
                break

            # 处理查询
            result = controller.process_query(user_input)

            # 显示思考过程（如果有）
            if result['deep_delivery']:
                controller.display_thinking_process(result['deep_delivery'])

            # 显示最终结果
            controller.display_final_result(result)

    except KeyboardInterrupt:
        print("\n[系统] 用户中断")
    finally:
        controller.stop()
        print("[系统] 已停止")


if __name__ == "__main__":
    run_test()


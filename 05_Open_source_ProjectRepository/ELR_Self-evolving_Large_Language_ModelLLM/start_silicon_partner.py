#! /usr/bin/env python3
# ELR 硅基伙伴启动入口
# 基于碳硅协同理念的深度思考推理智能系统

import sys
import os

# 确保能找到模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from silicon_partner.apps import SiliconPartnerTerminal


def print_banner():
    banner = """
╔═══════════════════════════════════════════════════════════════════╗
║                                                                   ║
║         ███████╗██╗     ██████╗      ███████╗██╗   ██╗███████╗         ║
║         ██╔════╝██║     ██╔══██╗     ██╔════╝╚██╗ ██╔╝██╔════╝         ║
║         █████╗  ██║     ██████╔╝     ███████╗ ╚████╔╝ █████╗           ║
║         ██╔══╝  ██║     ██╔══██╗     ╚════██║  ╚██╔╝  ██╔══╝           ║
║         ███████╗███████╗██║  ██║     ███████║   ██║   ███████╗         ║
║         ╚══════╝╚══════╝╚═╝  ╚═╝     ╚══════╝   ╚═╝   ╚══════╝         ║
║                                                                   ║
║             硅基伙伴 - 碳基协同智能系统 (Silicon Partner)               ║
║                                                                   ║
║              基于"和清寂静" 核心理念                                         ║
║                                                                   ║
║              ● 和 - 碳硅协同，优势互补                               ║
║              ● 清 - 透明决策，清晰沟通                               ║
║              ● 寂 - 恪守边界，深度思考                               ║
║              ● 静 - 冷静应对，持续优化                               ║
║                                                                   ║
╚═══════════════════════════════════════════════════════════════════╝
    """
    print(banner)


def print_intro():
    intro = """
快速开始指南：

1. 直接与我对话 - 我会展示我的深度思考过程
2. 输入 help - 查看所有可用命令
3. 输入 status - 查看我的完整状态
4. 输入 level <1-4> - 设置协同等级

协同等级说明：
  L1 - 思维跟随 - 观察我的思考过程
  L2 - 思维对话 - 可提问和打断
  L3 - 思维协作 - 我们交替推理
  L4 - 思维融合 - 同频共振
"""
    print(intro)


def main():
    print_banner()
    print_intro()

    try:
        terminal = SiliconPartnerTerminal()
        terminal.run()
    except KeyboardInterrupt:
        print("\n\n再见！期待与您再次协作！")
    except Exception as e:
        print(f"\n发生错误: {e}")
        print("请检查你的代码是否有问题")


if __name__ == "__main__":
    main()

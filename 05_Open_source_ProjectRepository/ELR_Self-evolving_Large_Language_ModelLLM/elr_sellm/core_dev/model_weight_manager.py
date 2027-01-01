#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模型权重管理器 - 支持训练过程中的权重保存与加载
"""

import os
import json
from typing import Dict, Any, Optional
from datetime import datetime

try:
    import torch
    TORCH_AVAILABLE = True
except (ImportError, OSError) as e:
    torch = None
    TORCH_AVAILABLE = False
    print(f"[权重管理器] torch不可用: {e}")


class ModelWeightManager:
    """模型权重管理器"""

    def __init__(self, model_name: str = "elr_model"):
        self.model_name = model_name
        self.weight_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'weights'
        )
        self.ensure_weight_dir()

    def ensure_weight_dir(self):
        """确保权重目录存在"""
        if not os.path.exists(self.weight_dir):
            os.makedirs(self.weight_dir)
            print(f"[权重管理器] 创建权重目录: {self.weight_dir}")

    def save_weights(self, model: torch.nn.Module, epoch: int,
                     loss: float = 0.0, is_best: bool = False):
        """保存模型权重

        Args:
            model: PyTorch模型
            epoch: 当前训练轮次
            loss: 当前损失值
            is_best: 是否是最佳模型
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{self.model_name}_epoch{epoch}_{timestamp}.pth"
        filepath = os.path.join(self.weight_dir, filename)

        torch.save({
            'epoch': epoch,
            'model_state_dict': model.state_dict(),
            'loss': loss,
            'timestamp': timestamp,
            'model_name': self.model_name
        }, filepath)

        print(f"[权重管理器] 保存权重: {filepath}")

        if is_best:
            best_path = os.path.join(self.weight_dir, f"{self.model_name}_best.pth")
            if os.path.exists(best_path):
                os.remove(best_path)

            torch.save({
                'epoch': epoch,
                'model_state_dict': model.state_dict(),
                'loss': loss,
                'timestamp': timestamp,
                'model_name': self.model_name,
                'is_best': True
            }, best_path)
            print(f"[权重管理器] 保存最佳模型: {best_path}")

    def load_weights(self, model: torch.nn.Module, epoch: int = None,
                     use_best: bool = False) -> bool:
        """加载模型权重

        Args:
            model: PyTorch模型
            epoch: 要加载的轮次（None表示最新）
            use_best: 是否加载最佳模型

        Returns:
            是否加载成功
        """
        if use_best:
            filepath = os.path.join(self.weight_dir, f"{self.model_name}_best.pth")
        elif epoch is not None:
            files = self.list_weight_files()
            for f in files:
                if f"_epoch{epoch}_" in f:
                    filepath = os.path.join(self.weight_dir, f)
                    break
            else:
                print(f"[权重管理器] 未找到epoch {epoch}的权重文件")
                return False
        else:
            files = self.list_weight_files()
            if not files:
                print("[权重管理器] 未找到权重文件")
                return False
            filepath = os.path.join(self.weight_dir, files[-1])

        if not os.path.exists(filepath):
            print(f"[权重管理器] 文件不存在: {filepath}")
            return False

        try:
            checkpoint = torch.load(filepath, map_location='cpu')
            model.load_state_dict(checkpoint['model_state_dict'])

            print(f"[权重管理器] 成功加载权重: {filepath}")
            print(f"  - Epoch: {checkpoint.get('epoch', '未知')}")
            print(f"  - Loss: {checkpoint.get('loss', '未知')}")
            print(f"  - 时间: {checkpoint.get('timestamp', '未知')}")

            return True
        except Exception as e:
            print(f"[权重管理器] 加载失败: {e}")
            return False

    def list_weight_files(self) -> list:
        """列出所有权重文件"""
        files = []
        for f in os.listdir(self.weight_dir):
            if f.startswith(self.model_name) and f.endswith('.pth') and '_best' not in f:
                files.append(f)
        files.sort()
        return files

    def get_checkpoint_info(self, filepath: str) -> Optional[Dict[str, Any]]:
        """获取检查点信息"""
        if not os.path.exists(filepath):
            return None

        try:
            checkpoint = torch.load(filepath, map_location='cpu')
            return {
                'epoch': checkpoint.get('epoch'),
                'loss': checkpoint.get('loss'),
                'timestamp': checkpoint.get('timestamp'),
                'model_name': checkpoint.get('model_name'),
                'is_best': checkpoint.get('is_best', False)
            }
        except Exception as e:
            print(f"[权重管理器] 读取检查点失败: {e}")
            return None


_global_weight_manager = None


def get_weight_manager(model_name: str = "elr_model") -> ModelWeightManager:
    """获取全局权重管理器实例"""
    global _global_weight_manager
    if _global_weight_manager is None:
        _global_weight_manager = ModelWeightManager(model_name)
    return _global_weight_manager


if __name__ == "__main__":
    print("=" * 60)
    print("测试模型权重管理器")
    print("=" * 60)

    manager = get_weight_manager("test_model")

    class TestModel(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.fc = torch.nn.Linear(10, 5)

        def forward(self, x):
            return self.fc(x)

    model = TestModel()

    print("\n【测试保存权重】")
    manager.save_weights(model, epoch=5, loss=0.123, is_best=True)

    print("\n【测试加载权重】")
    model2 = TestModel()
    manager.load_weights(model2, use_best=True)

    print("\n【测试列出文件】")
    files = manager.list_weight_files()
    print(f"权重文件列表: {files}")

    print("\n权重管理器测试完成！")
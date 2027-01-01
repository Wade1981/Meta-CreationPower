# -*- coding: utf-8 -*-
"""
ELR-SELLM Phase P1-7：N3.6 节流训练闸门（ThrottleTrainer）
------------------------------------------------------------

职责：包装 EndogenousTrainer，维护样本队列 + 节流计数器，避免每次有新样本就训一轮
（CPU 预算有限，训练会阻塞 ENN 推理）。

节流逻辑：
  - 默认每累计 THROTTLE_BATCH=50 条新样本，才触发一轮完整 train()
  - 未到阈值时只累计、返回 throttled note
  - 训练结果返回完整 trainer.train() dict
  - 支持 force=True 强制训练（例如会话结束时 flush）
  - 队列有上限 MAX_QUEUE（默认 2000），超出时 FIFO 淘汰旧样本

设计要点：
  - 零侵入：对调用方接口 ≈ EndogenousTrainer.train()；支持降级
  - 不阻塞：默认同步训练，调用方可自己用线程包装
  - 降级三态：无 torch / 无 trainer / 队列为空 → 清晰 note
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional


THROTTLE_BATCH = 50          # 默认累计多少条新样本才训一轮
MAX_QUEUE = 2000             # 样本队列 FIFO 上限
DEFAULT_MAX_EPOCHS = 3
DEFAULT_BATCH_SIZE = 4


class ThrottleTrainer:
    """
    节流训练闸门：攒样本 → 到阈值 → 触发 EndogenousTrainer.train()。

    用法：
        tt = ThrottleTrainer(enn_manager=ENNManager 实例)
        for sample in new_samples:
            r = tt.maybe_train(sample)     # 未到阈值→{"trained": False, "note": "throttled"}
                                           # 到阈值→{"trained": True, "train_result": {...}}
        # 会话结束：强制 flush
        r = tt.flush()
    """

    def __init__(self, enn_manager: Any,
                 throttle_batch: int = THROTTLE_BATCH,
                 max_queue: int = MAX_QUEUE,
                 epochs: int = DEFAULT_MAX_EPOCHS,
                 batch_size: int = DEFAULT_BATCH_SIZE,
                 force_trainer_cls: Optional[type] = None) -> None:
        self._enn_manager = enn_manager
        self.throttle_batch = int(throttle_batch)
        self.max_queue = int(max_queue)
        self.epochs = int(epochs)
        self.batch_size = int(batch_size)

        # 样本队列 + 节流计数
        self._queue: List[Dict[str, Any]] = []
        self._accumulated: int = 0

        # 延迟创建 trainer（懒导入 torch + EndogenousTrainer）
        self._trainer: Optional[Any] = None
        self._trainer_cls = force_trainer_cls
        self._trainer_note: str = "not_initialized"

        # 最近一次训练结果（供调用方读取）
        self.last_train_result: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------
    # 内部：懒加载 trainer
    # ------------------------------------------------------------

    def _ensure_trainer(self) -> Optional[Any]:
        if self._trainer is not None:
            return self._trainer
        if self._enn_manager is None:
            self._trainer_note = "no_enn_manager"
            return None
        try:
            from elr_sellm.core_dev.endogenous_trainer import EndogenousTrainer
            self._trainer = (self._trainer_cls or EndogenousTrainer)(
                enn_manager=self._enn_manager)
            self._trainer_note = "ready"
            return self._trainer
        except (ImportError, OSError) as e:
            self._trainer_note = "trainer_import_failed: {0}".format(type(e).__name__)
            return None

    # ------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------

    @property
    def accumulated(self) -> int:
        return self._accumulated

    @property
    def queue_size(self) -> int:
        return len(self._queue)

    @property
    def is_ready(self) -> bool:
        return self._ensure_trainer() is not None

    def queue_sample(self, sample: Dict[str, Any]) -> Dict[str, Any]:
        """
        入队一条样本（不触发训练）。返回 {"enqueued": bool, "queue_size": int}。
        """
        if not isinstance(sample, dict):
            return {"enqueued": False, "note": "not_a_dict"}
        self._queue.append(sample)
        self._accumulated += 1
        if len(self._queue) > self.max_queue:
            # FIFO 淘汰：最老的样本最早入队、最早被挤掉
            overflow = len(self._queue) - self.max_queue
            self._queue = self._queue[overflow:]
        return {"enqueued": True, "queue_size": len(self._queue),
                "accumulated": self._accumulated}

    def maybe_train(self, sample: Optional[Dict[str, Any]] = None,
                    force: bool = False,
                    epochs: Optional[int] = None) -> Dict[str, Any]:
        """
        节流训练入口。

        Args:
            sample: 可选，入队一条新样本后再判断节流
            force: 强制触发训练（忽略节流阈值）
            epochs: 覆盖默认 epoch 数
        Returns:
            {"trained": bool, "note": str, "steps_taken": int, "train_result": dict|None}
        """
        # 1. 入队（可选）
        if sample is not None:
            self.queue_sample(sample)

        # 2. 判定是否该训
        if not force and self._accumulated < self.throttle_batch:
            return {"trained": False, "note": "throttled",
                    "accumulated": self._accumulated,
                    "threshold": self.throttle_batch,
                    "queue_size": len(self._queue),
                    "train_result": None}

        return self._do_train(epochs_override=epochs)

    def flush(self, epochs: Optional[int] = None) -> Dict[str, Any]:
        """强制训练队列中所有样本（会话结束 / 显式触发）。"""
        return self._do_train(epochs_override=epochs, is_flush=True)

    def clear_queue(self) -> Dict[str, Any]:
        """清空队列（不训练）。"""
        n = len(self._queue)
        self._queue.clear()
        self._accumulated = 0
        return {"cleared": n}

    def stats(self) -> Dict[str, Any]:
        return {
            "accumulated": self._accumulated,
            "queue_size": len(self._queue),
            "threshold": self.throttle_batch,
            "is_ready": self.is_ready,
            "trainer_note": self._trainer_note,
            "epochs": self.epochs,
            "batch_size": self.batch_size,
        }

    # ------------------------------------------------------------
    # 内部：执行训练
    # ------------------------------------------------------------

    def _do_train(self, epochs_override: Optional[int] = None,
                  is_flush: bool = False) -> Dict[str, Any]:
        trainer = self._ensure_trainer()
        if trainer is None:
            return {"trained": False, "note": self._trainer_note,
                    "queue_size": len(self._queue), "train_result": None}

        # 取当前队列快照（训练期间新样本入队不影响本轮）
        to_train = list(self._queue)
        if not to_train:
            return {"trained": False, "note": "queue_empty",
                    "train_result": None}

        epochs = epochs_override or self.epochs
        try:
            result = trainer.train(
                samples=to_train,
                epochs=epochs,
                batch_size=self.batch_size,
            )
            self.last_train_result = result
            # 训练成功 → 清空队列 + 重置计数
            self._queue.clear()
            self._accumulated = 0
            return {"trained": True, "note": "trained_flush" if is_flush else "trained",
                    "train_result": result,
                    "samples_used": len(to_train)}
        except Exception as e:
            return {"trained": False, "note": "train_failed: {0}: {1}".format(
                type(e).__name__, e),
                "samples_used": len(to_train)}

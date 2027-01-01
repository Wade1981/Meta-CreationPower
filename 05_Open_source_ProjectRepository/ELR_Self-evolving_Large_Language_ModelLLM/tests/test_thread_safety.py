# coding: utf-8
"""
线程安全测试脚本 - 验证任务调度器和左脑线程不会阻塞终端
"""

import time
import sys
import os
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from elr_sellm.core.task_scheduler import get_global_task_scheduler
from elr_sellm.core.topic_context_manager import get_global_topic_manager


def test_thread_non_blocking():
    """测试线程不会阻塞终端"""
    print("=== 测试线程非阻塞特性 ===")
    
    # 记录开始时间
    start_time = time.time()
    
    # 初始化任务调度器（会启动后台线程）
    print("[Step 1] 初始化任务调度器...")
    scheduler = get_global_task_scheduler()
    print(f"  初始化耗时: {time.time() - start_time:.2f}秒")
    
    # 初始化话题管理器
    print("[Step 2] 初始化话题管理器...")
    topic_manager = get_global_topic_manager()
    
    # 创建测试任务
    print("[Step 3] 创建测试任务...")
    task_id = scheduler.create_task(
        topic_id="test_thread_topic",
        task_type="work",
        description="线程测试任务",
        priority="normal"
    )
    print(f"  创建任务: {task_id}")
    
    # 分配任务
    scheduler.assign_task(task_id, "studio")
    
    # 更新进度
    scheduler.update_progress(task_id, 50)
    
    # 检查线程状态
    print("[Step 4] 检查线程状态...")
    active_threads = threading.enumerate()
    daemon_threads = [t for t in active_threads if t.daemon]
    
    print(f"  活动线程数: {len(active_threads)}")
    print(f"  守护线程数: {len(daemon_threads)}")
    
    # 验证任务调度器线程存在
    scheduler_thread_found = False
    for t in active_threads:
        if "scheduler_loop" in str(t) or "daemon" in str(t):
            scheduler_thread_found = True
            print(f"  找到线程: {t.name} (守护: {t.daemon})")
    
    assert scheduler_thread_found, "任务调度器线程应该存在"
    
    # 验证任务状态
    task_status = scheduler.get_task_status(task_id)
    assert task_status['progress'] == 50, "任务进度应该是50%"
    assert task_status['status'] == 'processing', "任务应该在处理中"
    
    # 测试快速完成
    print("[Step 5] 快速完成任务...")
    scheduler.update_progress(task_id, 100)
    task_status = scheduler.get_task_status(task_id)
    assert task_status['status'] == 'completed', "任务应该已完成"
    
    elapsed = time.time() - start_time
    print(f"\n[OK] 所有操作完成，耗时: {elapsed:.2f}秒")
    print("[OK] 线程不会阻塞终端（使用守护线程）")
    
    return True


def test_callback_mechanism():
    """测试回调机制"""
    print("\n=== 测试回调机制 ===")
    
    scheduler = get_global_task_scheduler()
    received_callbacks = []
    
    def test_callback(reminder):
        received_callbacks.append(reminder)
        print(f"  收到回调: {reminder['type']}")
    
    # 设置回调（模拟左脑的on_active_response）
    # 由于任务调度器没有直接的回调设置，我们检查提醒是否生成
    task_id = scheduler.create_task(
        topic_id="callback_test_topic",
        task_type="learning",
        description="回调测试任务",
        priority="normal"
    )
    
    scheduler.assign_task(task_id, "learning_studio")
    scheduler.update_progress(task_id, 100)
    
    # 检查完成提醒
    reminders = scheduler.get_pending_reminders()
    completion_reminders = [r for r in reminders if r.get('type') == 'completion']
    
    assert len(completion_reminders) >= 1, "应该生成完成提醒"
    print(f"[OK] 生成了完成提醒")
    
    # 清除提醒
    scheduler.clear_reminder(task_id)
    
    return True


if __name__ == "__main__":
    print("=== 线程安全测试 ===")
    
    try:
        test_thread_non_blocking()
        test_callback_mechanism()
        print("\n=== 所有测试通过 ===")
        print("线程使用守护线程，不会阻塞终端")
        print("任务完成后通过提醒机制通知左脑")
        
        # 短暂等待确保后台线程有机会运行
        time.sleep(0.5)
        
        # 程序应该正常退出，不会被后台线程阻塞
        sys.exit(0)
        
    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
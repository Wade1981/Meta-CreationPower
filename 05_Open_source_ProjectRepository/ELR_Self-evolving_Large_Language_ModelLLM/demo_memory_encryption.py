#!/usr/bin/env python3
# coding: utf-8
"""
ELR-SELLM 记忆加密/解密系统 - 完整示例

演示：
1. 初始化会话日志系统（带加密）
2. 记录包含隐私内容的对话
3. 关闭会话（模拟重启）
4. 重新初始化并恢复记忆（自动解密）
5. 查看解密后的Token上下文
"""

import os
import sys
import time

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 密钥存储（生产环境应该用更安全的方式）
KEY_FILE = "./memory/encryption_key.txt"

def save_key(key: str):
    """保存密钥到文件"""
    os.makedirs(os.path.dirname(KEY_FILE), exist_ok=True)
    with open(KEY_FILE, 'w', encoding='utf-8') as f:
        f.write(key)

def load_key() -> str:
    """从文件加载密钥"""
    if os.path.exists(KEY_FILE):
        with open(KEY_FILE, 'r', encoding='utf-8') as f:
            return f.read().strip()
    return None

def demo_step1_write_memory():
    """步骤1：写入记忆（包含隐私内容）"""
    print("="*80)
    print("步骤1：写入记忆（包含隐私内容）")
    print("="*80)
    
    # 检查是否需要安装 cryptography
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        print("请先安装加密库：")
        print("pip install cryptography")
        return None
    
    # 生成或加载密钥
    encryption_key = load_key()
    if not encryption_key:
        encryption_key = Fernet.generate_key().decode()
        save_key(encryption_key)
        print(f"✓ 已生成新密钥并保存到 {KEY_FILE}")
    else:
        print(f"✓ 已加载密钥")
    
    # 导入模块
    from elr_sellm.services.session_logger import get_global_session_logger, set_global_encryption_callback
    from elr_sellm.core.memory_logger import get_memory_logger
    
    # 初始化 session_logger（启用加密）
    print("\n初始化 session_logger...")
    session_logger = get_global_session_logger(
        log_dir="./temp_test_logs",
        separate_file_per_turn=False,
        enable_encryption=True,
        encryption_key=encryption_key
    )
    
    # 初始化 memory_logger
    memory_logger = get_memory_logger(
        db_path="./temp_test_logs/memory_test.db",
        log_dir="./temp_test_logs",
        encryption_key=encryption_key
    )
    
    # 设置加密回调
    pending_to_add = []
    
    def encryption_callback(log_file, encryption_result):
        print(f"\n✓ 检测到加密内容！")
        print(f"  - 日志文件：{os.path.basename(log_file)}")
        print(f"  - 加密字段：{encryption_result.encrypted_fields}")
        print(f"  - 加密字节：{encryption_result.total_encrypted_bytes}")
        pending_to_add.append((log_file, encryption_result))
    
    set_global_encryption_callback(encryption_callback)
    
    # 记录一些对话
    print("\n记录对话...")
    conversations = [
        {
            "user": "你好，我想咨询一些事情",
            "ai": "好的，请告诉我需要什么帮助",
            "topic": "日常对话",
            "has_privacy": False
        },
        {
            "user": "我的身份证号是123456789012345678，手机号是13800138000",
            "ai": "好的，我会记住这些信息",
            "topic": "个人信息",
            "has_privacy": True
        },
        {
            "user": "我的银行卡号是6222020000123456789",
            "ai": "好的，我会安全保存这些信息",
            "topic": "财务信息",
            "has_privacy": True
        },
        {
            "user": "我家住在北京市朝阳区xx路xx号",
            "ai": "了解了，地址信息已记录",
            "topic": "地址信息",
            "has_privacy": True
        },
        {
            "user": "今天天气怎么样",
            "ai": "今天天气晴朗，适合外出",
            "topic": "日常对话",
            "has_privacy": False
        }
    ]
    
    for i, conv in enumerate(conversations, 1):
        print(f"\n记录对话 {i}/5...")
        
        # 设置话题
        session_logger.set_current_topic(conv["topic"])
        
        # 记录对话
        turn = session_logger.log_dialogue_turn(
            user_content=conv["user"],
            ai_content=conv["ai"],
            left_brain_content=f"分析用户输入：{conv['user'][:30]}...",
            teacher_content=f"老师回复：{conv['ai'][:30]}...",
            value_extraction=f"对话价值：{conv['topic']}"
        )
        
        # 同时添加到 memory_logger（如果有加密信息）
        if pending_to_add:
            log_file, encryption_result = pending_to_add.pop()
            memory_logger.add_memory(
                content=conv["user"] + " → " + conv["ai"],
                topic=conv["topic"],
                round_number=i,
                encryption_info=encryption_result,
                source_log_file=log_file
            )
        else:
            memory_logger.add_memory(
                content=conv["user"] + " → " + conv["ai"],
                topic=conv["topic"],
                round_number=i
            )
        
        time.sleep(0.1)
    
    # 等待日志写入完成
    print("\n等待日志写入完成...")
    session_logger.wait_for_queue_empty(timeout=5.0)
    
    print("\n✓ 步骤1完成！已记录5条对话，其中3条包含隐私内容")
    
    # 关闭实例
    from elr_sellm.services.session_logger import shutdown_session_logger
    shutdown_session_logger()
    from elr_sellm.core.memory_logger import reset_memory_logger
    reset_memory_logger()
    
    return encryption_key

def demo_step2_recover_memory(encryption_key: str):
    """步骤2：恢复记忆（自动解密）"""
    print("\n" + "="*80)
    print("步骤2：恢复记忆（自动解密）")
    print("="*80)
    
    if not encryption_key:
        print("✗ 没有密钥，无法恢复加密内容")
        return
    
    # 重新导入模块
    from elr_sellm.core.memory_logger import get_memory_logger
    
    # 初始化 memory_logger（传入密钥）
    print("\n初始化 memory_logger 并加载密钥...")
    memory_logger = get_memory_logger(
        db_path="./temp_test_logs/memory_test.db",
        log_dir="./temp_test_logs",
        encryption_key=encryption_key
    )
    
    # 加载最近10条记忆（自动解密）
    print("\n加载最近10条记忆...")
    memories = memory_logger.load_on_startup()
    
    print(f"\n✓ 已加载 {len(memories)} 条记忆")
    
    # 显示记忆摘要
    print("\n=== 记忆摘要 ===")
    for i, memory in enumerate(memories, 1):
        encrypted_str = "[加密]" if memory.encryption_info.encrypted else ""
        print(f"\n记忆 {i}{encrypted_str}:")
        print(f"  - ID: {memory.memory_id}")
        print(f"  - 话题: {memory.topic}")
        print(f"  - 时间: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(memory.timestamp))}")
        print(f"  - 内容预览: {memory.content[:50]}...")
    
    # 显示加密信息摘要
    encrypted_count = sum(1 for m in memories if m.encryption_info.encrypted)
    if encrypted_count > 0:
        print(f"\n=== 加密信息摘要 ===")
        print(f"加密记忆数: {encrypted_count}/{len(memories)}")
        
        for memory in memories:
            if memory.encryption_info.encrypted:
                print(f"\n记忆 {memory.memory_id}:")
                print(f"  - 加密方法: {memory.encryption_info.encryption_method}")
                print(f"  - 加密字段: {', '.join(memory.encryption_info.encrypted_fields)}")
                print(f"  - 加密字节: {memory.encryption_info.total_encrypted_bytes}")
    
    # 生成并显示共享Token上下文
    print("\n=== 共享Token上下文（已解密） ===")
    token_context = memory_logger.get_token_context()
    print(token_context[:1000] + "..." if len(token_context) > 1000 else token_context)
    
    # 打印加密信息
    print("\n=== 加密信息详细 ===")
    memory_logger.print_encryption_info()
    
    print("\n✓ 步骤2完成！记忆已成功恢复并解密")

def main():
    """主函数"""
    print("ELR-SELLM 记忆加密/解密系统 - 完整示例")
    print("="*80)
    
    try:
        # 步骤1：写入记忆
        encryption_key = demo_step1_write_memory()
        
        if encryption_key:
            # 等待一下，模拟会话重启
            print("\n" + "="*80)
            print("模拟会话重启...")
            print("="*80)
            time.sleep(1)
            
            # 步骤2：恢复记忆
            demo_step2_recover_memory(encryption_key)
    
    except KeyboardInterrupt:
        print("\n\n用户中断")
    except Exception as e:
        print(f"\n\n✗ 错误：{e}")
        import traceback
        traceback.print_exc()
    
    print("\n" + "="*80)
    print("示例完成！")
    print("="*80)

if __name__ == "__main__":
    main()

import sqlite3
import os

db_path = os.path.join(os.path.dirname(__file__), "memory", "elr_memory.db")

if not os.path.exists(db_path):
    print(f"数据库文件不存在: {db_path}")
else:
    print(f"数据库文件: {db_path}")
    print(f"文件大小: {os.path.getsize(db_path)} 字节")
    print()
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 检查所有表
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = cursor.fetchall()
    print("数据库中的表:")
    for table in tables:
        table_name = table[0]
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        count = cursor.fetchone()[0]
        print(f"  - {table_name}: {count} 条记录")
    
    print()
    
    # 显示具体统计
    print("详细统计:")
    
    try:
        cursor.execute("SELECT COUNT(*) FROM spindle_memory")
        print(f"  主轴话题: {cursor.fetchone()[0]} 个")
    except:
        print("  主轴话题: 0 个")
    
    try:
        cursor.execute("SELECT COUNT(*) FROM context_memory")
        print(f"  上下文记忆: {cursor.fetchone()[0]} 条")
    except:
        print("  上下文记忆: 0 条")
    
    try:
        cursor.execute("SELECT COUNT(*) FROM project_memory")
        print(f"  项目记忆: {cursor.fetchone()[0]} 个")
    except:
        print("  项目记忆: 0 个")
    
    try:
        cursor.execute("SELECT COUNT(*) FROM partner_profiles")
        print(f"  伙伴档案: {cursor.fetchone()[0]} 个")
    except:
        print("  伙伴档案: 0 个")
    
    try:
        cursor.execute("SELECT COUNT(*) FROM preferences")
        print(f"  偏好记录: {cursor.fetchone()[0]} 条")
    except:
        print("  偏好记录: 0 条")
    
    conn.close()

print("\n按回车键退出...")
input()

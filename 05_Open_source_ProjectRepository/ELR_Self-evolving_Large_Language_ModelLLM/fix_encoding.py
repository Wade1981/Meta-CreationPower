#!/usr/bin/env python3
"""修复启动脚本中的Unicode字符编码问题"""

import sys

def fix_unicode_chars(file_path):
    # 以二进制模式读取文件
    with open(file_path, 'rb') as f:
        content = f.read()
    
    # 替换Unicode字符为ASCII字符
    content = content.replace(b'\xe2\x9c\x93', b'OK')      # ✓
    content = content.replace(b'\xe2\x9c\x97', b'NO')      # ✗
    content = content.replace(b'\xe2\x9a\xa0', b'WARN')    # ⚠
    content = content.replace(b'\xe2\x96\x88', b'#')       # █
    content = content.replace(b'\xe2\x96\x91', b'.')       # ░
    
    # 写回文件
    with open(file_path, 'wb') as f:
        f.write(content)
    
    print(f"修复完成: {file_path}")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法: python fix_encoding.py <文件路径>")
        sys.exit(1)
    
    fix_unicode_chars(sys.argv[1])

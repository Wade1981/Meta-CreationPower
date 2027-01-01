#!/usr/bin/env python3
"""
查看已安装Python包的位置
"""

import sys
import os

print("=" * 60)
print("Python包安装位置检查")
print("=" * 60)

# 1. 检查Python安装路径
print(f"\n[Python解释器路径]")
print(f"  {sys.executable}")

# 2. 检查site-packages位置
print(f"\n[site-packages目录]")
import site
site_packages = site.getsitepackages()
for sp in site_packages:
    print(f"  {sp}")

packages = [
    ('torch', 'PyTorch'),
    ('transformers', 'Transformers'), 
    ('bitsandbytes', 'Bitsandbytes'),
    ('pydantic', 'Pydantic'),
    ('fastapi', 'FastAPI'),
    ('uvicorn', 'Uvicorn'),
]

print(f"\n[已安装包的位置]")
print("=" * 60)
found = []

for pkg_name, pkg_display in packages:
    try:
        module = __import__(pkg_name)
        if hasattr(module, '__file__'):
            location = os.path.dirname(module.__file__)
            print(f"\n{pkg_display} ({pkg_name})")
            print(f"  位置: {location}")
            found.append((pkg_display, location))
        else:
            print(f"\n{pkg_display}: 没有找到 __file__ 属性")
    except ImportError:
        print(f"\n{pkg_display}: [未安装]")

print(f"\n" + "=" * 60)
print(f"共找到 {len(found)} 个包")
print("=" * 60)

if found:
    print("\n[总结]")
    for pkg, loc in found:
        print(f"  {pkg} -> {loc}")

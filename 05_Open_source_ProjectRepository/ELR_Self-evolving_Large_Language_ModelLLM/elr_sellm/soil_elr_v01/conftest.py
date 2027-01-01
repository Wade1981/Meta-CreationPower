"""pytest 配置：保证外层 tests 在任意 cwd 下都能导入 soil_elr 包。

源码实际位于同目录的 soil_elr_v0.1/soil_elr；原 tests/test_soil_elr.py 用
相对路径 sys.path.insert(0, "..")，只有 cwd 恰好在子目录内才生效。
"""

import os
import sys

_PKG_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "soil_elr_v0.1")
if _PKG_ROOT not in sys.path:
    sys.path.insert(0, _PKG_ROOT)

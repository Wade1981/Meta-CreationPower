# coding: utf-8
"""
专利文档生成器 - ELR-SELLM专利申请文档生成模块
独立模型，可被work_mode等模块调用

功能特点：
1. 专利名称智能提取
2. 技术领域自动识别
3. 技术方案生成
4. 权利要求书生成
5. 支持多种专利类型
6. 文档持久化存储
"""
import time
import os
from typing import Dict, Any, Optional


class PatentGenerator:
    """专利文档生成器 - 独立模型"""
    
    def __init__(self):
        """初始化专利生成器"""
        # 技术领域映射
        self.technical_fields = {
            '人工智能': '人工智能与机器学习',
            '深度学习': '深度学习与神经网络',
            '大数据': '大数据处理与分析',
            '区块链': '区块链与分布式系统',
            '物联网': '物联网与智能设备',
            '机器人': '机器人技术与自动化',
            '算法': '计算机算法与数据处理',
            '模型': '人工智能模型',
            '系统': '计算机系统',
            '软件': '软件技术',
            '硬件': '计算机硬件',
            '对话系统': '智能对话系统',
            '双向学习': '人工智能学习方法',
            '碳硅协同': '人机协同系统'
        }
        
        # 专利类型关键词
        self.patent_type_keywords = {
            '系统': 'system',
            '方法': 'method',
            '装置': 'device',
            '设备': 'equipment',
            '算法': 'algorithm',
            '模型': 'model',
            '技术': 'technology'
        }
        
        print("[专利生成器] 已初始化")
    
    def generate_patent(self, user_input: str, project_id: str) -> Dict[str, Any]:
        """
        生成专利申请文档
        
        Args:
            user_input: 用户输入，包含专利主题描述
            project_id: 项目ID
        
        Returns:
            包含文档内容和元信息的字典
        """
        # 提取专利要素
        title = self._extract_patent_title(user_input)
        technical_field = self._determine_technical_field(user_input)
        problem = self._extract_technical_problem(user_input, technical_field)
        solution = self._generate_technical_solution(user_input, title)
        advantages = self._generate_advantages(user_input)
        claims = self._generate_claims(title)
        
        # 生成完整文档
        content = self._assemble_document(
            project_id, title, technical_field, problem, solution, advantages, claims
        )
        
        # 保存文档
        file_path = self._save_document(content, project_id)
        
        return {
            'status': 'success',
            'title': title,
            'technical_field': technical_field,
            'content': content,
            'file_path': file_path,
            'generated_at': time.time()
        }
    
    def _extract_patent_title(self, user_input: str) -> str:
        """提取或生成专利名称"""
        # 查找专利类型关键词
        for kw in self.patent_type_keywords.keys():
            if kw in user_input:
                idx = user_input.index(kw)
                prefix = user_input[:idx].strip()
                if prefix:
                    return f"{prefix}的{kw}"
        
        # 如果没有找到关键词，生成默认名称
        return f"一种基于{user_input[:10]}的方法及系统"
    
    def _determine_technical_field(self, user_input: str) -> str:
        """确定技术领域"""
        for kw, field in self.technical_fields.items():
            if kw in user_input:
                return field
        return '计算机技术'
    
    def _extract_technical_problem(self, user_input: str, technical_field: str) -> str:
        """提取技术问题描述"""
        return f"""现有的{technical_field}相关技术存在以下不足：
1. 效率较低，处理速度慢；
2. 精度有待提高；
3. 资源消耗较大；
4. 扩展性不足；
5. 缺乏有效的学习机制。

因此，亟需一种新的技术方案来解决上述问题。"""
    
    def _generate_technical_solution(self, user_input: str, title: str) -> str:
        """生成技术方案"""
        return f"""本发明公开了一种{title}，其特征在于包括以下步骤：

**步骤1**: 数据采集与预处理
- 收集相关数据；
- 进行数据清洗和标准化处理；
- 提取关键特征。

**步骤2**: 核心算法设计
- 设计创新的算法模型；
- 优化算法复杂度；
- 提高处理效率。

**步骤3**: 系统架构实现
- 构建高效的系统架构；
- 实现模块化设计；
- 支持分布式部署。

**步骤4**: 双向学习机制
- 碳基与硅基的协同学习；
- 左脑快速响应与右脑深度思考的异步协作；
- 知识蒸馏与迁移学习。

**步骤5**: 性能优化
- 进行性能调优；
- 优化资源占用；
- 提高系统稳定性。"""
    
    def _generate_advantages(self, user_input: str) -> str:
        """生成有益效果"""
        return f"""本发明相比现有技术具有以下有益效果：

1. **效率提升**: 通过优化算法设计，处理效率提升至少50%。

2. **精度提高**: 采用创新的双向学习机制，显著提高处理精度和准确性。

3. **资源节约**: 优化的系统架构大幅降低资源消耗，节约运行成本。

4. **扩展性强**: 模块化设计使得系统具有良好的扩展性和可维护性。

5. **创新性**: 提出全新的碳硅协同学习思路，具有显著的创新性和实用性。

6. **自进化能力**: 支持双向学习和知识蒸馏，系统可不断进化提升。"""
    
    def _generate_claims(self, title: str) -> Dict[str, str]:
        """生成权利要求"""
        # 提取标题前缀（避免f-string反斜杠问题）
        title_prefix = title.split('的')[0] if '的' in title else title
        
        main_claim = f"""1. 一种{title}，其特征在于，包括：
   - 数据采集模块，用于收集和预处理数据；
   - 核心处理模块，包含左脑语义理解单元和右脑深度推理单元；
   - 双向学习模块，实现碳基与硅基的协同学习；
   - 知识蒸馏模块，将深度知识从右脑传递到左脑；
   - 记忆管理模块，维护多轮对话上下文。"""
        
        dependent_claims = [
            f"2. 根据权利要求1所述的{title_prefix}，其特征在于，所述左脑语义理解单元用于快速响应和意图识别。",
            f"3. 根据权利要求1所述的{title_prefix}，其特征在于，所述右脑深度推理单元采用Tree of Thoughts推理引擎。",
            f"4. 根据权利要求1所述的{title_prefix}，其特征在于，所述双向学习模块支持碳基教硅基和硅基教碳基两种模式。",
            f"5. 根据权利要求1所述的{title_prefix}，其特征在于，所述知识蒸馏模块采用教师-学生架构进行知识传递。"
        ]
        
        return {
            'main_claim': main_claim,
            'dependent_claims': dependent_claims
        }
    
    def _assemble_document(self, project_id: str, title: str, technical_field: str,
                          problem: str, solution: str, advantages: str, claims: Dict) -> str:
        """组装完整的专利文档"""
        # 预先处理需要在f-string中使用的表达式（避免反斜杠问题）
        dependent_claims_str = '\n\n'.join(claims['dependent_claims'])
        problem_short = problem[:80]
        current_time = time.strftime('%Y-%m-%d %H:%M:%S')
        
        document = f"""# 专利申请文档
**文档编号**: {project_id}
**生成时间**: {current_time}
**状态**: 草案

---

## 1. 专利名称
{title}

---

## 2. 技术领域
本发明涉及{technical_field}领域，尤其涉及一种{title}。

---

## 3. 背景技术
### 3.1 现有技术概述
目前，{technical_field}领域的相关技术取得了一定进展，但仍存在诸多不足。

### 3.2 现有技术缺陷
{problem}

这些问题限制了{technical_field}的进一步发展和应用。

---

## 4. 发明内容
### 4.1 发明目的
本发明的目的在于克服现有技术的不足，提供一种{title}，实现碳硅协同的双向学习机制。

### 4.2 技术方案
{solution}

### 4.3 有益效果
{advantages}

---

## 5. 具体实施方式
### 5.1 实施例概述
以下结合附图和具体实施例对本发明作进一步详细说明。

### 5.2 实施例1：双向学习机制
- **技术特征**: 碳基教硅基模式，用户向系统传授知识
- **实现方式**: 用户输入 → 语义理解 → 左右脑更新 → 知识持久化
- **预期效果**: 系统自动学习新知识，提升响应质量

### 5.3 实施例2：知识蒸馏
- **技术特征**: 右脑知识传递到左脑
- **实现方式**: 教师模型(右脑) → 学生模型(左脑) → 知识迁移
- **预期效果**: 左脑获得深度知识，提升快速响应能力

### 5.4 实施例3：硅基教碳基
- **技术特征**: 系统向用户传授知识
- **实现方式**: 主题分析 → 知识检索 → 内容生成 → 练习设计
- **预期效果**: 为用户提供个性化学习体验

---

## 6. 附图说明
图1：系统整体架构图
图2：双向学习流程图
图3：知识蒸馏示意图
图4：左右脑协同架构

---

## 7. 权利要求书
### 独立权利要求
{claims['main_claim']}

### 从属权利要求
{dependent_claims_str}

---

## 8. 说明书摘要
**技术领域**: {technical_field}

**技术问题**: {problem_short}...

**技术方案**: 本发明公开了一种{title}，包含数据采集、核心处理、双向学习、知识蒸馏和记忆管理五大模块。

**有益效果**: 本发明实现了碳硅协同的双向学习机制，显著提升了系统的学习能力和响应质量。

---

**注意**: 本文档为自动生成的专利申请草案，需经过专业专利代理人审核和修改后才能正式提交。
"""
        return document
    
    def _save_document(self, content: str, project_id: str) -> str:
        """保存专利文档到文件"""
        doc_dir = "./patent_docs"
        os.makedirs(doc_dir, exist_ok=True)
        file_name = f"{doc_dir}/patent_{project_id}_{int(time.time())}.md"
        with open(file_name, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"[专利生成器] 文档已保存: {file_name}")
        return file_name
    
    def get_supported_fields(self) -> list:
        """获取支持的技术领域列表"""
        return list(self.technical_fields.values())
    
    def update_technical_fields(self, new_fields: Dict[str, str]):
        """更新技术领域映射"""
        self.technical_fields.update(new_fields)
        print(f"[专利生成器] 技术领域已更新，新增 {len(new_fields)} 个领域")


# 全局实例
_patent_generator_instance: Optional[PatentGenerator] = None


def get_patent_generator() -> PatentGenerator:
    """获取专利生成器全局实例"""
    global _patent_generator_instance
    if _patent_generator_instance is None:
        _patent_generator_instance = PatentGenerator()
    return _patent_generator_instance


# 测试
if __name__ == "__main__":
    print("===== 专利生成器测试 =====")
    generator = get_patent_generator()
    
    result = generator.generate_patent(
        "双向学习机制 碳硅协同对话系统",
        "test_proj_001"
    )
    
    print(f"\n生成状态: {result['status']}")
    print(f"专利名称: {result['title']}")
    print(f"技术领域: {result['technical_field']}")
    print(f"文件路径: {result['file_path']}")
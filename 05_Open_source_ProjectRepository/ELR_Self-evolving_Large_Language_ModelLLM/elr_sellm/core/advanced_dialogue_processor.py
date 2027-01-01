"""
ELR-SELLM 高级对话处理器

实现完整的非用户和老师直接对话模式流程：
1. 拆字深度语义组词理解
2. 整合多个文本方案
3. 提交老师多维度评分（老师提供改进建议）
4. 设计回应方案
5. 提交方案给老师打分（二次评分确认）
6. 决策回应内容

本模块可独立使用或集成到左脑系统中
"""

import time
import re
from typing import Dict, Any, Optional, List


class AdvancedDialogueProcessor:
    """
    高级对话处理器 - 实现完整的复杂对话处理流程
    """
    
    def __init__(self, llm_model: Optional[str] = None):
        """
        初始化高级对话处理器
        
        Args:
            llm_model: LLM模型名称（用于调用老师评分）
        """
        self.llm_model = llm_model
    
    def set_llm_model(self, model_name: str):
        """设置LLM模型"""
        self.llm_model = model_name
    
    def process(self, user_input: str, teacher_response: str) -> Dict[str, Any]:
        """
        执行完整的高级对话处理流程
        
        Args:
            user_input: 用户输入
            teacher_response: 老师的响应内容
            
        Returns:
            完整处理结果
        """
        print("\n" + "="*70)
        print("[高级对话处理器] ===== 高级对话处理流程启动 =====")
        print("="*70)
        
        start_time = time.time()
        
        try:
            # Step 1: 拆字深度语义组词理解
            print("\n【阶段1/6】深度语义分析")
            analysis_result = self._deep_semantic_analysis(teacher_response, user_input)
            
            # Step 2: 整合多个文本方案
            print("\n【阶段2/6】整合文本方案")
            schemes = self._integrate_text_schemes(analysis_result, user_input, teacher_response)
            
            # Step 3: 提交老师多维度评分
            print("\n【阶段3/6】多维度评分")
            scoring_result = self._submit_to_teacher_for_scoring(user_input, schemes, teacher_response)
            
            # Step 4: 设计回应方案
            print("\n【阶段4/6】设计回应方案")
            final_scheme = self._design_response_scheme(scoring_result, user_input, analysis_result)
            
            # Step 5: 提交方案给老师打分（二次评分确认）
            print("\n【阶段5/6】二次评分确认")
            second_scoring = self._second_scoring(final_scheme, user_input, teacher_response)
            
            # Step 6: 决策回应内容
            print("\n【阶段6/6】决策回应内容")
            final_response = self._decision_making_for_response(second_scoring, schemes)
            
            processing_time = time.time() - start_time
            
            print("\n" + "="*70)
            print("[高级对话处理器] ===== 高级对话处理流程完成 =====")
            print(f"[高级对话处理器] 总耗时: {processing_time:.2f}秒")
            print(f"[高级对话处理器] 最终回应: {final_response[:50]}...")
            print("="*70)
            
            return {
                "status": "success",
                "analysis_result": analysis_result,
                "schemes": schemes,
                "first_scoring": scoring_result,
                "final_scheme": final_scheme,
                "second_scoring": second_scoring,
                "final_response": final_response,
                "processing_time": processing_time
            }
            
        except Exception as e:
            print(f"[高级对话处理器] 高级对话处理流程失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                "status": "error",
                "error": str(e),
                "final_response": teacher_response
            }
    
    def _deep_semantic_analysis(self, teacher_response: str, user_input: str = "") -> Dict[str, Any]:
        """
        拆字深度语义组词理解 - 对老师响应进行深度语义分析
        
        分析步骤：
        1. 字符级拆解与组合
        2. 词级语义分析
        3. 句法依存分析
        4. 语义角色标注
        5. 情感与意图识别
        
        Args:
            teacher_response: 老师的响应内容
            user_input: 用户原始输入（可选）
            
        Returns:
            深度语义分析结果字典
        """
        print(f"\n[高级对话处理器] ===== 开始深度语义分析 =====")
        print(f"[高级对话处理器] 老师响应: {teacher_response[:50]}...")
        
        analysis_result = {
            "char_analysis": [],      # 字符级分析
            "word_analysis": [],      # 词级分析
            "dependency": [],         # 依存关系
            "semantic_roles": [],     # 语义角色
            "intent": "",             # 意图
            "emotion": "",            # 情感
            "keywords": [],           # 关键词
            "key_phrases": [],        # 关键短语
            "semantic_vector": None,  # 语义向量
            "understanding_level": 0  # 理解程度(0-1)
        }
        
        # 1. 字符级拆解与组合
        print("[高级对话处理器] [步骤1] 字符级拆解...")
        char_analysis = []
        for idx, char in enumerate(teacher_response):
            if char.strip():
                char_info = {
                    "char": char,
                    "position": idx,
                    "is_meaningful": not char in "，。！？、：；()（）【】{}[]<>《》\"''",
                    "possible_words": self._find_possible_words(char, teacher_response, idx)
                }
                char_analysis.append(char_info)
        analysis_result["char_analysis"] = char_analysis
        
        # 2. 词级语义分析
        print("[高级对话处理器] [步骤2] 词级语义分析...")
        analysis_result["word_analysis"] = self._simple_word_analysis(teacher_response)
        analysis_result["intent"] = self._simple_intent_detection(teacher_response)
        analysis_result["emotion"] = self._simple_sentiment_analysis(teacher_response)
        analysis_result["keywords"] = self._extract_keywords(teacher_response)
        analysis_result["key_phrases"] = self._extract_key_phrases(teacher_response)
        
        # 3. 语义角色标注
        print("[高级对话处理器] [步骤3] 语义角色标注...")
        analysis_result["semantic_roles"] = self._extract_semantic_roles(teacher_response)
        
        # 4. 计算理解程度
        analysis_result["understanding_level"] = self._calculate_understanding_level(analysis_result)
        
        print(f"[高级对话处理器] 深度语义分析完成，理解程度: {analysis_result['understanding_level']:.2f}")
        print(f"[高级对话处理器] 识别意图: {analysis_result['intent']}")
        print(f"[高级对话处理器] 情感倾向: {analysis_result['emotion']}")
        print(f"[高级对话处理器] 关键词: {analysis_result['keywords'][:5]}")
        
        return analysis_result
    
    def _find_possible_words(self, char: str, text: str, position: int) -> List[str]:
        """找出字符可能组成的词语"""
        possible_words = [char]
        
        for length in range(2, 4):
            start = max(0, position - length + 1)
            if start <= position:
                word = text[start:position+1]
                if len(word) >= 2:
                    possible_words.append(word)
        
        for length in range(2, 4):
            end = min(len(text), position + length)
            if end > position:
                word = text[position:end]
                if len(word) >= 2:
                    possible_words.append(word)
        
        return possible_words[:5]
    
    def _simple_word_analysis(self, text: str) -> List[Dict[str, str]]:
        """简化版词分析"""
        words = []
        common_words = ["的", "了", "是", "在", "和", "有", "我", "你", "他", "她", "它", "这", "那", "很", "都"]
        
        tokens = re.split(r'[，。！？、：；\s]+', text)
        
        for token in tokens:
            if token:
                pos = "NOUN" if len(token) > 1 and token not in common_words else "OTHER"
                words.append({"word": token, "pos": pos, "pos_desc": "名词" if pos == "NOUN" else "其他"})
        
        return words
    
    def _simple_intent_detection(self, text: str) -> str:
        """简化版意图检测"""
        intent_keywords = {
            "陈述": ["是", "有", "可以", "会", "能"],
            "提问": ["什么", "怎么", "为什么", "如何", "哪里", "谁", "吗", "？"],
            "请求": ["帮", "请", "能否", "希望", "想"],
            "建议": ["建议", "应该", "可以", "最好"],
            "解释": ["意思是", "就是说", "即", "指的是"]
        }
        
        for intent, keywords in intent_keywords.items():
            if any(kw in text for kw in keywords):
                return intent
        
        return "陈述"
    
    def _simple_sentiment_analysis(self, text: str) -> str:
        """简化版情感分析"""
        positive_words = ["好", "棒", "优秀", "出色", "完美", "开心", "高兴", "喜欢"]
        negative_words = ["不好", "糟糕", "差", "失败", "难过", "失望", "讨厌"]
        
        positive_count = sum(1 for w in positive_words if w in text)
        negative_count = sum(1 for w in negative_words if w in text)
        
        if positive_count > negative_count:
            return "positive"
        elif negative_count > positive_count:
            return "negative"
        else:
            return "neutral"
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        common_words = ["的", "了", "是", "在", "和", "有", "我", "你", "他", "她", "它", "这", "那", "很", "都", "就", "也", "要", "会", "可以", "能", "不", "一个", "没有", "我们", "你们", "他们"]
        
        tokens = re.split(r'[，。！？、：；\s]+', text)
        keywords = [token for token in tokens if token and len(token) > 1 and token not in common_words]
        
        return keywords[:10]
    
    def _extract_key_phrases(self, text: str) -> List[str]:
        """提取关键短语"""
        phrases = re.findall(r'[\u4e00-\u9fff]{2,4}', text)
        return list(set(phrases))[:5]
    
    def _extract_semantic_roles(self, text: str) -> List[Dict[str, str]]:
        """提取语义角色"""
        roles = []
        
        role_patterns = [
            ("施事者", ["我", "我们", "你", "你们", "他", "他们", "老师", "系统", "用户"]),
            ("受事者", ["问题", "任务", "工作", "事情", "内容", "信息", "知识", "方案"]),
            ("动作", ["分析", "理解", "回答", "建议", "帮助", "思考", "学习", "设计"]),
            ("时间", ["今天", "现在", "刚才", "之前", "之后", "最近", "明天"]),
            ("方式", ["通过", "使用", "根据", "按照", "基于"])
        ]
        
        for role_name, keywords in role_patterns:
            for keyword in keywords:
                if keyword in text:
                    roles.append({"role": role_name, "value": keyword})
        
        return roles
    
    def _calculate_understanding_level(self, analysis: Dict[str, Any]) -> float:
        """计算理解程度"""
        score = 0.0
        
        if analysis["char_analysis"]:
            score += 0.2
        if analysis["word_analysis"]:
            score += 0.2
        if analysis["semantic_roles"]:
            score += 0.2
        if analysis["keywords"]:
            score += 0.2
        if analysis["semantic_vector"] is not None:
            score += 0.2
        
        return score
    
    def _integrate_text_schemes(self, analysis_result: Dict[str, Any], 
                                user_input: str, teacher_response: str) -> List[Dict[str, Any]]:
        """
        整合多个文本方案 - 基于深度语义分析生成多种回复方案
        
        生成策略：
        1. 直译方案 - 直接复述老师内容
        2. 简化方案 - 提取核心要点
        3. 友好方案 - 添加友好语气和引导
        4. 专业方案 - 采用专业术语和结构化表达
        5. 引导方案 - 引导用户深入讨论
        
        Args:
            analysis_result: 深度语义分析结果
            user_input: 用户原始输入
            teacher_response: 老师响应
            
        Returns:
            多个回复方案列表
        """
        print(f"\n[高级对话处理器] ===== 整合文本方案 =====")
        
        schemes = []
        
        # 方案1：直译方案
        scheme1 = {
            "id": "direct",
            "name": "直译方案",
            "description": "直接复述老师的回答内容",
            "content": teacher_response,
            "confidence": 0.9,
            "complexity": "low"
        }
        schemes.append(scheme1)
        print(f"[高级对话处理器] 方案1: {scheme1['name']}")
        
        # 方案2：简化方案
        keywords = analysis_result.get("keywords", [])
        scheme2_content = f"核心要点：{'、'.join(keywords[:3])}。" if keywords else teacher_response[:50]
        scheme2 = {
            "id": "simplified",
            "name": "简化方案",
            "description": "提取核心要点，简洁表达",
            "content": scheme2_content,
            "confidence": 0.85,
            "complexity": "low"
        }
        schemes.append(scheme2)
        print(f"[高级对话处理器] 方案2: {scheme2['name']}")
        
        # 方案3：友好方案
        emotion = analysis_result.get("emotion", "neutral")
        prefix = "好的！" if emotion == "positive" else "明白了！"
        is_question = any(kw in user_input for kw in ["什么", "怎么", "为什么", "如何", "吗", "？"])
        suffix = " 还有什么想了解的吗？" if is_question else " 你觉得呢？"
        scheme3 = {
            "id": "friendly",
            "name": "友好方案",
            "description": "添加友好语气和引导",
            "content": f"{prefix}{teacher_response}{suffix}",
            "confidence": 0.8,
            "complexity": "medium"
        }
        schemes.append(scheme3)
        print(f"[高级对话处理器] 方案3: {scheme3['name']}")
        
        # 方案4：专业方案
        roles = analysis_result.get("semantic_roles", [])
        role_info = f"【分析维度】{', '.join([r['role'] for r in roles[:3]])}。" if roles else ""
        scheme4 = {
            "id": "professional",
            "name": "专业方案",
            "description": "采用专业术语和结构化表达",
            "content": f"【专业分析】{role_info}\n{teacher_response}",
            "confidence": 0.75,
            "complexity": "high"
        }
        schemes.append(scheme4)
        print(f"[高级对话处理器] 方案4: {scheme4['name']}")
        
        # 方案5：引导方案
        intent = analysis_result.get("intent", "陈述")
        if intent == "提问":
            guide_content = f"{teacher_response} 针对这个问题，你还有什么具体想了解的吗？"
        elif intent == "请求":
            guide_content = f"{teacher_response} 我可以帮你进一步细化这个需求，你看需要从哪个方面入手？"
        else:
            guide_content = f"{teacher_response} 这个话题很有意思，我们可以继续深入探讨，你想了解更多相关内容吗？"
        scheme5 = {
            "id": "guiding",
            "name": "引导方案",
            "description": "引导用户深入讨论或提供更多信息",
            "content": guide_content,
            "confidence": 0.7,
            "complexity": "medium"
        }
        schemes.append(scheme5)
        print(f"[高级对话处理器] 方案5: {scheme5['name']}")
        
        print(f"[高级对话处理器] 共生成 {len(schemes)} 个回复方案")
        return schemes
    
    def _submit_to_teacher_for_scoring(self, user_input: str, schemes: List[Dict[str, Any]],
                                       teacher_response: str) -> Dict[str, Any]:
        """
        提交老师多维度评分
        
        评分维度：
        1. 准确性 - 是否符合老师原意
        2. 合适性 - 是否适合当前对话场景
        3. 完整性 - 是否覆盖核心要点
        4. 表达性 - 语言表达是否清晰
        5. 引导性 - 是否能引导后续对话
        
        Args:
            user_input: 用户输入
            schemes: 回复方案列表
            teacher_response: 老师原始响应
            
        Returns:
            评分结果，包含各方案得分和老师建议
        """
        print(f"\n[高级对话处理器] ===== 提交老师多维度评分 =====")
        
        # 检查是否有LLM模型可用
        has_llm = self.llm_model is not None
        
        if has_llm:
            try:
                from elr_sellm.core.capability_manager import get_global_capability_manager
                capability_manager = get_global_capability_manager()
                
                if self.llm_model in capability_manager.model_pool:
                    # 构建评分prompt
                    schemes_text = "\n".join([
                        f"方案{i+1}【{scheme['name']}】({scheme['complexity']}复杂度):\n{scheme['content']}"
                        for i, scheme in enumerate(schemes)
                    ])
                    
                    score_prompt = f"""请作为专业评分老师，对以下回复方案进行多维度评分：

【用户问题】
{user_input}

【老师原始回答】
{teacher_response}

【待评分方案】
{schemes_text}

【评分维度及权重】
1. 准确性(25分)：是否准确传达老师原意
2. 合适性(25分)：是否适合当前对话场景和用户需求
3. 完整性(20分)：是否覆盖核心要点
4. 表达性(20分)：语言表达是否清晰、流畅
5. 引导性(10分)：是否能有效引导后续对话

【评分要求】
- 每个方案给出各维度得分和总分（百分制）
- 给出简短评语
- 选出最佳方案并说明理由
- 提供具体的改进建议

【输出格式】
方案1得分：[总分]/100，各维度：准确性=?,合适性=?,完整性=?,表达性=?,引导性=?
评语：[简短评语]
---
方案2得分：[总分]/100，各维度：准确性=?,合适性=?,完整性=?,表达性=?,引导性=?
评语：[简短评语]
---
最佳方案：方案X
理由：[选择理由]
改进建议：[具体建议]
"""
                    
                    print("[高级对话处理器] 老师正在进行多维度评分...")
                    result = capability_manager.invoke_model(
                        model_name=self.llm_model,
                        prompt=score_prompt,
                        max_length=1024,
                        temperature=0.3,
                        debug=False
                    )
                    
                    print("[高级对话处理器] 评分完成，解析结果...")
                    return self._parse_teacher_scoring(result, schemes)
            except Exception as e:
                print(f"[高级对话处理器] 老师评分失败，使用内部评分: {e}")
        
        # 使用内部评分机制（当LLM不可用时）
        results = []
        
        for i, scheme in enumerate(schemes):
            score = scheme.get("confidence", 0.5) * 100
            
            # 根据复杂度调整
            if scheme["complexity"] == "high":
                score -= 10
            elif scheme["complexity"] == "low":
                score += 5
            
            # 根据内容长度调整
            content_len = len(scheme["content"])
            if content_len < 10:
                score -= 15
            elif content_len > 200:
                score -= 5
            
            results.append({
                "scheme_id": scheme["id"],
                "scheme_name": scheme["name"],
                "total_score": round(score),
                "dimensions": {
                    "准确性": round(score * 0.25),
                    "合适性": round(score * 0.25),
                    "完整性": round(score * 0.2),
                    "表达性": round(score * 0.2),
                    "引导性": round(score * 0.1)
                },
                "comment": scheme["description"]
            })
        
        # 选择最高分方案
        best_idx = max(range(len(results)), key=lambda x: results[x]["total_score"])
        
        return {
            "scores": results,
            "best_scheme_idx": best_idx,
            "best_scheme": schemes[best_idx],
            "teacher_comment": "使用内部评分机制",
            "improvement_suggestion": ""
        }
    
    def _parse_teacher_scoring(self, result: str, schemes: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        解析老师的评分结果
        
        Args:
            result: 老师的评分输出
            schemes: 方案列表
            
        Returns:
            结构化评分结果
        """
        lines = result.split('\n')
        scores = []
        best_scheme_idx = 0
        improvement_suggestion = ""
        
        for i, scheme in enumerate(schemes):
            score_info = {"scheme_id": scheme["id"], "scheme_name": scheme["name"]}
            found = False
            
            for line in lines:
                if f"方案{i+1}" in line:
                    match = re.search(r'(\d+)/100', line)
                    if match:
                        score_info["total_score"] = int(match.group(1))
                    
                    dim_match = re.search(r'各维度：(.*)', line)
                    if dim_match:
                        dims = dim_match.group(1)
                        for dim in ["准确性", "合适性", "完整性", "表达性", "引导性"]:
                            dim_val = re.search(f'{dim}=(\\d+)', dims)
                            if dim_val:
                                score_info[dim] = int(dim_val.group(1))
                    
                    found = True
                
                if found and line.startswith("评语："):
                    score_info["comment"] = line[3:].strip()
                    break
            
            scores.append(score_info)
        
        # 找最佳方案和改进建议
        for line in lines:
            if "最佳方案" in line:
                match = re.search(r'方案(\d+)', line)
                if match:
                    best_scheme_idx = int(match.group(1)) - 1
            
            if "改进建议" in line:
                improvement_suggestion = line[4:].strip()
        
        return {
            "scores": scores,
            "best_scheme_idx": best_scheme_idx,
            "best_scheme": schemes[best_scheme_idx] if best_scheme_idx < len(schemes) else schemes[0],
            "teacher_comment": result,
            "improvement_suggestion": improvement_suggestion
        }
    
    def _design_response_scheme(self, scoring_result: Dict[str, Any], user_input: str,
                                analysis_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        根据评分结果设计最终回应方案
        
        设计步骤：
        1. 分析老师评分和建议
        2. 结合深度语义分析结果
        3. 优化最佳方案
        4. 生成最终回应
        
        Args:
            scoring_result: 评分结果
            user_input: 用户输入
            analysis_result: 深度语义分析结果
            
        Returns:
            最终回应方案
        """
        print(f"\n[高级对话处理器] ===== 设计回应方案 =====")
        
        best_scheme = scoring_result.get("best_scheme", {})
        improvement_suggestion = scoring_result.get("improvement_suggestion", "")
        
        base_response = best_scheme.get("content", "")
        
        # 根据改进建议优化
        if improvement_suggestion:
            print(f"[高级对话处理器] 根据老师建议优化回应...")
            base_response = self._optimize_response(base_response, improvement_suggestion)
        
        # 结合语义分析结果优化
        intent = analysis_result.get("intent", "")
        emotion = analysis_result.get("emotion", "")
        
        if intent == "提问":
            base_response = f"{base_response} 这个问题很有意思，你是想了解更多细节吗？"
        elif intent == "请求":
            base_response = f"好的！{base_response} 我可以帮你进一步处理，你看需要我做什么？"
        
        if emotion == "negative":
            base_response = f"我理解你的感受。{base_response}"
        
        final_scheme = {
            "original_content": best_scheme.get("content", ""),
            "optimized_content": base_response,
            "improvements": improvement_suggestion,
            "intent": intent,
            "emotion": emotion,
            "confidence": scoring_result.get("scores", [{}])[0].get("total_score", 0) / 100,
            "scheme_name": best_scheme.get("name", "未知方案")
        }
        
        print(f"[高级对话处理器] 最终回应方案设计完成")
        return final_scheme
    
    def _optimize_response(self, response: str, suggestion: str) -> str:
        """根据建议优化回应"""
        if "简洁" in suggestion or "简短" in suggestion:
            return response[:100] + "..." if len(response) > 100 else response
        
        if "详细" in suggestion or "完整" in suggestion:
            return f"{response} 如需更详细的信息，我可以进一步解释。"
        
        if "友好" in suggestion or "亲切" in suggestion:
            return f"好的！{response} 你觉得怎么样？"
        
        if "专业" in suggestion:
            return f"【专业解答】{response}"
        
        return response
    
    def _second_scoring(self, final_scheme: Dict[str, Any], user_input: str,
                        teacher_response: str) -> Dict[str, Any]:
        """
        提交方案给老师打分 - 二次评分确认
        
        Args:
            final_scheme: 最终方案
            user_input: 用户输入
            teacher_response: 老师原始响应
            
        Returns:
            二次评分结果
        """
        print(f"\n[高级对话处理器] ===== 二次评分确认 =====")
        
        content = final_scheme.get("optimized_content", "")
        
        # 检查是否有LLM模型可用
        has_llm = self.llm_model is not None
        
        if has_llm:
            try:
                from elr_sellm.core.capability_manager import get_global_capability_manager
                capability_manager = get_global_capability_manager()
                
                if self.llm_model in capability_manager.model_pool:
                    # 构建审核prompt
                    review_prompt = f"""请审核以下最终回复方案：

【用户问题】
{user_input}

【老师原始回答】
{teacher_response}

【待审核方案】
{content}

【审核标准】
1. 是否准确传达老师原意
2. 是否适合当前对话场景
3. 语言表达是否清晰
4. 是否能有效回应用户需求

【审核要求】
- 给出百分制评分
- 说明审核结果（通过/不通过）
- 如果不通过，请给出具体修改建议

【输出格式】
评分：[分数]/100
审核结果：[通过/不通过]
评语：[简短评语]
"""
                    
                    print("[高级对话处理器] 老师正在审核最终方案...")
                    result = capability_manager.invoke_model(
                        model_name=self.llm_model,
                        prompt=review_prompt,
                        max_length=512,
                        temperature=0.3,
                        debug=False
                    )
                    
                    # 解析结果
                    score_match = re.search(r'评分：(\d+)', result)
                    score = int(score_match.group(1)) if score_match else 0
                    
                    approved = "通过" in result
                    
                    return {
                        "approved": approved,
                        "score": score,
                        "feedback": result,
                        "final_content": content
                    }
            except Exception as e:
                print(f"[高级对话处理器] 二次评分失败，使用内部评分: {e}")
        
        # 使用内部评分
        score = self._calculate_final_score(content, final_scheme)
        approved = score >= 60
        
        return {
            "approved": approved,
            "score": score,
            "feedback": "内部评分通过" if approved else "内部评分未通过",
            "final_content": content
        }
    
    def _calculate_final_score(self, content: str, scheme: Dict[str, Any]) -> int:
        """计算最终评分"""
        score = 0
        
        # 内容长度（20分）
        if 20 <= len(content) <= 200:
            score += 20
        elif len(content) > 200:
            score += 15
        elif len(content) >= 10:
            score += 10
        
        # 完整性（30分）
        if scheme.get("improvements"):
            score += 15
        score += int(scheme.get("confidence", 0) * 30)
        
        # 表达质量（30分）
        if "。" in content or "！" in content or "？" in content:
            score += 15
        if len(content.split()) >= 5:
            score += 15
        
        # 引导性（20分）
        if any(kw in content for kw in ["吗", "呢", "可以", "需要", "了解"]):
            score += 20
        
        return min(100, score)
    
    def _decision_making_for_response(self, second_scoring_result: Dict[str, Any],
                                      schemes: List[Dict[str, Any]]) -> str:
        """
        决策回应内容 - 根据二次评分结果决定最终回应
        
        Args:
            second_scoring_result: 二次评分结果
            schemes: 所有方案列表
            
        Returns:
            最终回应内容
        """
        print(f"\n[高级对话处理器] ===== 决策回应内容 =====")
        
        approved = second_scoring_result.get("approved", False)
        score = second_scoring_result.get("score", 0)
        final_content = second_scoring_result.get("final_content", "")
        
        if approved or score >= 60:
            print(f"[高级对话处理器] 审核通过，使用优化后的方案")
            return final_content
        else:
            print(f"[高级对话处理器] 审核未通过，寻找备选方案")
            
            # 尝试使用其他方案
            for scheme in schemes:
                if scheme["content"] != final_content:
                    print(f"[高级对话处理器] 使用备选方案: {scheme['name']}")
                    return scheme["content"]
            
            print("[高级对话处理器] 使用老师原始回复")
            return final_content


# 全局实例
_dialogue_processor_instance: Optional[AdvancedDialogueProcessor] = None


def get_global_dialogue_processor() -> AdvancedDialogueProcessor:
    """获取高级对话处理器全局实例"""
    global _dialogue_processor_instance
    if _dialogue_processor_instance is None:
        _dialogue_processor_instance = AdvancedDialogueProcessor()
    return _dialogue_processor_instance


# 测试
if __name__ == "__main__":
    print("===== 高级对话处理器测试 =====")
    
    processor = AdvancedDialogueProcessor()
    
    test_user_input = "老师我们elr_sellm系统更新更强大记忆系统了"
    test_teacher_response = "记忆系统的更新确实能提升对话的连贯性和上下文理解能力。通过更好的记忆管理，系统可以记住更多的对话历史，从而提供更个性化和准确的回复。这对于长对话和复杂任务特别有帮助。"
    
    result = processor.process(test_user_input, test_teacher_response)
    
    print(f"\n===== 测试结果 =====")
    print(f"状态: {result['status']}")
    print(f"最终回应:\n{result['final_response']}")

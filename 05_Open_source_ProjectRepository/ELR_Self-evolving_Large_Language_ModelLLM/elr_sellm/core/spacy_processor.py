from typing import Dict, List, Any, Optional, TYPE_CHECKING
import os

SPACY_AVAILABLE = False
spacy = None
Language = None

def _try_import_spacy():
    """延迟导入spaCy，避免模块级别导入失败"""
    global SPACY_AVAILABLE, spacy, Language
    if SPACY_AVAILABLE:
        return True
    
    try:
        import spacy as spacy_module
        spacy = spacy_module
        SPACY_AVAILABLE = True
        try:
            from spacy.language import Language as LanguageClass
            Language = LanguageClass
        except ImportError:
            Language = None
            print("[spaCy处理器] 警告：无法导入 Language 类型，将使用动态类型")
        return True
    except Exception as e:
        print(f"[spaCy处理器] 警告：spaCy导入失败: {e}")
        print("[spaCy处理器] 将使用简化模式")
        return False

class SpaCyProcessor:
    def __init__(self, model_name: str = "zh_core_web_sm"):
        if TYPE_CHECKING and Language:
            self.nlp: Optional[Language] = None
        else:
            self.nlp = None
        self.model_name = model_name
        self._load_model()
    
    def _load_model(self):
        """加载spaCy模型"""
        # 尝试延迟导入spaCy
        if not _try_import_spacy():
            print("[spaCy处理器] spaCy未安装或导入失败，使用简化模式")
            return
        
        try:
            self.nlp = spacy.load(self.model_name)
            print(f"[spaCy处理器] 成功加载模型: {self.model_name}")
        except OSError:
            print(f"[spaCy处理器] 模型 {self.model_name} 未安装")
            try:
                import subprocess
                print("[spaCy处理器] 尝试自动下载模型...")
                subprocess.run([
                    "python", "-m", "spacy", "download", self.model_name
                ], check=True, capture_output=True, text=True)
                self.nlp = spacy.load(self.model_name)
                print(f"[spaCy处理器] 成功下载并加载模型: {self.model_name}")
            except Exception as download_e:
                print(f"[spaCy处理器] 下载模型失败: {download_e}")
                print("[spaCy处理器] 使用简化模式")
        except Exception as e:
            print(f"[spaCy处理器] 加载模型失败: {e}")
            print("[spaCy处理器] 使用简化模式")
    
    def analyze_text(self, text: str) -> Dict[str, Any]:
        """分析文本，提取多种特征"""
        if not self.nlp:
            return self._simple_analysis(text)
        
        try:
            doc = self.nlp(text)
            
            result = {
                "tokens": self._extract_tokens(doc),
                "pos_tags": self._extract_pos_tags(doc),
                "entities": self._extract_entities(doc),
                "noun_chunks": self._extract_noun_chunks(doc),
                "dependency": self._extract_dependency(doc),
                "intent": self._detect_intent(doc),
                "keywords": self._extract_keywords(doc)
            }
            
            return result
        except Exception as e:
            print(f"[spaCy处理器] 分析文本失败: {e}")
            return self._simple_analysis(text)
    
    def _extract_tokens(self, doc) -> List[Dict[str, str]]:
        """提取词元信息"""
        tokens = []
        for token in doc:
            tokens.append({
                "text": token.text,
                "lemma": token.lemma_,
                "pos": token.pos_,
                "tag": token.tag_,
                "dep": token.dep_,
                "is_stop": token.is_stop,
                "is_punct": token.is_punct
            })
        return tokens
    
    def _extract_pos_tags(self, doc) -> List[Dict[str, str]]:
        """提取词性标注"""
        pos_tags = []
        for token in doc:
            pos_tags.append({
                "word": token.text,
                "pos": token.pos_,
                "pos_desc": self._get_pos_description(token.pos_)
            })
        return pos_tags
    
    def _get_pos_description(self, pos: str) -> str:
        """获取词性描述"""
        pos_map = {
            "NOUN": "名词",
            "VERB": "动词",
            "ADJ": "形容词",
            "ADV": "副词",
            "PRON": "代词",
            "DET": "限定词",
            "ADP": "介词",
            "CONJ": "连词",
            "NUM": "数词",
            "PART": "助词",
            "PROPN": "专有名词",
            "PUNCT": "标点",
            "SYM": "符号",
            "X": "其他"
        }
        return pos_map.get(pos, "未知")
    
    def _extract_entities(self, doc) -> List[Dict[str, str]]:
        """提取命名实体"""
        entities = []
        for ent in doc.ents:
            entities.append({
                "text": ent.text,
                "label": ent.label_,
                "label_desc": self._get_entity_description(ent.label_)
            })
        return entities
    
    def _get_entity_description(self, label: str) -> str:
        """获取实体类型描述"""
        entity_map = {
            "PER": "人名",
            "ORG": "组织",
            "GPE": "地理实体",
            "LOC": "地点",
            "DATE": "日期",
            "TIME": "时间",
            "MONEY": "货币",
            "PERCENT": "百分比",
            "ORDINAL": "序数词",
            "CARDINAL": "基数词",
            "EVENT": "事件",
            "WORK_OF_ART": "艺术品",
            "LAW": "法律",
            "LANGUAGE": "语言"
        }
        return entity_map.get(label, "未知")
    
    def _extract_noun_chunks(self, doc) -> List[str]:
        """提取名词短语"""
        return [chunk.text for chunk in doc.noun_chunks]
    
    def _extract_dependency(self, doc) -> List[Dict[str, str]]:
        """提取依存关系"""
        dependencies = []
        for token in doc:
            dependencies.append({
                "word": token.text,
                "dep": token.dep_,
                "head": token.head.text,
                "dep_desc": self._get_dep_description(token.dep_)
            })
        return dependencies
    
    def _get_dep_description(self, dep: str) -> str:
        """获取依存关系描述"""
        dep_map = {
            "ROOT": "根节点",
            "nsubj": "主语",
            "dobj": "直接宾语",
            "iobj": "间接宾语",
            "attr": "属性",
            "advmod": "状语修饰",
            "amod": "定语修饰",
            "prep": "介词依赖",
            "conj": "并列关系",
            "cc": "并列连词",
            "punct": "标点",
            "det": "限定词",
            "nmod": "名词修饰",
            "acl": "从句修饰"
        }
        return dep_map.get(dep, dep)
    
    def _detect_intent(self, doc) -> str:
        """检测意图"""
        text = doc.text
        return self._simple_detect_intent(text)
    
    def _simple_detect_intent(self, text: str) -> str:
        """简单意图检测"""
        intent_keywords = {
            "问候": ["你好", "您好", "嗨", "嗨喽", "晚上好", "早上好", "下午好"],
            "提问": ["什么", "怎么", "为什么", "如何", "哪里", "谁", "哪个"],
            "请求": ["帮我", "请", "能否", "可以", "麻烦", "希望", "想"],
            "感谢": ["谢谢", "感谢", "多谢", "辛苦了"],
            "告别": ["再见", "拜拜", "下次见", "回见"],
            "确认": ["对吗", "是吗", "是不是", "对吧"],
            "否定": ["不", "不是", "没有", "不要"]
        }
        
        for intent, keywords in intent_keywords.items():
            if any(keyword in text for keyword in keywords):
                return intent
        
        return "陈述"
    
    def _extract_keywords(self, doc) -> List[str]:
        """提取关键词"""
        keywords = []
        for token in doc:
            if token.pos_ in ["NOUN", "PROPN", "ADJ"] and not token.is_stop and not token.is_punct:
                keywords.append(token.text)
        return keywords
    
    def _simple_analysis(self, text: str) -> Dict[str, Any]:
        """简化分析（当spaCy不可用时）"""
        intent = self._simple_detect_intent(text)
        
        # 简单分词和关键词提取
        stop_words = ["的", "了", "是", "在", "和", "有", "我", "你", "他", "她", "它"]
        keywords = []
        for char in text:
            if len(char) > 1 and char not in stop_words and char.isalpha():
                keywords.append(char)
        
        return {
            "tokens": [],
            "pos_tags": [],
            "entities": [],
            "noun_chunks": [],
            "dependency": [],
            "intent": intent,
            "keywords": keywords[:10]
        }
    
    def get_sentiment(self, text: str) -> str:
        """简单情感分析"""
        positive_words = ["好", "喜欢", "爱", "棒", "高兴", "开心", "满意", "感谢", "优秀", "赞", "棒极了", "太好了"]
        negative_words = ["不好", "讨厌", "恨", "糟", "难过", "失望", "生气", "烦", "糟糕", "差", "烂", "恶心"]
        
        positive_count = sum(1 for word in positive_words if word in text)
        negative_count = sum(1 for word in negative_words if word in text)
        
        if positive_count > negative_count:
            return "positive"
        elif negative_count > positive_count:
            return "negative"
        else:
            return "neutral"
    
    def extract_relations(self, text: str) -> List[Dict[str, str]]:
        """提取关系（简化版）"""
        relations = []
        
        if self.nlp:
            try:
                doc = self.nlp(text)
                for token in doc:
                    if token.dep_ in ["nsubj", "dobj", "iobj"]:
                        relations.append({
                            "subject": token.head.text,
                            "relation": token.dep_,
                            "object": token.text
                        })
            except Exception as e:
                print(f"[spaCy处理器] 提取关系失败: {e}")
        
        return relations


# 单例实例
_spacy_processor = None

def get_spacy_processor(model_name: str = "zh_core_web_sm") -> SpaCyProcessor:
    """获取spaCy处理器单例"""
    global _spacy_processor
    if _spacy_processor is None:
        _spacy_processor = SpaCyProcessor(model_name)
    return _spacy_processor
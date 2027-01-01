# coding: utf-8
"""
会话日志系统 - ELR-SELLM持久化对话历史
功能：
- 自动保存对话历史到本地日志文件（异步，不阻塞对话）
- 支持跨会话的对话历史恢复
- 详细记录每个对话轮次的信息
- 独立线程处理日志写入，避免阻塞主对话流程
- 支持每个对话轮次创建独立日志文件
- 隐私内容检测与加密功能
- 返回加密信息给memory_logger.py
"""

import time
import json
import os
import threading
import queue
import uuid
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime

try:
    from cryptography.fernet import Fernet
    HAS_CRYPTOGRAPHY = True
except ImportError:
    HAS_CRYPTOGRAPHY = False


@dataclass
class EncryptionResult:
    """加密结果数据类"""
    encrypted: bool = False
    encryption_method: str = ""
    encrypted_fields: List[str] = None
    encryption_positions: List[Dict[str, int]] = None
    total_encrypted_bytes: int = 0
    encryption_timestamp: float = None
    
    def __post_init__(self):
        if self.encrypted_fields is None:
            self.encrypted_fields = []
        if self.encryption_positions is None:
            self.encryption_positions = []


@dataclass
class DialogueTurn:
    """对话轮次数据结构"""
    topic: str  # 当前对话相关话题
    round_number: int  # 当前对话相关话题轮次
    user_speaker: str  # 说话者（对话者）
    user_content: str  # 用户内容（原文）
    left_brain_speaker: str  # 左脑说话者
    left_brain_content: str  # 左脑输出内容（原文）
    teacher_speaker: str  # 老师说话者
    teacher_content: str  # 老师输出内容（原文）
    ai_speaker: str  # AI说话者（硅基）
    ai_content: str  # AI回应内容（最终输出）
    value_extraction: str  # 当前对话价值提炼
    key_elements: List[str]  # 关键要素
    saved_to_spindle: bool  # 是否被主轴记忆
    timestamp: float  # 时间戳
    encryption_result: EncryptionResult = None  # 加密结果
    
    def __post_init__(self):
        if self.encryption_result is None:
            self.encryption_result = EncryptionResult()


@dataclass
class LogWriteTask:
    """日志写入任务"""
    task_id: str
    log_file: str
    turn_data: Dict[str, Any]
    callback = None  # 可选的回调函数
    encryption_result: EncryptionResult = None  # 加密结果


class SessionLogger:
    """会话日志管理器 - 异步版本"""
    
    # 隐私敏感关键词列表
    PRIVACY_KEYWORDS = [
        # 个人信息
        '身份证', '身份证号', '身份证号码', 'ID card', '身份证号:',
        # 电话号码
        '手机号', '电话', '手机', '手机号:', '电话:',
        # 地址信息
        '住址', '地址', '家庭住址', '公司地址',
        # 银行信息
        '银行卡', '卡号', '银行账号', '账户', '密码', 'password',
        # 证件信息
        '护照', '驾驶证', '驾照', '车牌',
        # 医疗信息
        '病历', '病情', '诊断', '处方',
        # 财务信息
        '工资', '收入', '税', '纳税', '社保', '公积金',
        # 其他敏感信息
        '隐私', '保密', '机密', '内部资料'
    ]
    
    def __init__(self, log_dir: str = "elr_sellm_logs", separate_file_per_turn: bool = False,
                 enable_encryption: bool = False, encryption_key: str = None):
        """
        初始化会话日志管理器
        
        Args:
            log_dir: 日志目录
            separate_file_per_turn: 是否每个对话轮次创建独立日志文件
            enable_encryption: 是否启用加密功能
            encryption_key: 加密密钥（可选，不提供则自动生成）
        """
        self.log_dir = log_dir
        self.current_log_file = None
        self.dialogue_turns: List[DialogueTurn] = []
        self.current_topic = "默认话题"
        self.current_round = 0
        self.separate_file_per_turn = separate_file_per_turn  # 是否每轮独立文件
        
        # 加密相关
        self.enable_encryption = enable_encryption
        self.encryption_key = encryption_key
        self.fernet = None
        if self.enable_encryption and HAS_CRYPTOGRAPHY:
            if self.encryption_key:
                self.fernet = Fernet(self.encryption_key.encode())
            else:
                self.encryption_key = Fernet.generate_key().decode()
                self.fernet = Fernet(self.encryption_key.encode())
            print(f"[会话日志系统] 加密功能已启用，密钥: {self.encryption_key[:10]}...")
        
        # 异步日志写入相关
        self.log_queue = queue.Queue()  # 日志写入队列
        self.worker_thread = None       # 工作线程
        self.is_running = True          # 运行标志
        
        # 加密结果回调函数（用于返回给memory_logger.py）
        self.encryption_callback = None
        
        # 确保日志目录存在
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)
        
        # 创建新的日志文件（会话级）
        if not self.separate_file_per_turn:
            self._create_new_log_file()
        
        # 启动日志写入工作线程
        self._start_worker_thread()
        
        print(f"[会话日志系统] 初始化完成，日志目录: {log_dir}")
        print(f"[会话日志系统] 当前日志文件: {self.current_log_file}")
        print(f"[会话日志系统] 每轮独立文件模式: {self.separate_file_per_turn}")
        print(f"[会话日志系统] 加密功能: {'已启用' if self.enable_encryption else '已禁用'}")
        print(f"[会话日志系统] 异步日志写入线程已启动")
    
    def set_encryption_callback(self, callback):
        """
        设置加密结果回调函数
        
        Args:
            callback: 回调函数，接收参数 (log_file, encryption_result)
        """
        self.encryption_callback = callback
        print(f"[会话日志系统] 加密回调函数已设置")
    
    def _contains_privacy_content(self, text: str) -> bool:
        """
        检测文本是否包含隐私内容
        
        Args:
            text: 要检测的文本
            
        Returns:
            是否包含隐私内容
        """
        if not text:
            return False
        
        text_lower = text.lower()
        for keyword in self.PRIVACY_KEYWORDS:
            if keyword.lower() in text_lower:
                return True
        return False
    
    def _encrypt_field(self, field_name: str, field_value: str) -> Tuple[str, int, int]:
        """
        加密单个字段
        
        Args:
            field_name: 字段名称
            field_value: 字段值
            
        Returns:
            (加密后的值, 原始字节数, 加密后字节数)
        """
        if not self.fernet or not field_value:
            return field_value, 0, 0
        
        original_bytes = len(field_value.encode('utf-8'))
        encrypted_bytes = self.fernet.encrypt(field_value.encode('utf-8'))
        encrypted_value = encrypted_bytes.decode('utf-8')
        encrypted_length = len(encrypted_bytes)
        
        return encrypted_value, original_bytes, encrypted_length
    
    def _create_new_log_file(self):
        """创建新的会话日志文件"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.current_log_file = os.path.join(self.log_dir, f"elr_sellm_{timestamp}.log")
        
        # 写入日志头部信息（同步写入，只在初始化时执行一次）
        header = {
            "session_start_time": datetime.now().isoformat(),
            "system": "ELR-SELLM",
            "version": "1.0",
            "description": "ELR-SELLM会话日志",
            "async_writing": True,
            "separate_file_per_turn": self.separate_file_per_turn,
            "encryption_enabled": self.enable_encryption
        }
        
        with open(self.current_log_file, "w", encoding="utf-8") as f:
            json.dump(header, f, ensure_ascii=False)
            f.write("\n")  # 头部后换行
    
    def _create_turn_log_file(self, round_number: int) -> str:
        """为单个对话轮次创建独立日志文件"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(self.log_dir, f"elr_sellm_{timestamp}_round_{round_number}.log")
    
    def _start_worker_thread(self):
        """启动日志写入工作线程"""
        self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()
        print(f"[会话日志系统] 日志写入工作线程已启动 (Thread ID: {self.worker_thread.ident})")
    
    def _worker_loop(self):
        """工作线程主循环 - 处理日志写入队列"""
        while self.is_running:
            try:
                # 从队列获取任务（最多等待1秒）
                task = self.log_queue.get(timeout=1)
                
                if task is None:
                    # 收到停止信号
                    break
                
                # 执行日志写入
                self._write_log_task(task)
                
                # 标记任务完成（自动从队列删除）
                self.log_queue.task_done()
                
                print(f"[会话日志系统] 队列任务已完成，当前队列大小: {self.log_queue.qsize()}")
                
            except queue.Empty:
                # 队列为空，继续循环
                continue
            except Exception as e:
                print(f"[会话日志系统] 工作线程异常: {e}")
        
        print(f"[会话日志系统] 日志写入工作线程已停止")
    
    def _write_log_task(self, task: LogWriteTask):
        """执行单个日志写入任务"""
        try:
            # 追加写入日志文件
            with open(task.log_file, "a", encoding="utf-8") as f:
                json.dump(task.turn_data, f, ensure_ascii=False)
                f.write("\n")
            
            print(f"[会话日志系统] 日志写入完成: {task.task_id} -> {os.path.basename(task.log_file)}")
            
            # 执行回调（如果有）
            if task.callback:
                try:
                    task.callback(task)
                except Exception as e:
                    print(f"[会话日志系统] 回调执行失败: {e}")
                    
        except Exception as e:
            print(f"[会话日志系统] 写入日志失败: {e}")
    
    def _generate_task_id(self) -> str:
        """生成唯一的任务ID"""
        return f"task_{int(time.time() * 1000)}_{id(self) % 10000}"
    
    def set_current_topic(self, topic: str):
        """
        设置当前话题
        
        Args:
            topic: 话题名称
        """
        self.current_topic = topic
        self.current_round = 0
        print(f"[会话日志系统] 当前话题设置为: {topic}")
    
    def increment_round(self):
        """增加当前话题的轮次计数"""
        self.current_round += 1
        return self.current_round
    
    def log_dialogue_turn(
        self,
        user_content: str,
        ai_content: str,
        user_speaker: str = "对话者",
        ai_speaker: str = "硅基",
        left_brain_content: str = "",
        left_brain_speaker: str = "左脑",
        teacher_content: str = "",
        teacher_speaker: str = "Qwen老师",
        value_extraction: str = "",
        key_elements: Optional[List[str]] = None,
        saved_to_spindle: bool = False
    ) -> DialogueTurn:
        """
        记录一个对话轮次（异步写入日志，不阻塞对话）
        
        Args:
            user_content: 用户输入内容（原文）
            ai_content: AI最终回应内容（原文）
            user_speaker: 用户说话者标识
            ai_speaker: AI说话者标识
            left_brain_content: 左脑输出内容（原文）
            left_brain_speaker: 左脑说话者标识
            teacher_content: 老师输出内容（原文）
            teacher_speaker: 老师说话者标识
            value_extraction: 对话价值提炼
            key_elements: 关键要素列表
            saved_to_spindle: 是否保存到主轴记忆
            
        Returns:
            记录的对话轮次对象（包含加密结果信息）
        """
        # 增加轮次计数
        self.increment_round()
        
        # 检测并加密隐私内容
        encryption_result, encrypted_fields = self._process_privacy_encryption(
            user_content=user_content,
            ai_content=ai_content,
            left_brain_content=left_brain_content,
            teacher_content=teacher_content
        )
        
        # 创建对话轮次（包含所有输出原文和加密结果）
        turn = DialogueTurn(
            topic=self.current_topic,
            round_number=self.current_round,
            user_speaker=user_speaker,
            user_content=encrypted_fields.get('user_content', user_content),
            left_brain_speaker=left_brain_speaker,
            left_brain_content=encrypted_fields.get('left_brain_content', left_brain_content),
            teacher_speaker=teacher_speaker,
            teacher_content=encrypted_fields.get('teacher_content', teacher_content),
            ai_speaker=ai_speaker,
            ai_content=encrypted_fields.get('ai_content', ai_content),
            value_extraction=value_extraction,
            key_elements=key_elements or [],
            saved_to_spindle=saved_to_spindle,
            timestamp=time.time(),
            encryption_result=encryption_result
        )
        
        # 保存到内存列表（同步）
        self.dialogue_turns.append(turn)
        
        # 准备日志数据
        turn_dict = asdict(turn)
        turn_dict["timestamp_formatted"] = datetime.fromtimestamp(turn.timestamp).isoformat()
        turn_dict["encryption_result"] = asdict(encryption_result)
        
        # 确定日志文件
        if self.separate_file_per_turn:
            # 每个对话轮次创建独立日志文件
            log_file = self._create_turn_log_file(self.current_round)
        else:
            # 所有对话写入同一个会话日志文件
            log_file = self.current_log_file
        
        # 创建日志写入任务并放入队列（异步）
        task = LogWriteTask(
            task_id=self._generate_task_id(),
            log_file=log_file,
            turn_data=turn_dict,
            encryption_result=encryption_result
        )
        
        self.log_queue.put(task)
        
        # 调用回调函数，将日志信息和加密信息返回给memory_logger.py
        # 无论是否加密都调用，确保memory_logger总是能收到通知
        if self.encryption_callback:
            try:
                self.encryption_callback(log_file, encryption_result, turn_dict)
            except Exception as e:
                print(f"[会话日志系统] 加密回调执行失败: {e}")
        
        print(f"[会话日志系统] 已记录对话轮次 {self.current_round} (话题: {self.current_topic})")
        print(f"[会话日志系统] 日志文件: {os.path.basename(log_file)}")
        print(f"[会话日志系统] 加密状态: {'已加密' if encryption_result.encrypted else '未加密'}")
        if encryption_result.encrypted:
            print(f"[会话日志系统] 加密字段: {', '.join(encryption_result.encrypted_fields)}")
            print(f"[会话日志系统] 加密字节: {encryption_result.total_encrypted_bytes} bytes")
        print(f"[会话日志系统] 日志任务已加入队列，当前队列大小: {self.log_queue.qsize()}")
        
        return turn
    
    def _process_privacy_encryption(self, **fields) -> Tuple[EncryptionResult, Dict[str, str]]:
        """
        处理隐私内容加密
        
        Args:
            fields: 需要检测的字段（键值对）
            
        Returns:
            (加密结果, 加密后的字段值)
        """
        encryption_result = EncryptionResult()
        encrypted_fields = {}
        
        if not self.enable_encryption:
            return encryption_result, encrypted_fields
        
        total_encrypted_bytes = 0
        encryption_positions = []
        encrypted_field_names = []
        current_byte_pos = 0
        
        for field_name, field_value in fields.items():
            if self._contains_privacy_content(field_value):
                # 需要加密该字段
                encrypted_value, original_bytes, encrypted_length = self._encrypt_field(field_name, field_value)
                
                encrypted_fields[field_name] = encrypted_value
                
                if original_bytes > 0:
                    encrypted_field_names.append(field_name)
                    encryption_positions.append({
                        'field': field_name,
                        'start': current_byte_pos,
                        'end': current_byte_pos + encrypted_length,
                        'bytes': encrypted_length
                    })
                    total_encrypted_bytes += encrypted_length
                
            current_byte_pos += len(str(field_value).encode('utf-8')) + 10  # +10 for field separator
        
        if encrypted_field_names:
            encryption_result.encrypted = True
            encryption_result.encryption_method = "AES-GCM"
            encryption_result.encrypted_fields = encrypted_field_names
            encryption_result.encryption_positions = encryption_positions
            encryption_result.total_encrypted_bytes = total_encrypted_bytes
            encryption_result.encryption_timestamp = time.time()
        
        return encryption_result, encrypted_fields
    
    def get_queue_size(self) -> int:
        """获取当前日志队列大小"""
        return self.log_queue.qsize()
    
    def wait_for_queue_empty(self, timeout: float = 30.0) -> bool:
        """
        等待日志队列为空（在关闭会话前调用）
        
        Args:
            timeout: 最大等待时间（秒）
        
        Returns:
            是否在超时前队列为空
        """
        start_time = time.time()
        while self.log_queue.qsize() > 0:
            if time.time() - start_time > timeout:
                print(f"[会话日志系统] 等待队列为空超时，剩余任务数: {self.log_queue.qsize()}")
                return False
            time.sleep(0.1)
        
        print(f"[会话日志系统] 日志队列已清空")
        return True
    
    def stop(self):
        """停止日志系统"""
        self.is_running = False
        
        # 发送停止信号到队列
        if self.log_queue is not None:
            self.log_queue.put(None)
        
        # 等待工作线程结束
        if self.worker_thread is not None and self.worker_thread.is_alive():
            self.worker_thread.join(timeout=5)
        
        print("[会话日志系统] 已停止")
    
    def get_all_turns(self) -> List[DialogueTurn]:
        """获取所有对话轮次"""
        return self.dialogue_turns
    
    def get_turns_by_topic(self, topic: str) -> List[DialogueTurn]:
        """
        按话题获取对话轮次
        
        Args:
            topic: 话题名称
            
        Returns:
            该话题的对话轮次列表
        """
        return [turn for turn in self.dialogue_turns if turn.topic == topic]
    
    def get_recent_turns(self, count: int = 10) -> List[DialogueTurn]:
        """
        获取最近的对话轮次
        
        Args:
            count: 获取数量
            
        Returns:
            最近的对话轮次列表
        """
        return self.dialogue_turns[-count:] if self.dialogue_turns else []
    
    def load_session_log(self, log_file_path: str) -> bool:
        """
        加载会话日志文件
        
        Args:
            log_file_path: 日志文件路径
            
        Returns:
            是否加载成功
        """
        try:
            if not os.path.exists(log_file_path):
                print(f"[会话日志系统] 日志文件不存在: {log_file_path}")
                return False
            
            self.dialogue_turns = []
            
            with open(log_file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
                
                # 第一行是头部，跳过
                if len(lines) > 1:
                    for line in lines[1:]:
                        line = line.strip()
                        if line:
                            turn_data = json.loads(line)
                            # 创建对话轮次对象（不包含格式化的时间戳）
                            turn_data.pop("timestamp_formatted", None)
                            turn = DialogueTurn(**turn_data)
                            self.dialogue_turns.append(turn)
            
            # 更新当前话题和轮次
            if self.dialogue_turns:
                last_turn = self.dialogue_turns[-1]
                self.current_topic = last_turn.topic
                self.current_round = last_turn.round_number
            
            self.current_log_file = log_file_path
            print(f"[会话日志系统] 成功加载日志: {log_file_path}")
            print(f"[会话日志系统] 已加载 {len(self.dialogue_turns)} 轮对话")
            return True
            
        except Exception as e:
            print(f"[会话日志系统] 加载日志失败: {e}")
            return False
    
    def list_available_logs(self) -> List[str]:
        """
        列出可用的日志文件
        
        Returns:
            日志文件路径列表
        """
        if not os.path.exists(self.log_dir):
            return []
        
        log_files = []
        for filename in os.listdir(self.log_dir):
            if filename.startswith("elr_sellm_") and filename.endswith(".log"):
                log_files.append(os.path.join(self.log_dir, filename))
        
        # 按修改时间排序（最新的在前）
        log_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
        return log_files
    
    def export_to_json(self, output_file: str) -> bool:
        """
        导出会话日志到JSON文件
        
        Args:
            output_file: 输出文件路径
            
        Returns:
            是否导出成功
        """
        try:
            export_data = {
                "session_info": {
                    "log_file": self.current_log_file,
                    "total_turns": len(self.dialogue_turns),
                    "export_time": datetime.now().isoformat(),
                    "queue_size_at_export": self.log_queue.qsize(),
                    "separate_file_per_turn": self.separate_file_per_turn
                },
                "dialogue_turns": [asdict(turn) for turn in self.dialogue_turns]
            }
            
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(export_data, f, ensure_ascii=False, indent=2)
            
            print(f"[会话日志系统] 成功导出到: {output_file}")
            return True
        except Exception as e:
            print(f"[会话日志系统] 导出失败: {e}")
            return False
    
    def get_session_summary(self) -> Dict[str, Any]:
        """
        获取会话摘要
        
        Returns:
            会话摘要字典
        """
        topics = set()
        for turn in self.dialogue_turns:
            topics.add(turn.topic)
        
        return {
            "total_turns": len(self.dialogue_turns),
            "total_topics": len(topics),
            "topics": list(topics),
            "current_topic": self.current_topic,
            "current_round": self.current_round,
            "spindle_saved_count": sum(1 for turn in self.dialogue_turns if turn.saved_to_spindle),
            "log_file": self.current_log_file,
            "pending_writes": self.log_queue.qsize(),
            "separate_file_per_turn": self.separate_file_per_turn
        }


# 全局会话日志管理器实例
_global_logger: Optional[SessionLogger] = None


def get_global_session_logger(log_dir: str = "elr_sellm_logs", separate_file_per_turn: bool = False,
                              enable_encryption: bool = False, encryption_key: str = None) -> SessionLogger:
    """
    获取全局会话日志管理器实例
    
    Args:
        log_dir: 日志目录
        separate_file_per_turn: 是否每个对话轮次创建独立日志文件
        enable_encryption: 是否启用隐私内容加密
        encryption_key: 加密密钥（可选，不提供则自动生成）
        
    Returns:
        会话日志管理器实例
    """
    global _global_logger
    if _global_logger is None:
        _global_logger = SessionLogger(
            log_dir=log_dir,
            separate_file_per_turn=separate_file_per_turn,
            enable_encryption=enable_encryption,
            encryption_key=encryption_key
        )
    return _global_logger


def shutdown_session_logger():
    """关闭全局会话日志管理器"""
    global _global_logger
    if _global_logger is not None:
        _global_logger.stop()
        _global_logger = None
        print("[会话日志系统] 全局实例已关闭")


def set_global_encryption_callback(callback):
    """
    设置全局会话日志管理器的加密回调函数
    
    Args:
        callback: 回调函数，接收参数 (log_file, encryption_result)
    """
    global _global_logger
    if _global_logger is not None:
        _global_logger.set_encryption_callback(callback)

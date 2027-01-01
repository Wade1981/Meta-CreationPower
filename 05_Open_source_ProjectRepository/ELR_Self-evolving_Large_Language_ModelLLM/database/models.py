from sqlalchemy import Column, Integer, String, Text, Float, DateTime, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()

class Feedback(Base):
    __tablename__ = 'feedback'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(String(64), unique=True, nullable=False)
    feedback_type = Column(String(32), nullable=False)
    rating = Column(Integer, nullable=False)
    comment = Column(Text)
    timestamp = Column(DateTime, default=datetime.now)
    
    def __repr__(self):
        return f"<Feedback(request_id='{self.request_id}', rating={self.rating})>"

class GenerationRequest(Base):
    __tablename__ = 'generation_requests'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(String(64), unique=True, nullable=False)
    prompt = Column(Text, nullable=False)
    max_length = Column(Integer, default=100)
    temperature = Column(Float, default=0.7)
    top_p = Column(Float, default=0.9)
    num_return_sequences = Column(Integer, default=1)
    response = Column(Text)
    status = Column(String(32), default='pending')
    timestamp = Column(DateTime, default=datetime.now)
    
    def __repr__(self):
        return f"<GenerationRequest(request_id='{self.request_id}', status='{self.status}')>"

class ChatMessage(Base):
    __tablename__ = 'chat_messages'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(String(64), nullable=False)
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.now)
    
    def __repr__(self):
        return f"<ChatMessage(conversation_id='{self.conversation_id}', role='{self.role}')>"

class ModelInstance(Base):
    __tablename__ = 'model_instances'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    model_name = Column(String(128), nullable=False)
    status = Column(String(32), default='unloaded')
    quantization = Column(String(16))
    load_time = Column(DateTime)
    unload_time = Column(DateTime)
    memory_usage = Column(JSON)
    
    def __repr__(self):
        return f"<ModelInstance(model_name='{self.model_name}', status='{self.status}')>"

class IterationRecord(Base):
    __tablename__ = 'iteration_records'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    iteration_number = Column(Integer, nullable=False)
    target = Column(String(64))
    action = Column(Text)
    status = Column(String(32), default='pending')
    result = Column(JSON)
    timestamp = Column(DateTime, default=datetime.now)
    
    def __repr__(self):
        return f"<IterationRecord(iteration_number={self.iteration_number}, target='{self.target}')>"

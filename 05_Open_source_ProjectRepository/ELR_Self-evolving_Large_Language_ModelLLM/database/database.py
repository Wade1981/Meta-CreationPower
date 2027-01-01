from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from database.models import Base, Feedback, GenerationRequest, ChatMessage, ModelInstance, IterationRecord
from typing import Optional, List, Dict, Any
import os

class DatabaseManager:
    def __init__(self, db_path: str = "./data/example_db.sqlite"):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(self.engine)
        Session = sessionmaker(bind=self.engine)
        self.session = Session()
    
    def add_feedback(self, request_id: str, feedback_type: str, rating: int, comment: Optional[str] = None) -> bool:
        try:
            feedback = Feedback(
                request_id=request_id,
                feedback_type=feedback_type,
                rating=rating,
                comment=comment
            )
            self.session.add(feedback)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            return False
    
    def get_feedback_by_request_id(self, request_id: str) -> Optional[Feedback]:
        return self.session.query(Feedback).filter_by(request_id=request_id).first()
    
    def get_all_feedback(self) -> List[Feedback]:
        return self.session.query(Feedback).all()
    
    def get_feedback_by_type(self, feedback_type: str) -> List[Feedback]:
        return self.session.query(Feedback).filter_by(feedback_type=feedback_type).all()
    
    def add_generation_request(self, request_id: str, prompt: str, max_length: int = 100,
                               temperature: float = 0.7, top_p: float = 0.9, 
                               num_return_sequences: int = 1) -> bool:
        try:
            request = GenerationRequest(
                request_id=request_id,
                prompt=prompt,
                max_length=max_length,
                temperature=temperature,
                top_p=top_p,
                num_return_sequences=num_return_sequences
            )
            self.session.add(request)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            return False
    
    def update_generation_response(self, request_id: str, response: str, status: str = 'completed') -> bool:
        try:
            request = self.session.query(GenerationRequest).filter_by(request_id=request_id).first()
            if request:
                request.response = response
                request.status = status
                self.session.commit()
                return True
            return False
        except Exception as e:
            self.session.rollback()
            return False
    
    def add_chat_message(self, conversation_id: str, role: str, content: str) -> bool:
        try:
            message = ChatMessage(
                conversation_id=conversation_id,
                role=role,
                content=content
            )
            self.session.add(message)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            return False
    
    def get_chat_history(self, conversation_id: str) -> List[ChatMessage]:
        return self.session.query(ChatMessage)\
            .filter_by(conversation_id=conversation_id)\
            .order_by(ChatMessage.timestamp)\
            .all()
    
    def add_model_instance(self, model_name: str, quantization: Optional[str] = None) -> bool:
        try:
            instance = ModelInstance(
                model_name=model_name,
                quantization=quantization,
                status='loaded',
                load_time=__import__('datetime').datetime.now()
            )
            self.session.add(instance)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            return False
    
    def update_model_instance(self, model_name: str, status: str, memory_usage: Optional[Dict[str, Any]] = None) -> bool:
        try:
            instance = self.session.query(ModelInstance)\
                .filter_by(model_name=model_name, status='loaded')\
                .order_by(ModelInstance.load_time.desc())\
                .first()
            if instance:
                instance.status = status
                if status == 'unloaded':
                    instance.unload_time = __import__('datetime').datetime.now()
                if memory_usage:
                    instance.memory_usage = memory_usage
                self.session.commit()
                return True
            return False
        except Exception as e:
            self.session.rollback()
            return False
    
    def add_iteration_record(self, iteration_number: int, target: str, action: str) -> bool:
        try:
            record = IterationRecord(
                iteration_number=iteration_number,
                target=target,
                action=action
            )
            self.session.add(record)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            return False
    
    def update_iteration_record(self, iteration_number: int, status: str, result: Optional[Dict[str, Any]] = None) -> bool:
        try:
            record = self.session.query(IterationRecord)\
                .filter_by(iteration_number=iteration_number)\
                .first()
            if record:
                record.status = status
                if result:
                    record.result = result
                self.session.commit()
                return True
            return False
        except Exception as e:
            self.session.rollback()
            return False
    
    def get_iteration_records(self) -> List[IterationRecord]:
        return self.session.query(IterationRecord)\
            .order_by(IterationRecord.iteration_number)\
            .all()
    
    def close(self):
        self.session.close()

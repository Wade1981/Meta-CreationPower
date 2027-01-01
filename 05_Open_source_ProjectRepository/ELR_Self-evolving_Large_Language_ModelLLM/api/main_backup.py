from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import uvicorn
import logging
import json
import os
import sys
import uuid

# 添加镜像支持（仅当高级模式时）
if "HF_ENDPOINT" not in os.environ:
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

# 添加父目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from model.model import ELRSELLM
from model.hybrid_router import HybridRouter, ModeStrategy
from database.database import DatabaseManager

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="ELR-SELLM API", version="2.0.0", description="ELR-SELLM: Self-Evolving LLM (with Native Mode)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

model_instance = None
hybrid_router = None
db_manager = DatabaseManager()

# 请求模型定义
class GenerateRequest(BaseModel):
    prompt: str
    max_length: Optional[int] = 100
    temperature: Optional[float] = 0.7
    top_p: Optional[float] = 0.9
    num_return_sequences: Optional[int] = 1

class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str
    max_length: Optional[int] = 256
    temperature: Optional[float] = 0.7
    top_p: Optional[float] = 0.9

class FeedbackRequest(BaseModel):
    request_id: str
    feedback_type: str
    rating: int
    comment: Optional[str] = None

class ModelStatus(BaseModel):
    is_loaded: bool
    mode: Optional[str] = None
    memory_usage: Optional[Dict[str, Any]] = None

class IterationRequest(BaseModel):
    targets: Optional[List[str]] = None


@app.on_event("startup")
async def startup_event():
    global model_instance, hybrid_router, db_manager
    
    logger.info("Starting ELR-SELLM service...")
    
    # Initialize hybrid router - default to native mode for better stability
    hybrid_router = HybridRouter(strategy=ModeStrategy.NATIVE)
    hybrid_router.load_models(native_only=True)
    
    # Keep backward compatibility
    model_instance = hybrid_router.native_model if hybrid_router.native_loaded else None
    db_manager = DatabaseManager()
    logger.info("Service started successfully (Native Mode)")

@app.on_event("shutdown")
async def shutdown_event():
    if hybrid_router:
        hybrid_router.unload()
    if model_instance:
        model_instance.unload()
    if db_manager:
        db_manager.close()
    logger.info("Service shutdown complete")

@app.get("/api/v1/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy", 
        "service": "ELR-SELLM", 
        "version": "2.0.0",
        "modes": {
            "native": "available",
            "advanced": "available" if model_instance._has_advanced else "not available"
        }
    }

@app.get("/api/v1/model/status", tags=["Model"])
async def get_model_status():
    if not model_instance:
        return {"is_loaded": False}
    
    status = ModelStatus(
        is_loaded=model_instance.is_loaded,
        mode=model_instance.current_mode,
        memory_usage=model_instance.get_memory_usage() if model_instance.is_loaded else None
    )
    return status.dict()

@app.get("/api/v1/model/progress", tags=["Model"])
async def get_load_progress():
    """获取模型加载进度"""
    if not model_instance:
        raise HTTPException(status_code=500, detail="Model instance not initialized")
    
    return model_instance.get_progress()

@app.post("/api/v1/model/load", tags=["Model"])
async def load_model(
    background_tasks: BackgroundTasks, 
    model_name: Optional[str] = None, 
    load_in_8bit: bool = True,
    mode: str = "auto"
):
    """加载模型 - 支持原生模式和高级模式"""
    if not model_instance:
        raise HTTPException(status_code=500, detail="Model instance not initialized")
    
    # 检查模型是否已加载
    if model_instance.is_loaded:
        return {"message": f"Model already loaded", "status": "already_loaded", "mode": model_instance.current_mode}
    
    # 检查是否正在加载
    current_progress = model_instance.get_progress()
    if current_progress["status"] in ["downloading", "initializing", "loading"]:
        return {"message": "Model loading already in progress", "status": "loading", "progress": current_progress}
    
    # 如果需要切换模式
    if mode != "auto" and mode != model_instance.current_mode:
        logger.info(f"Switching to {mode} mode")
        model_instance.mode = mode
        model_instance._init_mode()
    
    # 后台加载模型
    def load_task():
        try:
            success = model_instance.load(model_name=model_name, load_in_8bit=load_in_8bit)
            if success:
                db_manager.add_model_instance(model_name or "native-model", "native" if model_instance.current_mode == "native" else "8-bit" if load_in_8bit else None)
        except Exception as e:
            logger.error(f"Error loading model: {str(e)}")
    
    background_tasks.add_task(load_task)
    
    return {
        "message": f"Model loading started (mode: {model_instance.current_mode})",
        "status": "started",
        "mode": model_instance.current_mode,
        "progress_endpoint": "/api/v1/model/progress"
    }

@app.post("/api/v1/model/unload", tags=["Model"])
async def unload_model():
    if not model_instance:
        raise HTTPException(status_code=500, detail="Model instance not initialized")
    
    model_instance.unload()
    return {"message": "Model unloaded successfully"}

@app.post("/api/v1/generate", tags=["Generation"])
async def generate_text(request: GenerateRequest):
    if not model_instance or not model_instance.is_loaded:
        raise HTTPException(status_code=400, detail="Model not loaded. Call /api/v1/model/load first")
    
    request_id = str(uuid.uuid4())
    
    try:
        db_manager.add_generation_request(
            request_id=request_id,
            prompt=request.prompt,
            max_length=request.max_length,
            temperature=request.temperature,
            top_p=request.top_p,
            num_return_sequences=request.num_return_sequences
        )
        
        results = model_instance.generate(
            prompt=request.prompt,
            max_length=request.max_length,
            temperature=request.temperature,
            top_p=request.top_p,
            num_return_sequences=request.num_return_sequences
        )
        
        db_manager.update_generation_response(request_id=request_id, response=str(results))
        
        return {"request_id": request_id, "results": results, "count": len(results), "mode": model_instance.current_mode}
    except Exception as e:
        logger.error(f"Generation error: {str(e)}")
        db_manager.update_generation_response(request_id=request_id, response="", status='failed')
        raise HTTPException(status_code=500, detail=f"Generation failed: {str(e)}")

@app.post("/api/v1/chat", tags=["Chat"])
async def chat(request: ChatRequest):
    if not model_instance or not model_instance.is_loaded:
        raise HTTPException(status_code=400, detail="Model not loaded. Call /api/v1/model/load first")
    
    conversation_id = request.conversation_id or str(uuid.uuid4())
    
    try:
        db_manager.add_chat_message(conversation_id=conversation_id, role='user', content=request.message)
        
        history = db_manager.get_chat_history(conversation_id)
        messages = [{"role": m.role, "content": m.content} for m in history]
        
        response = model_instance.chat(
            messages=messages,
            max_length=request.max_length,
            temperature=request.temperature,
            top_p=request.top_p
        )
        
        db_manager.add_chat_message(conversation_id=conversation_id, role='assistant', content=response)
        
        return {"conversation_id": conversation_id, "response": response, "mode": model_instance.current_mode}
    except Exception as e:
        logger.error(f"Chat error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Chat failed: {str(e)}")

@app.get("/api/v1/chat/history/{conversation_id}", tags=["Chat"])
async def get_chat_history(conversation_id: str):
    try:
        history = db_manager.get_chat_history(conversation_id)
        messages = [{"role": m.role, "content": m.content, "timestamp": m.timestamp.isoformat()} for m in history]
        return {"conversation_id": conversation_id, "messages": messages}
    except Exception as e:
        logger.error(f"Get chat history error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get chat history: {str(e)}")

@app.post("/api/v1/feedback", tags=["Feedback"])
async def submit_feedback(request: FeedbackRequest):
    success = db_manager.add_feedback(
        request_id=request.request_id,
        feedback_type=request.feedback_type,
        rating=request.rating,
        comment=request.comment
    )
    
    if success:
        return {"message": "Feedback received successfully", "request_id": request.request_id}
    else:
        raise HTTPException(status_code=500, detail="Failed to save feedback")

@app.get("/api/v1/feedback", tags=["Feedback"])
async def get_feedback(feedback_type: Optional[str] = None):
    try:
        if feedback_type:
            feedback_list = db_manager.get_feedback_by_type(feedback_type)
        else:
            feedback_list = db_manager.get_all_feedback()
        
        results = [
            {
                "request_id": f.request_id,
                "feedback_type": f.feedback_type,
                "rating": f.rating,
                "comment": f.comment,
                "timestamp": f.timestamp.isoformat()
            } for f in feedback_list
        ]
        return {"feedback": results, "count": len(results)}
    except Exception as e:
        logger.error(f"Get feedback error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get feedback: {str(e)}")

@app.get("/api/v1/iteration/plan", tags=["Iteration"])
async def get_iteration_plan():
    try:
        feedback_list = db_manager.get_all_feedback()
        if not feedback_list:
            return {"status": "no_data", "message": "Insufficient feedback data for optimization"}
        
        total = len(feedback_list)
        avg_rating = sum(f.rating for f in feedback_list) / total
        positive_ratio = sum(1 for f in feedback_list if f.rating >= 4) / total if total > 0 else 0
        negative_ratio = sum(1 for f in feedback_list if f.rating <= 2) / total if total > 0 else 0
        
        plan = {
            "analysis": {
                "total_feedback": total,
                "average_rating": round(avg_rating, 2),
                "positive_ratio": round(positive_ratio, 2),
                "negative_ratio": round(negative_ratio, 2)
            },
            "optimization_targets": [],
            "recommendations": []
        }
        
        if avg_rating < 3.0:
            plan["optimization_targets"].append("model_performance")
            plan["recommendations"].append("Consider model fine-tuning with higher quality training data")
        
        if negative_ratio > 0.3:
            plan["optimization_targets"].append("output_quality")
            plan["recommendations"].append("Review and improve prompt engineering strategies")
        
        if not plan["optimization_targets"]:
            plan["status"] = "optimal"
            plan["message"] = "Current performance is within acceptable range"
        else:
            plan["status"] = "optimization_needed"
        
        return plan
    except Exception as e:
        logger.error(f"Get iteration plan error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to generate iteration plan: {str(e)}")

@app.post("/api/v1/iteration/execute", tags=["Iteration"])
async def execute_iteration(request: IterationRequest):
    targets = request.targets or ["model_performance", "output_quality"]
    
    try:
        iteration_number = len(db_manager.get_iteration_records()) + 1
        
        results = {
            "iteration_number": iteration_number,
            "targets": targets,
            "executed": [],
            "skipped": [],
            "results": {}
        }
        
        for target in targets:
            action = ""
            if target == "model_performance":
                action = "Scheduled model fine-tuning with enhanced dataset"
            elif target == "output_quality":
                action = "Review and update prompt templates"
            elif target == "trend_reversal":
                action = "Analyze recent changes and implement corrective measures"
            else:
                results["skipped"].append(target)
                results["results"][target] = {"status": "unknown_target", "message": f"Unknown optimization target: {target}"}
                continue
            
            db_manager.add_iteration_record(iteration_number, target, action)
            results["executed"].append(target)
            results["results"][target] = {"status": "pending", "action": action}
        
        return results
    except Exception as e:
        logger.error(f"Execute iteration error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to execute iteration: {str(e)}")

@app.get("/api/v1/iteration/records", tags=["Iteration"])
async def get_iteration_records():
    try:
        records = db_manager.get_iteration_records()
        results = [
            {
                "iteration_number": r.iteration_number,
                "target": r.target,
                "action": r.action,
                "status": r.status,
                "result": r.result,
                "timestamp": r.timestamp.isoformat()
            } for r in records
        ]
        return {"records": results, "count": len(results)}
    except Exception as e:
        logger.error(f"Get iteration records error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get iteration records: {str(e)}")

@app.get("/api/v1/config", tags=["Config"])
async def get_config():
    config_path = "./model_properties.json"
    if os.path.exists(config_path):
        with open(config_path, "r") as f:
            config = json.load(f)
        return config
    else:
        return {"native_mode": True, "advanced_mode": model_instance._has_advanced if model_instance else False}


# ==================== 混合模式 API ====================

@app.get("/api/v1/hybrid/status", tags=["Hybrid"])
async def get_hybrid_status():
    """获取协同模式状态"""
    if not hybrid_router:
        raise HTTPException(status_code=500, detail="Hybrid router not initialized")
    
    return hybrid_router.get_stats()


@app.post("/api/v1/hybrid/generate", tags=["Hybrid"])
async def hybrid_generate(request: GenerateRequest):
    """协同模式生成文本"""
    if not hybrid_router:
        raise HTTPException(status_code=500, detail="Hybrid router not initialized")
    
    request_id = str(uuid.uuid4())
    
    try:
        db_manager.add_generation_request(
            request_id=request_id,
            prompt=request.prompt,
            max_length=request.max_length,
            temperature=request.temperature,
            top_p=request.top_p,
            num_return_sequences=request.num_return_sequences
        )
        
        results = hybrid_router.generate(
            prompt=request.prompt,
            max_length=request.max_length,
            temperature=request.temperature,
            top_p=request.top_p,
            num_return_sequences=request.num_return_sequences
        )
        
        db_manager.update_generation_response(request_id=request_id, response=str(results))
        
        stats = hybrid_router.get_stats()
        
        return {
            "request_id": request_id,
            "results": results,
            "count": len(results),
            "strategy": stats["strategy"],
            "used_mode": "native" if stats["stats"]["native_requests"] > stats["stats"]["advanced_requests"] else "advanced"
        }
    except Exception as e:
        logger.error(f"Hybrid generation error: {str(e)}")
        db_manager.update_generation_response(request_id=request_id, response="", status='failed')
        raise HTTPException(status_code=500, detail=f"Hybrid generation failed: {str(e)}")


@app.post("/api/v1/hybrid/chat", tags=["Hybrid"])
async def hybrid_chat(request: ChatRequest):
    """协同模式对话"""
    if not hybrid_router:
        raise HTTPException(status_code=500, detail="Hybrid router not initialized")
    
    conversation_id = request.conversation_id or str(uuid.uuid4())
    
    try:
        db_manager.add_chat_message(conversation_id=conversation_id, role='user', content=request.message)
        
        history = db_manager.get_chat_history(conversation_id)
        messages = [{"role": m.role, "content": m.content} for m in history]
        
        response = hybrid_router.chat(
            messages=messages,
            max_length=request.max_length,
            temperature=request.temperature,
            top_p=request.top_p
        )
        
        db_manager.add_chat_message(conversation_id=conversation_id, role='assistant', content=response)
        
        stats = hybrid_router.get_stats()
        
        return {
            "conversation_id": conversation_id,
            "response": response,
            "strategy": stats["strategy"],
            "used_mode": "native" if stats["stats"]["native_requests"] > stats["stats"]["advanced_requests"] else "advanced"
        }
    except Exception as e:
        logger.error(f"Hybrid chat error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Hybrid chat failed: {str(e)}")


@app.post("/api/v1/hybrid/set-strategy", tags=["Hybrid"])
async def set_hybrid_strategy(strategy: str = "auto"):
    """设置协同策略"""
    if not hybrid_router:
        raise HTTPException(status_code=500, detail="Hybrid router not initialized")
    
    valid_strategies = ["auto", "native", "advanced", "hybrid", "fallback"]
    
    if strategy not in valid_strategies:
        raise HTTPException(status_code=400, detail=f"Invalid strategy. Valid options: {valid_strategies}")
    
    hybrid_router.strategy = ModeStrategy(strategy)
    return {"success": True, "strategy": strategy}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8085, workers=1)

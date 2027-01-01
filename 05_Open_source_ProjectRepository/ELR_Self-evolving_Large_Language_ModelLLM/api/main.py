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

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from model.model import ELRSELLM
from database.database import DatabaseManager

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="ELR-SELLM API", version="2.0.0", description="ELR-SELLM - Native Mode")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

model_instance = None
db_manager = DatabaseManager()

# Request models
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

class IterationRequest(BaseModel):
    targets: Optional[List[str]] = None


@app.on_event("startup")
async def startup_event():
    global model_instance, db_manager
    
    logger.info("Starting ELR-SELLM service...")
    
    # Load native mode model directly
    model_instance = ELRSELLM(device="cpu", mode="native")
    model_instance.load()
    db_manager = DatabaseManager()
    logger.info("Service started successfully (Native Mode)")


@app.on_event("shutdown")
async def shutdown_event():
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
        "mode": "native"
    }


@app.get("/api/v1/model/status", tags=["Model"])
async def get_model_status():
    if not model_instance:
        return {"is_loaded": False}
    
    return {
        "is_loaded": model_instance.is_loaded,
        "mode": "native"
    }


@app.get("/api/v1/model/progress", tags=["Model"])
async def get_load_progress():
    if not model_instance:
        raise HTTPException(status_code=500, detail="Model instance not initialized")
    
    return model_instance.get_progress()


@app.post("/api/v1/model/load", tags=["Model"])
async def load_model():
    if not model_instance:
        raise HTTPException(status_code=500, detail="Model instance not initialized")
    
    if model_instance.is_loaded:
        return {"message": "Model already loaded", "status": "already_loaded"}
    
    def load_task():
        try:
            model_instance.load()
        except Exception as e:
            logger.error(f"Error loading model: {str(e)}")
    
    background_tasks = BackgroundTasks()
    background_tasks.add_task(load_task)
    
    return {
        "message": "Model loading started",
        "status": "started",
        "mode": "native"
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
        
        return {
            "request_id": request_id,
            "results": results,
            "count": len(results),
            "mode": "native"
        }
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
        
        return {
            "conversation_id": conversation_id,
            "response": response,
            "mode": "native"
        }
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
        
        plan = {
            "analysis": {
                "total_feedback": total,
                "average_rating": round(avg_rating, 2)
            },
            "optimization_targets": [],
            "recommendations": []
        }
        
        if avg_rating < 3.0:
            plan["optimization_targets"].append("model_performance")
            plan["recommendations"].append("Consider expanding training data")
        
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
                action = "Expand training data"
            elif target == "output_quality":
                action = "Update response templates"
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
    return {"native_mode": True, "mode": "native"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8085, workers=1)

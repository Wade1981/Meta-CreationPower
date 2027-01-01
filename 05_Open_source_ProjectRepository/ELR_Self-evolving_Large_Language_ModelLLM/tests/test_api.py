import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)

class TestAPI:
    def test_health_check(self):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
        assert response.json()["service"] == "ELR-SELLM"
    
    def test_model_status(self):
        response = client.get("/api/v1/model/status")
        assert response.status_code == 200
        assert "is_loaded" in response.json()
    
    def test_config(self):
        response = client.get("/api/v1/config")
        assert response.status_code == 200
        assert "model_name" in response.json()
    
    def test_generate_without_model(self):
        response = client.post(
            "/api/v1/generate",
            json={"prompt": "Hello"}
        )
        assert response.status_code == 400
        assert "Model not loaded" in response.json()["detail"]
    
    def test_chat_without_model(self):
        response = client.post(
            "/api/v1/chat",
            json={"message": "Hello"}
        )
        assert response.status_code == 400
        assert "Model not loaded" in response.json()["detail"]
    
    def test_feedback_submit(self):
        response = client.post(
            "/api/v1/feedback",
            json={
                "request_id": "test-123",
                "feedback_type": "test",
                "rating": 5,
                "comment": "Test feedback"
            }
        )
        assert response.status_code == 200
        assert response.json()["message"] == "Feedback received successfully"
    
    def test_feedback_get(self):
        response = client.get("/api/v1/feedback")
        assert response.status_code == 200
        assert "feedback" in response.json()
        assert "count" in response.json()
    
    def test_iteration_plan(self):
        response = client.get("/api/v1/iteration/plan")
        assert response.status_code == 200
        assert "analysis" in response.json()
        assert "optimization_targets" in response.json()
    
    def test_iteration_execute(self):
        response = client.post(
            "/api/v1/iteration/execute",
            json={"targets": ["model_performance"]}
        )
        assert response.status_code == 200
        assert "iteration_number" in response.json()
        assert "executed" in response.json()

if __name__ == "__main__":
    pytest.main([__file__, "-v"])

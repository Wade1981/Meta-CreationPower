import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from model.model import ELRSELLM

class TestELRSELLM:
    @pytest.fixture
    def model(self):
        return ELRSELLM(device="cpu")
    
    def test_initialization(self, model):
        assert model is not None
        assert model.device == "cpu"
        assert model.is_loaded == False
        assert model.model is None
        assert model.tokenizer is None
    
    def test_load_model(self, model):
        success = model.load(model_name="distilgpt2", load_in_8bit=False)
        assert success == True
        assert model.is_loaded == True
        assert model.model is not None
        assert model.tokenizer is not None
    
    def test_generate_text(self, model):
        model.load(model_name="distilgpt2", load_in_8bit=False)
        results = model.generate("Hello, world!", max_length=50)
        assert isinstance(results, list)
        assert len(results) == 1
        assert isinstance(results[0], str)
        assert len(results[0]) > 0
    
    def test_chat(self, model):
        model.load(model_name="distilgpt2", load_in_8bit=False)
        messages = [{"role": "user", "content": "What is AI?"}]
        response = model.chat(messages, max_length=50)
        assert isinstance(response, str)
        assert len(response) > 0
    
    def test_get_memory_usage(self, model):
        result = model.get_memory_usage()
        assert "error" in result
        
        model.load(model_name="distilgpt2", load_in_8bit=False)
        result = model.get_memory_usage()
        assert "device" in result
        assert "model_size" in result
        assert isinstance(result["model_size"], int)
    
    def test_unload(self, model):
        model.load(model_name="distilgpt2", load_in_8bit=False)
        assert model.is_loaded == True
        
        model.unload()
        assert model.is_loaded == False
        assert model.model is None
        assert model.tokenizer is None

if __name__ == "__main__":
    pytest.main([__file__, "-v"])

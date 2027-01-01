import json
import os
from typing import Dict, Any, Optional

class ConfigManager:
    def __init__(self, config_path: str = "./model_properties.json"):
        self.config_path = config_path
        self.config = self._load_config()
    
    def _load_config(self) -> Dict[str, Any]:
        try:
            with open(self.config_path, "r") as f:
                return json.load(f)
        except FileNotFoundError:
            return self._get_default_config()
        except json.JSONDecodeError:
            return self._get_default_config()
    
    def _get_default_config(self) -> Dict[str, Any]:
        return {
            "model_name": "ELR-SELLM",
            "version": "1.0.0",
            "model_config": {
                "max_context_length": 512,
                "max_generation_length": 256,
                "default_temperature": 0.7,
                "default_top_p": 0.9,
                "quantization": "8-bit",
                "enable_cache": True
            },
            "iteration_config": {
                "feedback_collection_enabled": True,
                "auto_optimization_enabled": True,
                "optimization_interval": 100,
                "max_iterations": 1000
            },
            "api_config": {
                "host": "0.0.0.0",
                "port": 8080,
                "workers": 4,
                "enable_cors": True
            },
            "storage_config": {
                "model_path": "./models/",
                "data_path": "./data/",
                "log_path": "./logs/",
                "cache_path": "./cache/"
            }
        }
    
    def get(self, key: str, default: Any = None) -> Any:
        keys = key.split('.')
        value = self.config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value
    
    def set(self, key: str, value: Any) -> bool:
        keys = key.split('.')
        config = self.config
        for i, k in enumerate(keys[:-1]):
            if k not in config:
                config[k] = {}
            config = config[k]
        
        config[keys[-1]] = value
        return self.save()
    
    def save(self) -> bool:
        try:
            with open(self.config_path, "w") as f:
                json.dump(self.config, f, indent=4)
            return True
        except Exception as e:
            print(f"Failed to save config: {e}")
            return False
    
    def get_model_config(self) -> Dict[str, Any]:
        return self.config.get("model_config", {})
    
    def get_api_config(self) -> Dict[str, Any]:
        return self.config.get("api_config", {})
    
    def get_storage_config(self) -> Dict[str, Any]:
        return self.config.get("storage_config", {})
    
    def get_iteration_config(self) -> Dict[str, Any]:
        return self.config.get("iteration_config", {})
    
    def initialize_directories(self) -> None:
        storage_config = self.get_storage_config()
        for path in storage_config.values():
            os.makedirs(path, exist_ok=True)

config_manager = ConfigManager()

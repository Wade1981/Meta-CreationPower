import json
import os
import subprocess
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

class ELRAdapter:
    def __init__(self, elr_runtime_path: str = "elr"):
        self.elr_runtime_path = elr_runtime_path
        self.config = self._load_config()
    
    def _load_config(self) -> Dict[str, Any]:
        try:
            with open("./model_properties.json", "r") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load config: {e}")
            return {}
    
    def start_elr_runtime(self) -> bool:
        try:
            result = subprocess.run(
                [self.elr_runtime_path, "start"],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                logger.info("ELR runtime started successfully")
                return True
            else:
                logger.error(f"Failed to start ELR runtime: {result.stderr}")
                return False
        except subprocess.TimeoutExpired:
            logger.error("ELR runtime start timed out")
            return False
        except FileNotFoundError:
            logger.warning("ELR runtime not found, running in standalone mode")
            return True
        except Exception as e:
            logger.error(f"Unexpected error starting ELR runtime: {e}")
            return False
    
    def stop_elr_runtime(self) -> bool:
        try:
            result = subprocess.run(
                [self.elr_runtime_path, "stop"],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                logger.info("ELR runtime stopped successfully")
                return True
            else:
                logger.warning(f"Failed to stop ELR runtime: {result.stderr}")
                return False
        except Exception as e:
            logger.error(f"Unexpected error stopping ELR runtime: {e}")
            return False
    
    def load_model_to_elr(self, model_path: str, config_path: Optional[str] = None) -> Dict[str, Any]:
        if config_path is None:
            config_path = "./model_properties.json"
        
        try:
            command = [self.elr_runtime_path, "load", "--model", model_path, "--config", config_path]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            
            if result.returncode == 0:
                return {
                    "status": "success",
                    "message": "Model loaded to ELR container",
                    "output": result.stdout
                }
            else:
                return {
                    "status": "failed",
                    "message": f"Failed to load model: {result.stderr}"
                }
        except FileNotFoundError:
            return {
                "status": "warning",
                "message": "ELR runtime not found, model loaded in standalone mode"
            }
        except Exception as e:
            return {
                "status": "error",
                "message": f"Unexpected error: {str(e)}"
            }
    
    def get_elr_status(self) -> Dict[str, Any]:
        try:
            result = subprocess.run(
                [self.elr_runtime_path, "status"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                try:
                    return json.loads(result.stdout)
                except json.JSONDecodeError:
                    return {"status": result.stdout.strip()}
            else:
                return {"error": result.stderr.strip()}
        except FileNotFoundError:
            return {"status": "ELR runtime not available", "mode": "standalone"}
        except Exception as e:
            return {"error": str(e)}
    
    def get_resource_usage(self) -> Dict[str, Any]:
        try:
            result = subprocess.run(
                [self.elr_runtime_path, "resources"],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                try:
                    return json.loads(result.stdout)
                except json.JSONDecodeError:
                    return {"output": result.stdout.strip()}
            else:
                return {"error": result.stderr.strip()}
        except FileNotFoundError:
            return {"status": "ELR runtime not available"}
        except Exception as e:
            return {"error": str(e)}
    
    def create_elr_config(self, model_name: str, instance_id: str) -> str:
        config = {
            "version": "1.0",
            "model": {
                "name": model_name,
                "instance_id": instance_id,
                "path": "./models/",
                "quantization": "8-bit",
                "max_memory": "2GB"
            },
            "runtime": {
                "host": "0.0.0.0",
                "port": 8080,
                "workers": 4
            },
            "logging": {
                "level": "INFO",
                "path": "./logs/"
            }
        }
        
        config_path = f"./config/elr_{instance_id}.json"
        os.makedirs("./config", exist_ok=True)
        
        with open(config_path, "w") as f:
            json.dump(config, f, indent=4)
        
        return config_path

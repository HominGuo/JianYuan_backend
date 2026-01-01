"""
Configuration module for the application
Contains all configuration settings in one place
"""

import os
from typing import Dict, Any


class Config:
    """Main configuration class"""
    
    # Database configuration
    DATABASE_CONFIG = {
        'host': os.getenv('DB_HOST', '127.0.0.1'),
        'port': int(os.getenv('DB_PORT', 3306)),
        'user': os.getenv('DB_USER', 'root'),
        'password': os.getenv('DB_PASSWORD', '123456'),
        'database': os.getenv('DB_NAME', 'jianyuan'),
        'autocommit': True
    }
    
    # Check if local models should be used
    USE_LOCAL_MODEL = os.getenv('USE_LOCAL_MODEL', 'false').lower() == 'true'
    # 使用基于项目根目录的绝对路径
    LOCAL_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'local_models', 'bge-base-zh-v1.5')
    
    # Model configuration
    MODEL_CONFIGS = {
        'scene_recommender': {
            'model_path': LOCAL_MODEL_PATH if USE_LOCAL_MODEL else os.getenv('SCENE_MODEL_PATH', LOCAL_MODEL_PATH),
            'api_key': os.getenv('SCENE_API_KEY', 'sk-8369bb1d0977446ba39a09cb1fdfa440'),
            'base_url': os.getenv('SCENE_BASE_URL', 'https://dashscope.aliyuncs.com/compatible-mode/v1')
        },
        'subject_recommender': {
            'model_path': LOCAL_MODEL_PATH if USE_LOCAL_MODEL else os.getenv('SUBJECT_MODEL_PATH', LOCAL_MODEL_PATH),
            'api_key': os.getenv('SUBJECT_API_KEY', 'sk-8369bb1d0977446ba39a09cb1fdfa440'),
            'base_url': os.getenv('SUBJECT_BASE_URL', 'https://dashscope.aliyuncs.com/compatible-mode/v1')
        }
    }
    
    # Milvus configuration
    MILVUS_CONFIG = {
        'host': os.getenv('MILVUS_HOST', 'localhost'),
        'port': os.getenv('MILVUS_PORT', '19530'),
        'alias': 'default'
    }
    
    # JWT configuration
    JWT_SECRET = os.getenv('JWT_SECRET', 'your-default-jwt-secret-key')
    JWT_ALGORITHM = 'HS256'
    JWT_EXPIRE_SECONDS = 60 * 60 * 24  # 1 day
    
    # Default models list for API
    DEFAULT_MODELS = [
        "qwen3-max",
        "deepseek-v3.2",
        "deepseek-r1",
        "kimi-k2-thinking"
    ]
    
    @classmethod
    def get_database_config(cls) -> Dict[str, Any]:
        """Get database configuration"""
        return cls.DATABASE_CONFIG.copy()
    
    @classmethod
    def get_scene_model_config(cls) -> Dict[str, str]:
        """Get scene recommender model configuration"""
        return cls.MODEL_CONFIGS['scene_recommender'].copy()
    
    @classmethod
    def get_subject_model_config(cls) -> Dict[str, str]:
        """Get subject recommender model configuration"""
        return cls.MODEL_CONFIGS['subject_recommender'].copy()
    
    @classmethod
    def get_milvus_config(cls) -> Dict[str, str]:
        """Get Milvus database configuration"""
        return cls.MILVUS_CONFIG.copy()
    
    @classmethod
    def get_jwt_config(cls) -> Dict[str, Any]:
        """Get JWT configuration"""
        return {
            'secret': cls.JWT_SECRET,
            'algorithm': cls.JWT_ALGORITHM,
            'expire_seconds': cls.JWT_EXPIRE_SECONDS
        }
    
    @classmethod
    def get_default_models(cls) -> list:
        """Get default models list"""
        return cls.DEFAULT_MODELS.copy()
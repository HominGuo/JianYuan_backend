"""
SentenceTransformer模型单例模式实现
"""
from sentence_transformers import SentenceTransformer, models
import threading
import os

class ModelSingleton:
    """
    SentenceTransformer模型单例类
    确保在整个应用中只加载一次模型，避免重复加载造成的资源浪费
    """
    _instance = None
    _model = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                # 双重检查锁定模式确保线程安全
                if cls._instance is None:
                    cls._instance = super(ModelSingleton, cls).__new__(cls)
        return cls._instance
    
    def load_model(self, model_path):
        """
        加载SentenceTransformer模型
        
        Args:
            model_path (str): 模型路径
            
        Returns:
            SentenceTransformer: 加载的模型实例
        """
        if self._model is None:
            with self._lock:
                # 双重检查确保只加载一次
                if self._model is None:
                    print(f"正在加载SentenceTransformer模型，路径: {model_path}...")
                    
                    # 检查是否为本地模型路径
                    if os.path.exists(model_path):
                        print("检测到本地模型，从本地加载...")
                        self._model = SentenceTransformer(model_path)
                    else:
                        print("未检测到本地模型，从HuggingFace在线加载...")
                        word_embedding_model = models.Transformer(model_path)
                        pooling_model = models.Pooling(
                            word_embedding_model.get_word_embedding_dimension(), 
                            pooling_mode='cls'
                        )
                        self._model = SentenceTransformer(modules=[word_embedding_model, pooling_model])
                        
                    print("SentenceTransformer模型加载完成。")
        return self._model
    
    @property
    def model(self):
        """
        获取模型实例
        
        Returns:
            SentenceTransformer: 模型实例
            
        Raises:
            ValueError: 如果模型尚未加载
        """
        if self._model is None:
            raise ValueError("模型尚未初始化，请先调用 load_model 方法")
        return self._model
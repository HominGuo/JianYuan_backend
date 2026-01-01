"""
下载SentenceTransformer模型到本地目录
"""
from sentence_transformers import SentenceTransformer
import os

def download_model():
    # 从配置中获取模型名称
    model_name = 'BAAI/bge-base-zh-v1.5'
    
    # 指定本地保存路径
    local_model_path = "../local_models/bge-base-zh-v1.5"
    
    # 确保目录存在
    os.makedirs("../local_models", exist_ok=True)
    
    print(f"正在下载模型 {model_name}...")
    print("请耐心等待，这可能需要一些时间...")
    
    # 下载模型
    model = SentenceTransformer(model_name)
    
    # 保存模型到本地
    model.save(local_model_path)
    
    print(f"模型已保存到 {local_model_path}")
    print("请更新 config.py 中的模型路径指向本地路径")

if __name__ == "__main__":
    download_model()
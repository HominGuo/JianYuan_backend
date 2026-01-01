"""
Milvus initialization script for importing business scenes and vectors from MySQL
"""
import sys
import os
import logging


try:
    from sentence_transformers import SentenceTransformer, models
    import numpy as np
    from pymilvus import (
        connections,
        FieldSchema, CollectionSchema, DataType,
        Collection, utility
    )
    IMPORT_SUCCESS = True
except ImportError as e:
    print(f"导入模块失败: {e}")
    IMPORT_SUCCESS = False

if IMPORT_SUCCESS:
    # 添加数据库连接相关导入
    import pymysql
    from config import Config
    from mapper.db_mapper import SceneMapper
    # 导入模型单例
    from service.model_singleton import ModelSingleton

    # 设置日志
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)

    def connect_to_milvus():
        """连接到Milvus数据库"""
        try:
            # 获取Milvus配置
            milvus_config = Config.get_milvus_config()
            
            # 连接到Milvus
            connections.connect(
                alias=milvus_config['alias'], 
                host=milvus_config['host'], 
                port=milvus_config['port']
            )
            logger.info("成功连接到Milvus数据库")
            return True
        except Exception as e:
            logger.error(f"连接Milvus数据库失败: {e}")
            return False

    def create_scene_collection():
        """创建业务场景集合"""
        # 定义字段
        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=False),
            FieldSchema(name="scene_name", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="scene_vector", dtype=DataType.FLOAT_VECTOR, dim=768)
        ]
        
        # 创建集合模式
        schema = CollectionSchema(
            fields=fields,
            description="业务场景向量集合"
        )
        
        # 删除已存在的同名集合
        collection_name = "scenes_milvus"
        if utility.has_collection(collection_name):
            utility.drop_collection(collection_name)
            logger.info(f"删除已存在的集合: {collection_name}")
        
        # 创建新集合
        collection = Collection(
            name=collection_name,
            schema=schema,
            using='default',
            shards_num=2
        )
        
        # 创建索引
        index_params = {
            "index_type": "IVF_FLAT",
            "metric_type": "L2",
            "params": {"nlist": 128}
        }
        
        collection.create_index(
            field_name="scene_vector",
            index_params=index_params
        )
        
        logger.info(f"成功创建集合: {collection_name}")
        return collection

    def load_scene_data_to_milvus():
        """从MySQL加载业务场景数据到Milvus数据库"""
        # 连接MySQL数据库
        logger.info("正在连接MySQL数据库...")
        db_config = Config.get_database_config()
        conn = pymysql.connect(**db_config)
        
        try:
            # 获取场景数据
            cursor = conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute(SceneMapper.list_scenes())
            rows = cursor.fetchall()
            
            if not rows:
                logger.warning("MySQL中没有找到业务场景数据")
                return
            
            logger.info(f"成功从MySQL加载 {len(rows)} 条业务场景数据")
            
            # 使用单例模式加载SentenceTransformer模型
            logger.info("正在加载 SentenceTransformer 模型...")
            scene_config = Config.get_scene_model_config()
            model_name_or_path = scene_config['model_path']
            
            model_singleton = ModelSingleton()
            model = model_singleton.load_model(model_name_or_path)
            logger.info("模型加载完成")
            
            # 准备数据
            scene_data = []
            for row in rows:
                scene_name = row["scene_content"]
                scene_id = row["id"]
                scene_data.append((scene_id, scene_name))
            
            # 生成向量
            logger.info("正在生成向量...")
            scene_names = [data[1] for data in scene_data]
            scene_vectors = model.encode(
                scene_names, 
                convert_to_numpy=True, 
                show_progress_bar=True
            )
            scene_vectors = scene_vectors.astype('float32')
            
            # 连接Milvus
            if not connect_to_milvus():
                raise Exception("无法连接到Milvus数据库")
            
            # 创建集合
            collection = create_scene_collection()
            
            # 插入数据
            logger.info("正在将数据插入到Milvus数据库...")
            # 准备插入数据 (id, scene_name, scene_vector)
            ids = [data[0] for data in scene_data]
            names = [data[1] for data in scene_data]
            data = [ids, names, scene_vectors]
            collection.insert(data)
            
            # 加载集合到内存
            collection.load()
            
            logger.info(f"成功将 {len(scene_data)} 条业务场景数据导入到Milvus数据库")
            
        finally:
            conn.close()

if __name__ == "__main__":
    if not IMPORT_SUCCESS:
        print("❌ 缺少必要的依赖包，请检查环境配置")
        sys.exit(1)
        
    try:
        load_scene_data_to_milvus()
        print("✅ 业务场景数据成功从MySQL导入到Milvus数据库")
    except Exception as e:
        print(f"❌ 导入失败: {e}")
        raise
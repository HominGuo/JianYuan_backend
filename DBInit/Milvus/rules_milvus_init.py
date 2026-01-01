"""
Milvus initialization script for importing business rules and vectors from MySQL
"""
import sys
import os
import logging
import json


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
    from mapper.db_mapper import RuleMapper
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

    def create_rules_collection():
        """创建业务规则集合"""
        # 定义字段
        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=False),
            FieldSchema(name="rule_text", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="rule_vector", dtype=DataType.FLOAT_VECTOR, dim=768)
        ]
        
        # 创建集合模式
        schema = CollectionSchema(
            fields=fields,
            description="业务规则向量集合"
        )
        
        # 删除已存在的同名集合
        collection_name = "rules_milvus"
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
            field_name="rule_vector",
            index_params=index_params
        )
        
        logger.info(f"成功创建集合: {collection_name}")
        return collection

    def load_rules_data_to_milvus():
        """从MySQL加载业务规则数据到Milvus数据库"""
        # 连接MySQL数据库
        logger.info("正在连接MySQL数据库...")
        db_config = Config.get_database_config()
        conn = pymysql.connect(**db_config)
        
        try:
            # 获取规则数据
            cursor = conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute(RuleMapper.list_rules())
            rows = cursor.fetchall()
            
            if not rows:
                logger.warning("MySQL中没有找到业务规则数据")
                return
            
            logger.info(f"成功从MySQL加载 {len(rows)} 条业务规则数据")
            
            # 使用单例模式加载SentenceTransformer模型
            logger.info("正在加载 SentenceTransformer 模型...")
            scene_config = Config.get_scene_model_config()
            model_name_or_path = scene_config['model_path']
            
            model_singleton = ModelSingleton()
            model = model_singleton.load_model(model_name_or_path)
            logger.info("模型加载完成")
            
            # 准备数据
            rule_data = []
            for row in rows:
                try:
                    # 解析规则内容
                    content = json.loads(row["scene_content"])
                    
                    # 构造规则文本
                    rule_parts = []
                    
                    # 添加场景信息
                    scenes = content.get("scenes", [])
                    if scenes:
                        rule_parts.append("场景: " + "_".join(scenes))
                    
                    # 添加条件信息
                    conditions = content.get("conditions", {})
                    if conditions:
                        condition_parts = []
                        for key, value in conditions.items():
                            if value != "无":
                                condition_parts.append(f"{key}: {value}")
                        if condition_parts:
                            rule_parts.append("条件: " + " | ".join(condition_parts))
                    
                    # 添加科目信息
                    subject_name = content.get("subjectName", "")
                    if subject_name:
                        rule_parts.append("科目: " + subject_name)
                    
                    rule_text = " | ".join(rule_parts)
                    rule_id = row["id"]
                    
                    rule_data.append((rule_id, rule_text, content))
                except json.JSONDecodeError:
                    logger.warning(f"无法解析规则ID {row['id']} 的内容")
                    continue
            
            # 生成向量
            logger.info("正在生成向量...")
            rule_texts = [data[1] for data in rule_data]
            rule_vectors = model.encode(
                rule_texts, 
                convert_to_numpy=True, 
                show_progress_bar=True
            )
            rule_vectors = rule_vectors.astype('float32')
            
            # 连接Milvus
            if not connect_to_milvus():
                raise Exception("无法连接到Milvus数据库")
            
            # 创建集合
            collection = create_rules_collection()
            
            # 插入数据
            logger.info("正在将数据插入到Milvus数据库...")
            # 准备插入数据 (id, rule_text, rule_vector)
            ids = [data[0] for data in rule_data]
            texts = [data[1] for data in rule_data]
            data = [ids, texts, rule_vectors]
            collection.insert(data)
            
            # 加载集合到内存
            collection.load()
            
            logger.info(f"成功将 {len(rule_data)} 条业务规则数据导入到Milvus数据库")
            
        finally:
            conn.close()

if __name__ == "__main__":
    if not IMPORT_SUCCESS:
        print("❌ 缺少必要的依赖包，请检查环境配置")
        sys.exit(1)
        
    try:
        load_rules_data_to_milvus()
        print("✅ 业务规则数据成功从MySQL导入到Milvus数据库")
    except Exception as e:
        print(f"❌ 导入失败: {e}")
        raise
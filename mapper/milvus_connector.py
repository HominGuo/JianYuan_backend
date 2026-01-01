"""
Milvus connector module
Provides a reusable Milvus connection and operations class
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from config import Config

try:
    from pymilvus import (
        connections,
        Collection,
        utility,
        DataType,
        FieldSchema,
        CollectionSchema
    )
    MILVUS_AVAILABLE = True
except ImportError:
    MILVUS_AVAILABLE = False
    logging.warning("pymilvus not installed. Milvus functionality will be disabled.")

logger = logging.getLogger(__name__)


class MilvusConnector:
    """A reusable Milvus connector class"""
    
    def __init__(self):
        """Initialize the Milvus connector"""
        if not MILVUS_AVAILABLE:
            raise RuntimeError("pymilvus is not installed. Please install it to use Milvus functionality.")
        
        self.config = Config.get_milvus_config()
        self.alias = self.config.get('alias', 'default')
        self.connected = False
    
    def connect(self) -> bool:
        """
        Connect to Milvus database
        
        Returns:
            bool: True if connected successfully, False otherwise
        """
        try:
            connections.connect(
                alias=self.alias,
                host=self.config['host'],
                port=self.config['port']
            )
            self.connected = True
            logger.info("Successfully connected to Milvus database")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to Milvus database: {e}")
            self.connected = False
            return False
    
    def disconnect(self):
        """Disconnect from Milvus database"""
        if self.connected:
            connections.disconnect(self.alias)
            self.connected = False
            logger.info("Disconnected from Milvus database")
    
    def create_rules_collection(self) -> Optional[Collection]:
        """
        Create business rules collection in Milvus
        
        Returns:
            Collection: The created collection or None if failed
        """
        if not self.connected:
            if not self.connect():
                return None
        
        try:
            # Define fields
            fields = [
                FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=False),
                FieldSchema(name="rule_text", dtype=DataType.VARCHAR, max_length=65535),
                FieldSchema(name="rule_vector", dtype=DataType.FLOAT_VECTOR, dim=768)
            ]
            
            # Create collection schema
            schema = CollectionSchema(
                fields=fields,
                description="Business rules vector collection"
            )
            
            # Drop existing collection if exists
            collection_name = "rules_milvus"
            if utility.has_collection(collection_name):
                utility.drop_collection(collection_name)
                logger.info(f"Dropped existing collection: {collection_name}")
            
            # Create new collection
            collection = Collection(
                name=collection_name,
                schema=schema,
                using=self.alias,
                shards_num=2
            )
            
            # Create index
            index_params = {
                "index_type": "IVF_FLAT",
                "metric_type": "L2",
                "params": {"nlist": 128}
            }
            
            collection.create_index(
                field_name="rule_vector",
                index_params=index_params
            )
            
            logger.info(f"Successfully created collection: {collection_name}")
            return collection
        except Exception as e:
            logger.error(f"Failed to create rules collection: {e}")
            return None
    
    def create_scenes_collection(self) -> Optional[Collection]:
        """
        Create business scenes collection in Milvus
        
        Returns:
            Collection: The created collection or None if failed
        """
        if not self.connected:
            if not self.connect():
                return None
        
        try:
            # Define fields
            fields = [
                FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=False),
                FieldSchema(name="scene_name", dtype=DataType.VARCHAR, max_length=65535),
                FieldSchema(name="scene_vector", dtype=DataType.FLOAT_VECTOR, dim=768)
            ]
            
            # Create collection schema
            schema = CollectionSchema(
                fields=fields,
                description="Business scenes vector collection"
            )
            
            # Drop existing collection if exists
            collection_name = "scenes_milvus"
            if utility.has_collection(collection_name):
                utility.drop_collection(collection_name)
                logger.info(f"Dropped existing collection: {collection_name}")
            
            # Create new collection
            collection = Collection(
                name=collection_name,
                schema=schema,
                using=self.alias,
                shards_num=2
            )
            
            # Create index
            index_params = {
                "index_type": "IVF_FLAT",
                "metric_type": "L2",
                "params": {"nlist": 128}
            }
            
            collection.create_index(
                field_name="scene_vector",
                index_params=index_params
            )
            
            logger.info(f"Successfully created collection: {collection_name}")
            return collection
        except Exception as e:
            logger.error(f"Failed to create scenes collection: {e}")
            return None
    
    def get_or_create_rules_collection(self) -> Optional[Collection]:
        """
        Get or create business rules collection in Milvus
        
        Returns:
            Collection: The collection or None if failed
        """
        if not self.connected:
            if not self.connect():
                return None
        
        collection_name = "rules_milvus"
        if utility.has_collection(collection_name):
            collection = Collection(collection_name)
        else:
            collection = self.create_rules_collection()
        
        return collection
    
    def get_or_create_scenes_collection(self) -> Optional[Collection]:
        """
        Get or create business scenes collection in Milvus
        
        Returns:
            Collection: The collection or None if failed
        """
        if not self.connected:
            if not self.connect():
                return None
        
        collection_name = "scenes_milvus"
        if utility.has_collection(collection_name):
            collection = Collection(collection_name)
        else:
            collection = self.create_scenes_collection()
        
        return collection
    
    def insert_rules(self, rules_data: List[Tuple[int, str, List[float]]]) -> bool:
        """
        Insert rules data into Milvus
        
        Args:
            rules_data: List of tuples (id, rule_text, rule_vector)
            
        Returns:
            bool: True if inserted successfully, False otherwise
        """
        try:
            collection = self.get_or_create_rules_collection()
            if not collection:
                return False
            
            # Prepare data for insertion
            ids = [data[0] for data in rules_data]
            rule_texts = [data[1] for data in rules_data]
            rule_vectors = [data[2] for data in rules_data]
            
            # Insert data
            data = [ids, rule_texts, rule_vectors]
            collection.insert(data)
            
            # Flush to make sure data is persisted
            collection.flush()
            
            logger.info(f"Successfully inserted {len(rules_data)} rules into Milvus")
            return True
        except Exception as e:
            logger.error(f"Failed to insert rules into Milvus: {e}")
            return False
    
    def insert_scenes(self, scenes_data: List[Tuple[int, str, List[float]]]) -> bool:
        """
        Insert scenes data into Milvus
        
        Args:
            scenes_data: List of tuples (id, scene_name, scene_vector)
            
        Returns:
            bool: True if inserted successfully, False otherwise
        """
        try:
            collection = self.get_or_create_scenes_collection()
            if not collection:
                return False
            
            # Prepare data for insertion
            ids = [data[0] for data in scenes_data]
            scene_names = [data[1] for data in scenes_data]
            scene_vectors = [data[2] for data in scenes_data]
            
            # Insert data
            data = [ids, scene_names, scene_vectors]
            collection.insert(data)
            
            # Flush to make sure data is persisted
            collection.flush()
            
            logger.info(f"Successfully inserted {len(scenes_data)} scenes into Milvus")
            return True
        except Exception as e:
            logger.error(f"Failed to insert scenes into Milvus: {e}")
            return False
    
    def delete_rule_by_id(self, rule_id: int) -> bool:
        """
        Delete a rule from Milvus by ID
        
        Args:
            rule_id: The ID of the rule to delete
            
        Returns:
            bool: True if deleted successfully, False otherwise
        """
        try:
            collection = self.get_or_create_rules_collection()
            if not collection:
                return False
            
            # Delete by ID
            collection.delete(f"id in [{rule_id}]")
            
            logger.info(f"Successfully deleted rule with ID {rule_id} from Milvus")
            return True
        except Exception as e:
            logger.error(f"Failed to delete rule from Milvus: {e}")
            return False
    
    def delete_scene_by_id(self, scene_id: int) -> bool:
        """
        Delete a scene from Milvus by ID
        
        Args:
            scene_id: The ID of the scene to delete
            
        Returns:
            bool: True if deleted successfully, False otherwise
        """
        try:
            collection = self.get_or_create_scenes_collection()
            if not collection:
                return False
            
            # Delete by ID
            collection.delete(f"id in [{scene_id}]")
            
            logger.info(f"Successfully deleted scene with ID {scene_id} from Milvus")
            return True
        except Exception as e:
            logger.error(f"Failed to delete scene from Milvus: {e}")
            return False
    
    def clear_rules_collection(self) -> bool:
        """
        Clear all rules from Milvus collection
        
        Returns:
            bool: True if cleared successfully, False otherwise
        """
        try:
            collection = self.get_or_create_rules_collection()
            if not collection:
                return False
            
            # Delete all entities
            collection.delete(expr="id >= 0")
            
            logger.info("Successfully cleared all rules from Milvus")
            return True
        except Exception as e:
            logger.error(f"Failed to clear rules from Milvus: {e}")
            return False
    
    def clear_scenes_collection(self) -> bool:
        """
        Clear all scenes from Milvus collection
        
        Returns:
            bool: True if cleared successfully, False otherwise
        """
        try:
            collection = self.get_or_create_scenes_collection()
            if not collection:
                return False
            
            # Delete all entities
            collection.delete(expr="id >= 0")
            
            logger.info("Successfully cleared all scenes from Milvus")
            return True
        except Exception as e:
            logger.error(f"Failed to clear scenes from Milvus: {e}")
            return False
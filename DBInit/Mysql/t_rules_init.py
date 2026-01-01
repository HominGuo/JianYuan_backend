#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Initialize rules_info table with data from all_field_dicts.json
"""

import json
import os
import sys
import pymysql
from typing import List, Dict, Any

# Add the backend directory to the Python path
backend_path = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.append(os.path.abspath(backend_path))

from config import Config


def load_json_data(file_path: str) -> List[Dict[Any, Any]]:
    """Load data from JSON file"""
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def init_mysql_connection():
    """Initialize MySQL connection"""
    db_config = Config.get_database_config()
    connection = pymysql.connect(
        host=db_config['host'],
        port=db_config['port'],
        user=db_config['user'],
        password=db_config['password'],
        database=db_config['database'],
        charset='utf8mb4',
        autocommit=False
    )
    return connection


def create_table_if_not_exists(cursor):
    """Create rules_info table if it doesn't exist"""
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS rules_info (
        id INT AUTO_INCREMENT PRIMARY KEY,
        scene_content JSON NOT NULL,
        status TINYINT NOT NULL DEFAULT 1,
        create_user_id VARCHAR(50) NOT NULL,
        create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_status (status)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """
    cursor.execute(create_table_sql)


def transform_rule_format(rule: Dict[Any, Any]) -> Dict[Any, Any]:
    """Transform rule from raw JSON format to structured format with scenes, conditions, subjectName"""
    # 提取场景信息（不固定数量的层级）
    scenes = []
    level_map = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九", 10: "十"}
    # 判断是哪种场景表示方式
    if "一级场景" in rule:
        # 场景表示方式 - 动态处理所有层级

        level = 1
        while f"{level_map[level]}级场景" in rule:
            scene_value = rule.get(f"{level_map[level]}级场景", "")
            if scene_value and scene_value != "无":
                scenes.append(scene_value)
            level += 1
    elif "一级费用类型" in rule:
        # 费用类型表示方式 - 动态处理所有层级
        level = 1
        while f"{level_map[level]}级费用类型" in rule:
            fee_type_value = rule.get(f"{level_map[level]}级费用类型", "")
            if fee_type_value and fee_type_value != "无":
                scenes.append(fee_type_value)
            level += 1
    
    # 提取条件信息
    conditions = {}
    for key, value in rule.items():
        if key.startswith("判定") and value != "无":
            conditions[key] = value
    
    # 提取科目名称
    subject_name = rule.get("借方科目名称", "")
    
    # 构造新的结构
    transformed_rule = {
        "scenes": scenes,
        "conditions": conditions,
        "subjectName": subject_name,
    }
    
    return transformed_rule


def insert_rules_data(cursor, rules_data: List[Dict[Any, Any]]):
    """Insert rules data into rules_info table"""
    # Clear existing data
    cursor.execute("DELETE FROM rules_info")
    
    # Insert new data
    insert_sql = """
    INSERT INTO rules_info (scene_content, create_user_id) 
    VALUES (%s, %s)
    """
    
    # Insert each rule with a default user ID
    for rule in rules_data:
        # Transform rule format to match controller expectations
        transformed_rule = transform_rule_format(rule)
        
        # Convert dict to JSON string for storage
        scene_content_json = json.dumps(transformed_rule, ensure_ascii=False)
        cursor.execute(insert_sql, (scene_content_json, "system_init"))


def main():
    """Main function to initialize the rules_info table"""
    try:
        # Load data from JSON file
        json_file_path = os.path.join(backend_path, 'resource', 'all_field_dicts.json')
        rules_data = load_json_data(json_file_path)
        print(f"Loaded {len(rules_data)} rules from {json_file_path}")
        
        # Connect to MySQL
        connection = init_mysql_connection()
        cursor = connection.cursor()
        
        # Create table if not exists
        create_table_if_not_exists(cursor)
        print("Ensured rules_info table exists")
        
        # Insert data
        insert_rules_data(cursor, rules_data)
        print(f"Inserted {len(rules_data)} records into rules_info table")
        
        # Commit transaction
        connection.commit()
        print("Transaction committed successfully")
        
    except Exception as e:
        print(f"Error occurred: {e}")
        if 'connection' in locals():
            connection.rollback()
        raise
    
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()
        print("Database connection closed")


if __name__ == "__main__":
    main()
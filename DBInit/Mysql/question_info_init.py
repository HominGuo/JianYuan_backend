#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Initialize question_info table with data from generated_questions.json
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
    """Create question_info table if it doesn't exist"""
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS question_info (
        id BIGINT NOT NULL AUTO_INCREMENT COMMENT '主键ID，唯一标识每条数据',
        business_scene VARCHAR(255) NOT NULL COMMENT '业务场景路径（支持多层级，如：系统A/模块B/功能C）',
        question VARCHAR(500) NOT NULL COMMENT '具体业务问题描述（最长500字符）',
        creator VARCHAR(100) NOT NULL COMMENT '数据创建人信息（如用户名、员工ID等）',
        create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '数据创建时间（自动生成，无需手动插入）',
        update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '数据最后修改时间（更新时自动刷新）',
        PRIMARY KEY (id)
    ) ENGINE=InnoDB COMMENT='业务问题信息表（存储各业务场景下的具体问题描述）'
    """
    cursor.execute(create_table_sql)


def insert_questions_data(cursor, questions_data: List[Dict[Any, Any]]):
    """Insert questions data into question_info table"""
    # Clear existing data
    cursor.execute("DELETE FROM question_info")
    
    # Insert new data
    insert_sql = """
    INSERT INTO question_info (business_scene, question, creator) 
    VALUES (%s, %s, %s)
    """
    
    # Prepare data for insertion
    data_to_insert = []
    for item in questions_data:
        scene = item["scene"]
        questions = item["questions"]
        for question in questions:
            data_to_insert.append((scene, question, "system_init"))
    
    # Insert all questions
    cursor.executemany(insert_sql, data_to_insert)


def main():
    """Main function to initialize the question_info table"""
    try:
        # Load data from JSON file
        json_file_path = os.path.join(backend_path, 'resource', 'generated_questions.json')
        questions_data = load_json_data(json_file_path)
        total_questions = sum(len(item["questions"]) for item in questions_data)
        print(f"Loaded {len(questions_data)} scenes with {total_questions} questions from {json_file_path}")
        
        # Connect to MySQL
        connection = init_mysql_connection()
        cursor = connection.cursor()
        
        # Create table if not exists
        create_table_if_not_exists(cursor)
        print("Ensured question_info table exists")
        
        # Insert data
        insert_questions_data(cursor, questions_data)
        print(f"Inserted {total_questions} records into question_info table")
        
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
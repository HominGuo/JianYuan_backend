#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Initialize users, chats and messages tables
"""

import os
import sys
import pymysql
from typing import Dict, Any

# Add the backend directory to the Python path
backend_path = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.append(os.path.abspath(backend_path))

from config import Config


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


def create_tables_if_not_exist(cursor):
    """Create users, chats and messages tables if they don't exist"""
    # Create users table
    create_users_table_sql = """
    CREATE TABLE IF NOT EXISTS users (
      id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '用户ID',
      username VARCHAR(64) NOT NULL UNIQUE COMMENT '登录账号',
      password_hash VARCHAR(255) NOT NULL COMMENT '密码哈希（bcrypt）',
      role ENUM('user', 'admin') NOT NULL DEFAULT 'user' COMMENT '角色：user=普通用户, admin=管理员',
      created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
      updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
        ON UPDATE CURRENT_TIMESTAMP(3) COMMENT '更新时间',
      PRIMARY KEY (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='系统用户表'
    """
    cursor.execute(create_users_table_sql)
    
    # Create chats table
    create_chats_table_sql = """
    CREATE TABLE IF NOT EXISTS chats (
        id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
        user_id BIGINT UNSIGNED NOT NULL,
        title VARCHAR(160) NOT NULL,
        created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP (3),
        updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP (3) ON UPDATE CURRENT_TIMESTAMP (3),
        deleted_at DATETIME(3) NULL,
        KEY idx_user_updated (user_id , updated_at DESC)
    ) ENGINE=INNODB
    """
    cursor.execute(create_chats_table_sql)
    
    # Create messages table
    create_messages_table_sql = """
    CREATE TABLE IF NOT EXISTS messages (
        id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
        chat_id BIGINT UNSIGNED NOT NULL,
        role ENUM('system','user','assistant') NOT NULL,
        content MEDIUMTEXT NOT NULL,
        meta JSON NULL,
        created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
        deleted_at DATETIME(3) NULL,
        KEY idx_chat_time (chat_id, created_at)
    ) ENGINE=InnoDB
    """
    cursor.execute(create_messages_table_sql)


def insert_default_data(cursor):
    """Insert default data into tables"""
    # Insert default admin user
    insert_user_sql = """
    INSERT IGNORE INTO users (id, username, password_hash, role)
    VALUES (
      1,
      'demo',
      '$2b$12$Daqkn9.3On5XEpQsBWFIf.NmVuC995hRUQeqOjwkwEWsiARaQIb8S',
      'admin'
    )
    """
    cursor.execute(insert_user_sql)


def main():
    """Main function to initialize the tables"""
    try:
        # Connect to MySQL
        connection = init_mysql_connection()
        cursor = connection.cursor()
        
        # Create tables if not exists
        create_tables_if_not_exist(cursor)
        print("Ensured users, chats and messages tables exist")
        
        # Insert default data
        insert_default_data(cursor)
        print("Inserted default user data")
        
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
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Initialize scenes table with data from scene_statistics.csv
"""

import csv
import os
import sys
import pymysql
from typing import List, Tuple

# Add the backend directory to the Python path
backend_path = os.path.join(os.path.dirname(__file__), '..', '..')
sys.path.append(os.path.abspath(backend_path))

from config import Config


def load_csv_data(file_path: str) -> List[Tuple[str, int]]:
    """Load data from CSV file"""
    scenes_data = []
    with open(file_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)  # Skip header row
        for row in reader:
            if len(row) >= 2:
                scene_content = row[0]
                scene_use_num = int(row[1])
                scenes_data.append((scene_content, scene_use_num))
    return scenes_data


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
    """Create scenes table if it doesn't exist"""
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS scenes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        scene_content VARCHAR(256) NOT NULL,
        SceneUseNum INT NOT NULL DEFAULT 0,
        create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_scene_content (scene_content),
        INDEX idx_scene_use_num (SceneUseNum)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """
    cursor.execute(create_table_sql)


def insert_scenes_data(cursor, scenes_data: List[Tuple[str, int]]):
    """Insert scenes data into scenes table"""
    # Clear existing data
    cursor.execute("DELETE FROM scenes")
    
    # Insert new data
    insert_sql = """
    INSERT INTO scenes (scene_content, SceneUseNum) 
    VALUES (%s, %s)
    """
    
    # Insert each scene
    cursor.executemany(insert_sql, scenes_data)


def main():
    """Main function to initialize the scenes table"""
    try:
        # Load data from CSV file
        csv_file_path = os.path.join(backend_path, 'resource', 'scene_statistics.csv')
        scenes_data = load_csv_data(csv_file_path)
        print(f"Loaded {len(scenes_data)} scenes from {csv_file_path}")
        
        # Connect to MySQL
        connection = init_mysql_connection()
        cursor = connection.cursor()
        
        # Create table if not exists
        create_table_if_not_exists(cursor)
        print("Ensured scenes table exists")
        
        # Insert data
        insert_scenes_data(cursor, scenes_data)
        print(f"Inserted {len(scenes_data)} records into scenes table")
        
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
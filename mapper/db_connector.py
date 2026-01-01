"""
Database connector module
Provides a reusable database connection class
"""

import pymysql
from typing import Dict, Any
from config import Config


class DatabaseConnector:
    """A reusable database connector class"""
    
    def __init__(self, config: Dict[str, Any] = None):
        """
        Initialize the database connector
        
        Args:
            config (Dict[str, Any], optional): Database configuration. 
                                             Defaults to None, which uses the default config.
        """
        self.config = config or Config.get_database_config()
        # 调整配置以适应pymysql
        if 'autocommit' not in self.config:
            self.config['autocommit'] = True
    
    def get_connection(self):
        """
        Get a database connection
        
        Returns:
            pymysql.connections.Connection: Database connection object
        """
        return pymysql.connect(**self.config)
    
    def execute_query(self, query: str, params: tuple = None):
        """
        Execute a query and return the results
        
        Args:
            query (str): SQL query to execute
            params (tuple, optional): Parameters for the query
            
        Returns:
            list: Query results
        """
        conn = None
        cursor = None
        try:
            conn = self.get_connection()
            cursor = conn.cursor(pymysql.cursors.DictCursor)
            cursor.execute(query, params or ())
            return cursor.fetchall()
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
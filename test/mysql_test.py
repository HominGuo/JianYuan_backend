import pymysql
from pymysql import Error

def test_mysql_connection():
    connection = None  # 初始化 connection 为 None
    try:
        # 连接参数
        connection = pymysql.connect(
            host='localhost',  # 连接到本地主机
            port=3306,
            user='root',
            password='123456'
        )

        if connection.open:
            db_info = connection.get_server_info()
            print(f"Connected to MySQL Server version {db_info}")
            cursor = connection.cursor()
            cursor.execute("SELECT DATABASE();")
            database_name = cursor.fetchone()[0]
            print(f"You're connected to database: {database_name}")

    except Error as e:
        print(f"Error while connecting to MySQL: {e}")
    finally:
        if connection is not None and connection.open:
            cursor.close()
            connection.close()
            print("MySQL connection is closed")

# 调用函数测试连接
test_mysql_connection()
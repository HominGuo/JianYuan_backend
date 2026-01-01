from pymilvus import MilvusClient, exceptions

if __name__ == "__main__":
    conn_addr = "tcp://localhost:19530"

    try:
        # 初始化客户端（超时时间设为 10 秒，避免默认超时过短）
        client = MilvusClient(conn_addr, timeout=10)
        # 测试获取服务版本（最直接的连接验证）
        version = client.get_server_version()
        print(f"✅ 连接成功！Milvus 服务版本：{version}")
    except exceptions.MilvusException as e:
        print(f"❌ Milvus 服务异常：{e}")
    except Exception as e:
        print(f"❌ 连接失败（非 Milvus 服务问题）：{type(e).__name__}: {e}")
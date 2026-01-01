
import time

import jwt




# ====== 认证 / 权限相关配置 ======
JWT_SECRET = "xY7$mN9&pL3*qR5%sT8#uV2!wZ4*eX6@"
JWT_ALG = "HS256"
JWT_EXPIRE_SECONDS = 60 * 60 * 24  # 1 天


def create_access_token(user_id: int, role: str) -> str:
    """生成 JWT"""
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + JWT_EXPIRE_SECONDS,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)

def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=JWT_ALG)
    except jwt.ExpiredSignatureError:
        raise Exception("Token expired")
    except jwt.InvalidTokenError:
        raise Exception("Invalid token")



if __name__ == "__main__":
    # 模拟调用create_access_token生成一个token

    print(jwt.__name__)  # 应该显示"jwt"
    print(jwt.__version__)  # 应该显示类似"2.8.0"的版本
    token = create_access_token(1, "admin")
    print(decode_access_token(token))




from fastapi import FastAPI, Query, HTTPException, Depends, Header, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Union, Dict, Optional, Any
import uvicorn
import json
import re
import jieba
from collections import Counter
from service.scene_recommender import scene_recommender_instance
from service.rules_recommender import subject_recommender_instance
from mapper.db_mapper import ChatMapper, MessageMapper, QuestionMapper, RuleMapper, SceneMapper
from mapper.db_connector import DatabaseConnector
from config import Config
from utils.stop_keywords import STOP_WORDS
import bcrypt
import jwt
import time
import logging
import pymysql


app = FastAPI(title="Mock Backend", version="0.1.0")

# ====== 认证 / 权限相关配置 ======
jwt_config = Config.get_jwt_config()
JWT_SECRET = jwt_config['secret']
JWT_ALG = jwt_config['algorithm']
JWT_EXPIRE_SECONDS = jwt_config['expire_seconds']


def hash_password(plain: str) -> str:
    """生成 bcrypt 哈希"""
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, password_hash: str) -> bool:
    """校验密码"""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: int, role: str) -> str:
    """生成 JWT"""
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + JWT_EXPIRE_SECONDS,
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)
    return token


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=JWT_ALG)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


def get_current_user(
    authorization: str = Header(None, description="Authorization: Bearer <token>")
) -> dict:
    """
    从 Authorization 头解析当前登录用户：
    - 解析 Bearer token
    - 解 JWT
    - 去 DB 里查 users 表
    返回 dict: {id, username, role, ...}
    """
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid auth header")

    token = parts[1]
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")

    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        cur.execute(
            "SELECT id, username, role, created_at, updated_at FROM users WHERE id=%s",
            (user_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
        return row
    finally:
        conn.close()

def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """管理员权限依赖"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privilege required")
    return user

class UserRegisterReq(BaseModel):
    username: str
    password: str


class UserLoginReq(BaseModel):
    username: str
    password: str

# ====== 用户注册 / 登录 / 当前用户 ======

@app.post("/api/register")
def register(body: UserRegisterReq):
    username = (body.username or "").strip()
    password = (body.password or "").strip()

    if not username or not password:
        return {"code": 400, "message": "用户名或密码不能为空"}

    if len(username) > 64:
        return {"code": 400, "message": "用户名过长"}
    if len(password) < 6:
        return {"code": 400, "message": "密码长度至少 6 位"}

    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)

        # 1) 检查是否已存在
        cur.execute("SELECT id FROM users WHERE username=%s", (username,))
        existed = cur.fetchone()
        if existed:
            return {"code": 400, "message": "用户名已存在"}

        # 2) 插入新用户，默认角色为 user
        password_hash = hash_password(password)
        cur.execute(
            """
            INSERT INTO users (username, password_hash, role)
            VALUES (%s, %s, 'user')
            """,
            (username, password_hash),
        )
        user_id = cur.lastrowid
        conn.commit()

        # 3) 生成 token
        token = create_access_token(user_id, "user")

        return {
            "code": 200,
            "message": "注册成功",
            "data": {
                "token": token,
                "user": {
                    "id": user_id,
                    "username": username,
                    "role": "user",
                },
            },
        }
    finally:
        conn.close()


@app.post("/api/login")
def login(body: UserLoginReq):
    username = (body.username or "").strip()
    password = (body.password or "").strip()

    if not username or not password:
        return {"code": 400, "message": "用户名或密码不能为空"}

    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        cur.execute(
            "SELECT id, username, password_hash, role FROM users WHERE username=%s",
            (username,),
        )
        row = cur.fetchone()
        if not row:
            # 为了避免暴露“账号存在与否”，可以统一用同一个错误信息
            return {"code": 401, "message": "用户名或密码错误"}

        if not verify_password(password, row["password_hash"]):
            return {"code": 401, "message": "用户名或密码错误"}

        token = create_access_token(row["id"], row["role"])

        return {
            "code": 200,
            "message": "登录成功",
            "data": {
                "token": token,
                "user": {
                    "id": row["id"],
                    "username": row["username"],
                    "role": row["role"],
                },
            },
        }
    finally:
        conn.close()


@app.get("/api/me")
def get_me(current_user: dict = Depends(get_current_user)):
    """
    获取当前登录用户信息：
    - 需要在请求头里带 Authorization: Bearer <token>
    """
    return {
        "code": 200,
        "data": {
            "id": current_user["id"],
            "username": current_user["username"],
            "role": current_user["role"],
            "created_at": current_user.get("created_at"),
            "updated_at": current_user.get("updated_at"),
        },
    }


def pydantic_to_dict(model, *, exclude_unset: bool = False) -> dict:
    # Pydantic v2
    if hasattr(model, "model_dump"):
        return model.model_dump(exclude_unset=exclude_unset)
    # Pydantic v1
    return model.dict(exclude_unset=exclude_unset)


def db():
    """创建并返回一个数据库连接"""
    db_connector = DatabaseConnector()
    return db_connector.get_connection()


def make_title(text: str, limit: int = 40) -> str:
    t = (text or "").strip().replace("\n", " ")
    return (t[:limit] + "…") if len(t) > limit else (t or "未命名会话")


# 允许前端访问（开发期允许所有源；上线时改成你的前端域名）
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    # allow_origins=["*"],  # e.g. ["http://localhost:5173"]
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 前端读取的默认模型列表
DEFAULT_MODELS: List[str] = Config.get_default_models()


# ---------- 数据模型 ----------
class SceneRecommendReq(BaseModel):
    # user_question: str
    # scene_id: Optional[Union[int, str]] = None
    # user_id: Union[int, str]
    user_question: Optional[str] = None
    user_id: Optional[Union[int, str]] = None
    model: str
    top_k: int


class SceneItem(BaseModel):
    scene_id: Union[int, str]
    scene_name: str
    confidence: float


class AccountSubjectRecommendReq(BaseModel):
    user_question: Optional[str] = None
    scene: str
    user_id: Optional[Union[int, str]] = None
    model: str
    top_k: int


class AccountSubjectItem(BaseModel):
    subject_code: str
    subject_name: str
    confidence: float


class MessageIn(BaseModel):
    chat_id: Optional[int] = None
    user_id: int
    role: str  # 'user' | 'assistant' | 'system'
    content: str
    meta: Optional[Dict[str, Any]] = None


# ---------- API1：业务场景推荐 ----------
@app.post("/api/scene/recommend")
def recommend_scene(req: SceneRecommendReq):
    scenes = scene_recommender_instance.recommend(
        query=req.user_question,
        top_k=req.top_k,
        model=req.model
    )
    return {
        "code": 200,
        "message": "推荐成功",
        "data": {"scenes": scenes},
    }


# ---------- API2：会计科目推荐 ----------
@app.post("/api/account/subject/recommend")
def recommend_subject(req: AccountSubjectRecommendReq):
    result = subject_recommender_instance.recommend(
        user_question=req.user_question,
        scene=req.scene,
        top_k=req.top_k,
        model=req.model
    )
    return {
        "code": 200,
        "message": "科目推荐成功",
        "data": {
            "subjects": result['subject'],
        },
    }


# ---------- API3：搜索联想 ----------
def _has_fulltext_on_question_info(conn) -> bool:
    """检查 question_info 表是否存在 FULLTEXT 索引。"""
    cur = conn.cursor()
    cur.execute(QuestionMapper.check_fulltext_index())
    return (cur.fetchone() or [0])[0] > 0


@app.get("/api/suggest")
def suggest(q: str = Query(""), limit: int = Query(8)) -> Dict:
    kw_raw = (q or "").strip()
    if not kw_raw:
        return {"code": 200, "data": []}

    # 规范化 limit：1~15之间
    try:
        limit = int(limit)
    except Exception:
        limit = 8
    limit = max(1, min(limit, 10))  # 限制最大15条
    # 计算每类需要取的数量：各占一半，向下取整
    half_limit = limit // 2
    # 备用：如果其中一类不足，另一类补充（比如%加班只有3条，加班%则取limit-3=5条）

    # 分词+过滤停用词
    print("对查询进行分词以进行关键词检索...")
    query_tokens = list(jieba.cut_for_search(kw_raw))
    print(f"原始分词结果: {query_tokens}")

    filtered_tokens = [token for token in query_tokens if token.strip() and token not in STOP_WORDS]
    print(f"过滤停用词后结果: {filtered_tokens}")

    # 如果过滤后无有效分词，使用原始关键词
    if not filtered_tokens:
        terms = [t for t in re.split(r"\s+", kw_raw) if t]
        if not terms:
            terms = [kw_raw]
        filtered_tokens = terms

    conn = None
    try:
        conn = db()
        cur = conn.cursor(pymysql.cursors.DictCursor)
        core_token = filtered_tokens[0].lower()  # 核心关键词（如“加班”）

        # ========== 1. 分别查询两类结果：%加班（xx加班） 和 加班%（加班xx） ==========
        # 1.1 查询 %加班（关键词结尾，xx加班）的结果
        # 1.1 查询 %加班（包含加班且不以加班开头，即xx加班）的结果
        suffix_sql = """
            SELECT DISTINCT question 
            FROM question_info 
            WHERE question LIKE %s AND NOT question LIKE %s 
            ORDER BY LENGTH(question) ASC
            LIMIT %s;
        """
        # 参数：%加班%（包含加班）、加班%（以加班开头，要排除）、候选数量
        suffix_params = [f"%{core_token}%", f"{core_token}%", limit * 2]
        cur.execute(suffix_sql, suffix_params)
        suffix_matches = [row["question"] for row in cur.fetchall() or []]
        print(f"【xx加班】匹配结果（按长度排序）：{suffix_matches}")

        # 1.2 查询 加班%（以加班开头，即加班xx）的结果
        prefix_sql = """
            SELECT DISTINCT question 
            FROM question_info 
            WHERE question LIKE %s 
            ORDER BY LENGTH(question) ASC
            LIMIT %s;
        """
        prefix_params = [f"{core_token}%", limit * 2]
        cur.execute(prefix_sql, prefix_params)
        prefix_matches = [row["question"] for row in cur.fetchall() or []]
        print(f"【加班xx】匹配结果（按长度排序）：{prefix_matches}")

        # ========== 2. 按规则筛选结果：各取一半，不足则补 ==========
        # 2.1 取%加班的前N条（N=half_limit，不足则取全部）
        suffix_selected = suffix_matches[:half_limit]
        # 2.2 计算加班%需要取的数量：总limit - 已选的%加班数量
        prefix_need = limit - len(suffix_selected)
        prefix_selected = prefix_matches[:prefix_need]

        # ========== 3. 合并结果（%加班在前，加班%在后） ==========
        final_results = suffix_selected + prefix_selected
        # 最终兜底：如果总数仍不足limit，从剩余的两类结果中补充（可选）
        # （如果不需要补充，可省略这一步）
        if len(final_results) < limit:
            # 取%加班剩余的结果
            suffix_remaining = suffix_matches[half_limit:]
            final_results += suffix_remaining[:limit - len(final_results)]
            # 还不足则取加班%剩余的
            if len(final_results) < limit:
                prefix_remaining = prefix_matches[prefix_need:]
                final_results += prefix_remaining[:limit - len(final_results)]

        print(f"最终返回结果：{final_results}")
        return {"code": 200, "data": final_results}

    except Exception as e:
        print(f"搜索出错：{str(e)}，关键词：{kw_raw}")
        return {"code": 500, "data": [], "msg": "搜索失败"}
    finally:
        if conn:
            conn.close()



# ---------- 消息持久化：发送消息（可能新建会话） ----------
@app.post("/api/messages")
def post_message(m: MessageIn) -> Dict[str, Any]:
    if not m.content.strip():
        return {"code": 400, "message": "empty content"}

    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)

        # A) 无 chat_id -> 创建会话（标题来自首条 user 消息）
        chat_id = m.chat_id
        if chat_id is None:
            title = make_title(m.content, 40)
            cur.execute(
                ChatMapper.insert_chat(m.user_id, title),
                (m.user_id, title)
            )
            chat_id = cur.lastrowid

        # B) 写入消息
        meta_str = None if m.meta is None else str(m.meta).replace("'", '"')
        cur.execute(
            MessageMapper.insert_message(chat_id, m.role, m.content, meta_str),
            (chat_id, m.role, m.content, meta_str)
        )
        msg_id = cur.lastrowid

        # C) 更新会话更新时间
        cur.execute(ChatMapper.update_chat_timestamp(chat_id), (chat_id,))

        # D) 返回 chat 摘要
        cur.execute(ChatMapper.select_chat_by_id(chat_id), (chat_id,))
        chat_row = cur.fetchone()

        return {"code": 200, "message": "ok", "data": {
            "chat": chat_row,
            "message": {"id": msg_id}
        }}
    finally:
        conn.close()


# ---------- 查询用户会话列表 ----------
@app.get("/api/chats")
def list_chats(current_user: dict = Depends(get_current_user)) -> Dict[str, Any]:
    """
    返回当前登录用户的会话列表。
    不再从 query 拿 user_id，而是用 token 里的用户。
    """
    user_id = current_user["id"]

    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        cur.execute(ChatMapper.list_chats(user_id), (user_id,))
        return {"code": 200, "data": cur.fetchall()}
    finally:
        conn.close()


# ---------- 查询某会话消息 ----------
@app.get("/api/chats/{chat_id}/messages")
def list_messages(
    chat_id: int,
    current_user: dict = Depends(get_current_user),
) -> Dict[str, Any]:
    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)

        # 先确认这个 chat 属于当前用户（可在 ChatMapper 里实现）
        cur.execute("SELECT 1 FROM chats WHERE id=%s AND user_id=%s AND deleted_at IS NULL LIMIT 1",
                    (chat_id, current_user["id"]))
        if not cur.fetchone():
            # 要么 chat 不存在，要么不属于你
            raise HTTPException(status_code=404, detail="chat not found")

        # 再查消息
        cur.execute(MessageMapper.list_messages(chat_id), (chat_id,))
        return {"code": 200, "data": cur.fetchall()}
    finally:
        conn.close()



# ---------- 会话重命名 ----------
class ChatRenameReq(BaseModel):
    title: str


@app.patch("/api/chats/{chat_id}")
def rename_chat(chat_id: int, body: ChatRenameReq):
    new_title = (body.title or "").strip()
    if not new_title:
        return {"code": 400, "message": "title is empty"}
    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        # 先确认存在且未删除
        cur.execute(ChatMapper.check_chat_exists(chat_id), (chat_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="chat not found")

        # 更新标题与更新时间
        cur.execute(
            ChatMapper.rename_chat(body.title, chat_id),
            (body.title, chat_id)
        )

        # 返回最新摘要
        cur.execute(ChatMapper.select_chat_by_id(chat_id), (chat_id,))
        chat_row = cur.fetchone()
        return {"code": 200, "message": "ok", "data": chat_row}
    finally:
        conn.close()


# ---------- 会话删除（软删除） ----------
@app.delete("/api/chats/{chat_id}")
def delete_chat(chat_id: int):
    conn = db()
    try:
        cur = conn.cursor()
        # 幂等：不存在也算成功
        cur.execute(ChatMapper.check_chat_exists(chat_id), (chat_id,))
        row = cur.fetchone()
        if not row:
            return {"code": 200, "message": "ok"}

        # 软删除会话
        cur.execute(ChatMapper.soft_delete_chat(chat_id), (chat_id,))
        # 软删除消息（如你想物理删可改成 DELETE FROM messages WHERE chat_id=%s）
        cur.execute(MessageMapper.soft_delete_messages(chat_id), (chat_id,))

        return {"code": 200, "message": "ok"}
    finally:
        conn.close()


# ---------- 会话删除（硬删除） ----------
# @app.delete("/api/chats/{chat_id}")
# def delete_chat(chat_id: int):
#     conn = db()
#     try:
#         cur = conn.cursor()

#         # 可选：若需要鉴权，把 user_id 加到 WHERE 条件里
#         # 先检查是否存在（幂等：不存在就返回成功）
#         cur.execute("SELECT id FROM chats WHERE id=%s", (chat_id,))
#         row = cur.fetchone()
#         if not row:
#             return {"code": 200, "message": "ok"}

#         # —— 硬删除：先删子表，再删主表 —— #
#         cur.execute("DELETE FROM messages WHERE chat_id=%s", (chat_id,))
#         cur.execute("DELETE FROM chats WHERE id=%s", (chat_id,))

#         return {"code": 200, "message": "ok"}
#     finally:
#         conn.close()


# ====== 模板问题库（generated_questions.json） ======
class TemplateRow(BaseModel):
    id: str  # "sceneIdx-questionIdx"
    question: str
    scene: str


class TemplateUpdateReq(BaseModel):
    question: str
    scene: str


class TemplateBulkItem(BaseModel):
    scene: str  # 对应 business_scene
    question: str
    creator: Optional[str] = None  # 可选，前端没传就用默认


class TemplateBulkReq(BaseModel):
    items: List[TemplateBulkItem]


@app.get("/api/templates")
def list_templates(
        keyword: str = Query("", description="关键词：匹配 question/scene"),
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        user: dict = Depends(require_admin),
) -> Dict[str, Any]:
    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)

        kw = (keyword or "").strip()
        params: List[Any] = []

        where_sql = ""
        if kw:
            like = f"%{kw}%"
            where_sql = "WHERE question LIKE %s OR business_scene LIKE %s"
            params.extend([like, like])

        # 1) 统计总数
        cur.execute(QuestionMapper.list_templates(kw), params)
        row = cur.fetchone()
        total = int(row["cnt"] if row and "cnt" in row else 0)

        # 2) 分页查询
        offset = (page - 1) * page_size
        params_paged = params + [page_size, offset]

        cur.execute(
            QuestionMapper.list_templates_paginated(kw),
            params_paged,
        )
        rows = cur.fetchall()

        items = [
            {
                "id": str(r["id"]),  # 前端那边 id 是 string
                "question": r["question"] or "",
                "scene": r["business_scene"] or "",
            }
            for r in rows
        ]

        return {
            "code": 200,
            "data": {
                "total": total,
                "page": page,
                "page_size": page_size,
                "items": items,
            },
        }
    finally:
        conn.close()


@app.get("/api/templates/all")
def list_templates_all(
        keyword: str = Query("", description="关键词：匹配 question/scene"),
        user: dict = Depends(require_admin),
) -> Dict[str, Any]:
    print(">>> /api/templates/all called, keyword=", keyword)
    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)

        kw = (keyword or "").strip()
        params: List[Any] = []

        where_sql = ""
        if kw:
            like = f"%{kw}%"
            where_sql = "WHERE question LIKE %s OR business_scene LIKE %s"
            params.extend([like, like])

        sql = f"""
        SELECT id, question, business_scene
        FROM question_info
        {where_sql}
        ORDER BY id DESC
        """

        cur.execute(sql, params)
        rows = cur.fetchall()

        items = [
            {
                "id": str(r["id"]),
                "question": r["question"] or "",
                "scene": r["business_scene"] or "",
            }
            for r in rows
        ]

        return {
            "code": 200,
            "data": {
                "total": len(items),
                "items": items,
            },
        }
    finally:
        conn.close()


@app.get("/api/templates/{tpl_id}")
def get_template(tpl_id: str, user: dict = Depends(require_admin)) -> Dict[str, Any]:
    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        cur.execute(
            QuestionMapper.get_template(),
            (tpl_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="not found")

        item = {
            "id": str(row["id"]),
            "question": row["question"] or "",
            "scene": row["business_scene"] or "",
        }
        return {"code": 200, "data": item}
    finally:
        conn.close()


@app.put("/api/templates/{tpl_id}")
def update_template(tpl_id: str, body: TemplateUpdateReq, user: dict = Depends(require_admin),) -> Dict[str, Any]:
    conn = db()
    try:
        cur = conn.cursor()
        q = (body.question or "").strip()
        s = (body.scene or "").strip()

        cur.execute(
            QuestionMapper.update_template(),
            (q, s, tpl_id),
        )

        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="not found")

        return {"code": 200, "message": "updated"}
    finally:
        conn.close()


@app.delete("/api/templates/{tpl_id}")
def delete_template(tpl_id: str) -> Dict[str, Any]:
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute(QuestionMapper.delete_template(), (tpl_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="not found")
        return {"code": 200, "message": "deleted"}
    finally:
        conn.close()


@app.post("/api/templates/bulk")
def bulk_create_templates(items: List[TemplateBulkItem], user: dict = Depends(require_admin),) -> Dict[str, Any]:
    if not items:
        return {"code": 400, "message": "empty items"}

    conn = db()
    try:
        cur = conn.cursor()

        sql = """
        INSERT INTO question_info (business_scene, question, creator)
        VALUES (%s, %s, %s)
        """

        rows: List[tuple] = []
        for item in items:
            scene = (item.scene or "").strip()
            q = (item.question or "").strip()
            if not scene or not q:
                continue
            creator = (item.creator or "batch-import").strip() or "batch-import"
            rows.append((scene, q, creator))

        if not rows:
            return {"code": 400, "message": "no valid items"}

        cur.executemany(sql, rows)
        conn.commit()

        return {
            "code": 200,
            "data": {
                "inserted": cur.rowcount,
            },
        }
    finally:
        conn.close()


@app.get("/api/models", response_model=List[str])
async def get_models():
    return DEFAULT_MODELS


# ====== 映射规则库 ======
# 场景规则内容，与前端 RuleRow 对应（不含 id）
class RuleContent(BaseModel):
    scenes: List[str]
    conditions: Dict[str, str]
    subjectName: str
    sourceFile: str
    updatedAt: int


class RuleOut(RuleContent):
    id: int


class RuleCreate(RuleContent):
    pass


class RuleUpdate(RuleContent):
    pass


# 添加SentenceTransformer导入，用于生成向量
try:
    from sentence_transformers import SentenceTransformer, models
    SENTENCE_TRANSFORMER_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMER_AVAILABLE = False
    logging.warning("sentence_transformers not installed. Vector generation will be disabled.")

# 导入Milvus连接器
from mapper.milvus_connector import MilvusConnector
# 导入模型单例
from service.model_singleton import ModelSingleton

# 初始化SentenceTransformer模型（全局）
embedding_model = None
if SENTENCE_TRANSFORMER_AVAILABLE:
    try:
        # 获取场景模型配置
        scene_config = Config.get_scene_model_config()
        model_name_or_path = scene_config['model_path']
        
        # 使用模型单例加载模型
        model_singleton = ModelSingleton()
        embedding_model = model_singleton.load_model(model_name_or_path)
        logging.info("SentenceTransformer model loaded successfully")
    except Exception as e:
        logging.error(f"Failed to load SentenceTransformer model: {e}")

# 初始化Milvus连接器（全局）
milvus_connector = MilvusConnector()

# ---------- 场景规则：列表查询 ----------
@app.get("/api/rules")
def list_rules(user: dict = Depends(require_admin)) -> Dict[str, Any]:
    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        cur.execute(RuleMapper.list_rules())
        rows = cur.fetchall()

        result = []
        for row in rows:
            try:
                content = json.loads(row["scene_content"])
            except json.JSONDecodeError:
                continue

            result.append({
                "id": row["id"],
                "scenes": content.get("scenes", []),
                "conditions": content.get("conditions", {}),
                "subjectName": content.get("subjectName", ""),
                "sourceFile": content.get("sourceFile", ""),
                "updatedAt": content.get("updatedAt", 0),
            })

        return {"code": 200, "data": result}
    finally:
        conn.close()


def generate_scene_text_from_conditions(scenes: List[str]) -> str:
    """
    从层级场景列表生成场景文本
    
    Args:
        scenes: 层级场景列表
        
    Returns:
        str: 生成的场景文本
    """
    # 过滤掉值为"无"的场景
    filtered_scenes = [scene for scene in scenes if scene != "无"]
    
    # 如果没有有效场景，返回空字符串
    if not filtered_scenes:
        return ""
    
    return "_".join(filtered_scenes)


def generate_rule_text_from_content(content: Dict[str, Any]) -> str:
    """
    从规则内容生成规则文本
    
    Args:
        content: 规则内容字典
        
    Returns:
        str: 生成的规则文本
    """
    # 构造规则文本
    rule_parts = []
    
    # 添加场景信息
    scenes = content.get("scenes", [])
    if scenes:
        rule_parts.append("场景: " + ", ".join(scenes))
    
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
    
    return " | ".join(rule_parts)


def sync_rule_to_milvus(rule_id: int, rule_content: Dict[str, Any]) -> bool:
    """
    同步规则到Milvus
    
    Args:
        rule_id: 规则ID
        rule_content: 规则内容
        
    Returns:
        bool: 是否同步成功
    """
    try:
        if not embedding_model:
            logging.warning("Embedding model not available, skipping Milvus sync")
            return False
            
        if not milvus_connector.connected:
            if not milvus_connector.connect():
                logging.error("Failed to connect to Milvus")
                return False
        
        # 生成规则文本
        rule_text = generate_rule_text_from_content(rule_content)
        
        # 生成向量
        rule_vector = embedding_model.encode(
            rule_text,
            convert_to_numpy=True
        ).astype('float32')
        
        # 插入到Milvus
        success = milvus_connector.insert_rules([(rule_id, rule_text, rule_vector.tolist())])
        
        if success:
            logging.info(f"Successfully synced rule {rule_id} to Milvus")
        else:
            logging.error(f"Failed to sync rule {rule_id} to Milvus")
            
        return success
    except Exception as e:
        logging.error(f"Error syncing rule {rule_id} to Milvus: {e}")
        return False


def sync_scene_to_milvus(scene_id: int, scene_content: str) -> bool:
    """
    同步场景到Milvus
    
    Args:
        scene_id: 场景ID
        scene_content: 场景内容
        
    Returns:
        bool: 是否同步成功
    """
    try:
        if not embedding_model:
            logging.warning("Embedding model not available, skipping Milvus sync")
            return False
            
        if not milvus_connector.connected:
            if not milvus_connector.connect():
                logging.error("Failed to connect to Milvus")
                return False
        
        # 生成向量
        scene_vector = embedding_model.encode(
            scene_content,
            convert_to_numpy=True
        ).astype('float32')
        
        # 插入到Milvus
        success = milvus_connector.insert_scenes([(scene_id, scene_content, scene_vector.tolist())])
        
        if success:
            logging.info(f"Successfully synced scene {scene_id} to Milvus")
        else:
            logging.error(f"Failed to sync scene {scene_id} to Milvus")
            
        return success
    except Exception as e:
        logging.error(f"Error syncing scene {scene_id} to Milvus: {e}")
        return False


# ---------- 场景规则：单条新增 ----------
@app.post("/api/rules")
def create_rule(body: RuleCreate, user: dict = Depends(require_admin)) -> Dict[str, Any]:
    create_user_id = "system"
    body_dict = pydantic_to_dict(body)
    content_json = json.dumps(body_dict, ensure_ascii=False)

    conn = db()
    try:
        cur = conn.cursor()
        cur.execute(RuleMapper.insert_rule(), (content_json, 1, create_user_id))
        rule_id = cur.lastrowid
        
        # 处理场景同步
        scenes = body_dict.get("scenes", [])
        if scenes:
            scene_text = generate_scene_text_from_conditions(scenes)
            if scene_text:
                # 检查场景是否已存在
                cur.execute(SceneMapper.check_scene_exists_by_content(), (scene_text,))
                existing_scene = cur.fetchone()
                
                if existing_scene:
                    # 场景已存在，增加使用次数
                    scene_id = existing_scene["id"]
                    new_use_num = existing_scene["SceneUseNum"] + 1
                    cur.execute(SceneMapper.update_scene_use_num(), (scene_id, new_use_num,))
                    conn.commit()
                else:
                    # 场景不存在，插入新场景，使用次数为1
                    cur.execute(SceneMapper.insert_scene(), (scene_text, 1))
                    scene_id = cur.lastrowid
                    conn.commit()
                    
                    # 同步到Milvus
                    sync_scene_to_milvus(scene_id, scene_text)
        
        # 同步规则到Milvus
        sync_rule_to_milvus(rule_id, body_dict)

        return {
            "code": 200,
            "message": "ok",
            "data": {"id": rule_id, **body_dict},
        }
    finally:
        conn.close()


# ---------- 场景规则：批量导入 ----------
@app.post("/api/rules/bulk")
def bulk_create_rules(body: List[RuleCreate], user: dict = Depends(require_admin)) -> Dict[str, Any]:
    if not body:
        return {"code": 400, "message": "empty payload"}

    create_user_id = "system"

    conn = db()
    try:
        cur = conn.cursor()
        result: List[Dict[str, Any]] = []

        for item in body:
            item_dict = pydantic_to_dict(item)
            content_json = json.dumps(item_dict, ensure_ascii=False)

            cur.execute(RuleMapper.insert_rule(), (content_json, 1, create_user_id))
            rule_id = cur.lastrowid

            # 处理场景同步
            scenes = item_dict.get("scenes", [])
            if scenes:
                scene_text = generate_scene_text_from_conditions(scenes)
                if scene_text:
                    # 检查场景是否已存在
                    cur.execute(SceneMapper.check_scene_exists_by_content(), (scene_text,))
                    existing_scene = cur.fetchone()
                    
                    if existing_scene:
                        # 场景已存在，增加使用次数
                        scene_id = existing_scene["id"]
                        new_use_num = existing_scene["SceneUseNum"] + 1
                        cur.execute(SceneMapper.update_scene_use_num(), (new_use_num, scene_id))
                        conn.commit()
                    else:
                        # 场景不存在，插入新场景，使用次数为1
                        cur.execute(SceneMapper.insert_scene(), (scene_text, 1))
                        scene_id = cur.lastrowid
                        conn.commit()
                        
                        # 同步到Milvus
                        sync_scene_to_milvus(scene_id, scene_text)
            
            # 同步规则到Milvus
            sync_rule_to_milvus(rule_id, item_dict)
            
            result.append({"id": rule_id, **item_dict})

        conn.commit()
        return {"code": 200, "message": "ok", "data": result}
    finally:
        conn.close()


# ---------- 场景规则：更新 ----------
@app.put("/api/rules/{rule_id}")
def update_rule(rule_id: int, body: RuleUpdate, user: dict = Depends(require_admin)):
    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        cur.execute(RuleMapper.check_rule_exists(rule_id), (rule_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="rule not found")

        body_dict = pydantic_to_dict(body)
        content_json = json.dumps(body_dict, ensure_ascii=False)

        # 先获取旧规则的信息，以便更新场景使用计数
        old_rule_cur = conn.cursor(pymysql.cursors.DictCursor)
        old_rule_cur.execute("SELECT scene_content FROM rules_info WHERE id = %s", (rule_id,))
        old_rule_row = old_rule_cur.fetchone()
        
        if old_rule_row:
            try:
                old_content = json.loads(old_rule_row["scene_content"])
                old_scenes = old_content.get("scenes", [])
                old_scene_text = generate_scene_text_from_conditions(old_scenes)
                
                # 减少旧场景的使用次数
                if old_scene_text:
                    cur.execute(SceneMapper.get_scene_by_content(), (old_scene_text,))
                    existing_scene = cur.fetchone()
                    if existing_scene:
                        scene_id = existing_scene["id"]
                        new_use_num = existing_scene["SceneUseNum"] - 1
                        if new_use_num <= 0:
                            # 使用次数为0，删除场景
                            cur.execute(SceneMapper.delete_scene_by_id(), (scene_id,))
                            # 从Milvus中删除
                            try:
                                if milvus_connector.connected or milvus_connector.connect():
                                    milvus_connector.delete_scene_by_id(scene_id)
                            except Exception as e:
                                logging.error(f"Failed to delete scene {scene_id} from Milvus: {e}")
                        else:
                            # 更新使用次数
                            cur.execute(SceneMapper.update_scene_use_num(), (scene_id, new_use_num))
            except json.JSONDecodeError:
                pass  # 忽略旧规则解析错误

        cur.execute(RuleMapper.update_rule(), (content_json, rule_id))
        
        # 处理新场景同步
        scenes = body_dict.get("scenes", [])
        if scenes:
            scene_text = generate_scene_text_from_conditions(scenes)
            if scene_text:
                # 检查场景是否已存在
                cur.execute(SceneMapper.check_scene_exists_by_content(), (scene_text,))
                existing_scene = cur.fetchone()
                
                if existing_scene:
                    # 场景已存在，增加使用次数
                    scene_id = existing_scene["id"]
                    new_use_num = existing_scene["SceneUseNum"] + 1
                    cur.execute(SceneMapper.update_scene_use_num(scene_id, new_use_num))
                    conn.commit()
                else:
                    # 场景不存在，插入新场景，使用次数为1
                    cur.execute(SceneMapper.insert_scene(), (scene_text, 1))
                    scene_id = cur.lastrowid
                    conn.commit()
                    
                    # 同步到Milvus
                    sync_scene_to_milvus(scene_id, scene_text)
        
        # 同步规则到Milvus
        sync_rule_to_milvus(rule_id, body_dict)

        return {
            "code": 200,
            "message": "ok",
            "data": {"id": rule_id, **body_dict},
        }
    finally:
        conn.close()


# ---------- 场景规则：删除（软删） ----------
@app.delete("/api/rules/{rule_id}")
def delete_rule(rule_id: int, user: dict = Depends(require_admin),):
    conn = db()
    try:
        cur = conn.cursor(pymysql.cursors.DictCursor)
        cur.execute(RuleMapper.check_rule_exists(rule_id), (rule_id,))
        row = cur.fetchone()
        if not row:
            return {"code": 200, "message": "ok"}

        # 获取要删除的规则的场景信息
        cur.execute("SELECT scene_content FROM rules_info WHERE id = %s", (rule_id,))
        rule_row = cur.fetchone()
        
        if rule_row:
            try:
                content = json.loads(rule_row["scene_content"])
                scenes = content.get("scenes", [])
                scene_text = generate_scene_text_from_conditions(scenes)
                
                # 减少场景的使用次数
                if scene_text:
                    cur.execute(SceneMapper.get_scene_by_content(), (scene_text,))
                    existing_scene = cur.fetchone()
                    if existing_scene:
                        scene_id = existing_scene["id"]
                        new_use_num = existing_scene["SceneUseNum"] - 1
                        if new_use_num <= 0:
                            # 使用次数为0，删除场景
                            cur.execute(SceneMapper.delete_scene_by_id(), (scene_id,))
                            # 从Milvus中删除
                            try:
                                if milvus_connector.connected or milvus_connector.connect():
                                    milvus_connector.delete_scene_by_id(scene_id)
                            except Exception as e:
                                logging.error(f"Failed to delete scene {scene_id} from Milvus: {e}")
                        else:
                            # 更新使用次数
                            cur.execute(SceneMapper.update_scene_use_num(), (scene_id, new_use_num))
            except json.JSONDecodeError:
                pass  # 忽略规则解析错误

        cur.execute(RuleMapper.soft_delete_rule(rule_id), (rule_id,))
        
        # 从Milvus中删除规则
        try:
            if milvus_connector.connected or milvus_connector.connect():
                milvus_connector.delete_rule_by_id(rule_id)
        except Exception as e:
            logging.error(f"Failed to delete rule {rule_id} from Milvus: {e}")

        return {"code": 200, "message": "ok"}
    finally:
        conn.close()


# ---------- 场景规则：清空（软删全部） ----------
@app.delete("/api/rules")
def clear_all_rules(user: dict = Depends(require_admin),):
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute(RuleMapper.soft_delete_all_rules())
        
        # 清空scenes表
        cur.execute(SceneMapper.delete_all_scenes())
        
        # 清空Milvus中的所有规则和场景
        try:
            if milvus_connector.connected or milvus_connector.connect():
                milvus_connector.clear_rules_collection()
                milvus_connector.clear_scenes_collection()
        except Exception as e:
            logging.error(f"Failed to clear data from Milvus: {e}")

        return {"code": 200, "message": "ok"}
    finally:
        conn.close()


if __name__ == "__main__":
    uvicorn.run(app, port=8000)

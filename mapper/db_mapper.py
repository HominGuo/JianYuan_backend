"""
Database operations mapper module
Contains all SQL queries used in the application
"""

from typing import List, Dict, Any, Optional, Union


class ChatMapper:
    """Mapper for chat related operations"""
    
    @staticmethod
    def insert_chat(user_id: int, title: str) -> str:
        """Insert a new chat"""
        return "INSERT INTO chats (user_id, title) VALUES (%s, %s)"
    
    @staticmethod
    def update_chat_timestamp(chat_id: int) -> str:
        """Update chat updated_at timestamp"""
        return "UPDATE chats SET updated_at = NOW(3) WHERE id = %s"
    
    @staticmethod
    def select_chat_by_id(chat_id: int) -> str:
        """Select chat by id"""
        return "SELECT id, title, updated_at FROM chats WHERE id = %s"
    
    @staticmethod
    def list_chats(user_id: int) -> str:
        """List chats for a user"""
        return """
            SELECT id, title, updated_at
            FROM chats
            WHERE user_id=%s AND deleted_at IS NULL
            ORDER BY updated_at DESC
            LIMIT 500
        """
    
    @staticmethod
    def rename_chat(new_title: str, chat_id: int) -> str:
        """Rename a chat"""
        return "UPDATE chats SET title=%s, updated_at=NOW(3) WHERE id=%s"
    
    @staticmethod
    def check_chat_exists(chat_id: int) -> str:
        """Check if chat exists and not deleted"""
        return "SELECT id FROM chats WHERE id=%s AND deleted_at IS NULL"
    
    @staticmethod
    def soft_delete_chat(chat_id: int) -> str:
        """Soft delete a chat"""
        return "UPDATE chats SET deleted_at=NOW(3) WHERE id=%s"


class MessageMapper:
    """Mapper for message related operations"""
    
    @staticmethod
    def insert_message(chat_id: int, role: str, content: str, meta_str: Optional[str]) -> str:
        """Insert a new message"""
        return "INSERT INTO messages (chat_id, role, content, meta) VALUES (%s, %s, %s, %s)"
    
    @staticmethod
    def list_messages(chat_id: int) -> str:
        """List messages for a chat"""
        return """
            SELECT id, role, content, created_at
            FROM messages
            WHERE chat_id=%s AND deleted_at IS NULL
            ORDER BY created_at ASC
            LIMIT 2000
        """
    
    @staticmethod
    def soft_delete_messages(chat_id: int) -> str:
        """Soft delete messages for a chat"""
        return "UPDATE messages SET deleted_at=NOW(3) WHERE chat_id=%s"


class QuestionMapper:
    """Mapper for question related operations"""
    
    @staticmethod
    def check_fulltext_index() -> str:
        """Check if fulltext index exists on question_info table"""
        return """
          SELECT COUNT(*)
          FROM information_schema.STATISTICS
          WHERE TABLE_SCHEMA = DATABASE()
            AND TABLE_NAME = 'question_info'
            AND INDEX_TYPE = 'FULLTEXT'
        """
    
    @staticmethod
    def suggest_with_fulltext(boolean_expr: str, first_term: str, limit: int) -> str:
        """Suggest questions with fulltext search"""
        return """
          SELECT question
          FROM question_info
          WHERE MATCH(question) AGAINST (%s IN BOOLEAN MODE)
          ORDER BY
            INSTR(LOWER(question), LOWER(%s)) ASC,
            CHAR_LENGTH(question) ASC
          LIMIT %s
        """



    # 新增的通过关键词模糊查询问题和场景对的方法
    @staticmethod
    def search_questions_by_keyword(keyword: str) -> str:
        """Search questions and scenes by keyword in both fields"""
        return """
          SELECT question, business_scene
          FROM question_info
          WHERE question LIKE %s
          ORDER BY
            INSTR(LOWER(question), LOWER(%s)) ASC,
            CHAR_LENGTH(question) ASC
            
            LIMIT 200
        """
    
    # 新增的通过关键词模糊查询业务场景的方法
    @staticmethod
    def search_scene_by_keyword(keyword: str) -> str:
        """Search business scenes by keyword"""
        return """
          SELECT  business_scene
          FROM question_info
          WHERE business_scene LIKE %s
          ORDER BY
            INSTR(LOWER(business_scene), LOWER(%s)) ASC,
            CHAR_LENGTH(business_scene) ASC
            
        LIMIT 100
        """

    @staticmethod
    def suggest_with_like(terms_count: int, first_term: str, limit: int) -> str:
        """Suggest questions with LIKE search"""
        wh = " AND ".join(["LOWER(question) LIKE %s" for _ in range(terms_count)])
        return f"""
          SELECT question
          FROM question_info
          WHERE {wh}
          ORDER BY
            INSTR(LOWER(question), LOWER(%s)) ASC,
            CHAR_LENGTH(question) ASC
          LIMIT %s
        """
    
    @staticmethod
    def list_templates(keyword: str = "") -> str:
        """List templates with optional keyword filter"""
        if keyword:
            return "SELECT COUNT(*) AS cnt FROM question_info WHERE question LIKE %s OR business_scene LIKE %s"
        else:
            return "SELECT COUNT(*) AS cnt FROM question_info"
    
    @staticmethod
    def list_templates_paginated(keyword: str = "") -> str:
        """List templates with pagination"""
        if keyword:
            return """
            SELECT id, business_scene, question
            FROM question_info
            WHERE question LIKE %s OR business_scene LIKE %s
            ORDER BY id DESC
            LIMIT %s OFFSET %s
            """
        else:
            return """
            SELECT id, business_scene, question
            FROM question_info
            ORDER BY id DESC
            LIMIT %s OFFSET %s
            """
    
    @staticmethod
    def get_template() -> str:
        """Get template by id"""
        return """
            SELECT id, business_scene, question
            FROM question_info
            WHERE id = %s
            """
    
    @staticmethod
    def update_template() -> str:
        """Update template"""
        return """
            UPDATE question_info
            SET question = %s,
                business_scene = %s
            WHERE id = %s
            """
    
    @staticmethod
    def delete_template() -> str:
        """Delete template"""
        return "DELETE FROM question_info WHERE id = %s"


class RuleMapper:
    """Mapper for rule related operations"""
    
    @staticmethod
    def list_rules() -> str:
        """List active rules"""
        return """
            SELECT id, scene_content
            FROM rules_info
            WHERE status = 1
            ORDER BY id ASC
        """
    
    @staticmethod
    def insert_rule() -> str:
        """Insert a new rule"""
        return """
            INSERT INTO rules_info (scene_content, status, create_user_id)
            VALUES (%s, %s, %s)
        """
    
    @staticmethod
    def check_rule_exists(rule_id: int) -> str:
        """Check if rule exists and is active"""
        return "SELECT id FROM rules_info WHERE id=%s AND status=1"
    
    @staticmethod
    def update_rule() -> str:
        """Update rule"""
        return """
            UPDATE rules_info
            SET scene_content=%s, update_time=NOW()
            WHERE id=%s
        """
    
    @staticmethod
    def soft_delete_rule(rule_id: int) -> str:
        """Soft delete rule"""
        return """
            UPDATE rules_info
            SET status=0, update_time=NOW()
            WHERE id=%s
        """
    
    @staticmethod
    def soft_delete_all_rules() -> str:
        """Soft delete all active rules"""
        return """
            UPDATE rules_info
            SET status=0, update_time=NOW()
            WHERE status=1
        """


class SceneMapper:
    """Mapper for scene related operations"""
    
    @staticmethod
    def list_scenes() -> str:
        """List all scenes"""
        return """
            SELECT id, scene_content, SceneUseNum, create_time
            FROM scenes
            ORDER BY id ASC
        """
    
    @staticmethod
    def insert_scene() -> str:
        """Insert a new scene"""
        return """
            INSERT INTO scenes (scene_content, SceneUseNum)
            VALUES (%s, %s)
        """
    
    @staticmethod
    def check_scene_exists_by_content() -> str:
        """Check if scene exists by content"""
        return "SELECT id, SceneUseNum FROM scenes WHERE scene_content = %s"
    
    @staticmethod
    def get_scene_by_content() -> str:
        """Get scene by content"""
        return """
            SELECT id, scene_content, SceneUseNum, create_time
            FROM scenes
            WHERE scene_content = %s
        """
    
    @staticmethod
    def update_scene_use_num() -> str:
        """Update scene use count"""
        return """
            UPDATE scenes
            SET SceneUseNum = %s
            WHERE id = %s
        """
    
    @staticmethod
    def delete_scene_by_id() -> str:
        """Delete scene by id"""
        return "DELETE FROM scenes WHERE id = %s"
    
    @staticmethod
    def delete_all_scenes() -> str:
        """Delete all scenes"""
        return "DELETE FROM scenes"
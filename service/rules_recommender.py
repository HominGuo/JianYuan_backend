from openai import OpenAI
import json
from config import Config
from pymilvus import connections, Collection
# 引入模型单例
from service.model_singleton import ModelSingleton


class SubjectRecommender:
    def __init__(self,
                 model_path=None,
                 api_key=None,
                 base_url=None):
        
        # 获取配置
        model_config = Config.get_subject_model_config()
        milvus_config = Config.get_milvus_config()
        
        # 使用传入的参数或配置文件中的默认值
        model_path = model_path or model_config['model_path']
        api_key = api_key or model_config['api_key']
        base_url = base_url or model_config['base_url']


        print("正在加载向量化模型...")
        # 使用单例模式加载模型
        model_singleton = ModelSingleton()
        self.model = model_singleton.load_model(model_path)
        print("向量化模型加载完成。")

        # 连接到Milvus数据库
        print("正在连接到Milvus数据库...")
        connections.connect(
            alias="default",
            host=milvus_config['host'],
            port=milvus_config['port']
        )
        self.rules_collection = Collection("rules_milvus")
        self.rules_collection.load()
        print("成功连接到Milvus数据库并加载业务规则集合。")


        self.llm_client = OpenAI(api_key=api_key, base_url=base_url)
        self.llm_model = "qwen-plus"

    def _retrieve_similar_records(self, input_text: str, top_k: int = 10):
        input_vector = self.model.encode([input_text], convert_to_numpy=True).astype('float32')
        
        # 使用Milvus进行检索
        search_params = {"metric_type": "L2", "params": {"nprobe": 10}}
        results = self.rules_collection.search(
            data=input_vector.tolist(),
            anns_field="rule_vector",
            param=search_params,
            limit=top_k,
            output_fields=["rule_text"]
        )
        
        # 返回搜索到的结果
        similar_records = []
        for hit in results[0]:
            rule_text = hit.entity.get("rule_text")
            similar_records.append(rule_text)
        
        return similar_records

    def _call_model_for_best_match(self, input_text: str, candidate_json: list, model: str):
        prompt = f"""
        你是一个财务系统中的科目匹配专家，现在需要根据输入文本判断其会被映射到哪一个借方科目名称。
        相似记录里面是数据库中与输入文本相似度比较高的几条记录。
        请你推断输入文本会被映射到哪个借方科目名称。

        【输入文本】：{input_text}
        【相似记录】：
        {candidate_json}

        请你严格按照以下格式输出返回一个json格式的结果，不要返回其他任何别的内容,
        {{
          "最佳匹配借方科目":"你觉得最合适的借方科目名称",
        }}
        """
        try:
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    response = self.llm_client.chat.completions.create(
                        model=model,
                        messages=[
                            {"role": "system", "content": "你是一个财务系统中的科目匹配专家。"},
                            {"role": "user", "content": prompt}
                        ],
                        temperature=0.1,
                    )
                    print(response)
                    # 首先尝试从 content 获取内容
                    content_str = response.choices[0].message.content

                    # 如果 content 为空或者不包含有效内容，尝试从 reasoning_content 获取
                    if not content_str:
                        content_str = response.choices[0].message.reasoning_content

                    if not content_str:
                        raise ValueError("大模型返回内容为空")

                    if content_str.startswith("```json"):
                        content_str = content_str[7:].strip()
                    if content_str.endswith("```"):
                        content_str = content_str[:-3].strip()
                    result = json.loads(content_str)

                    return result
                except Exception as retry_error:
                    print(f"[ERROR] 第 {attempt + 1} 次调用大模型失败: {retry_error}")
        except Exception as e:
            print(f"[ERROR] 未知错误: {e}")
            return {"最佳匹配借方科目": candidate_json[0]["借方科目名称"], "理由": "默认选择第一个候选"}

    def recommend(self, user_question: str, scene: str, top_k: int = 10, model: str = "qwen-plus"):
        # 组装输入文本，和milvus
        input_text = f"业务场景: {scene}\n用户查询: {user_question}"

        candidates = self._retrieve_similar_records(scene, top_k=top_k)
        if not candidates:
            return {"subject": "无法推荐科目", "reason": "没有找到相似记录"}

        result = self._call_model_for_best_match(input_text, candidates, model=model)

        return {"subject": result.get("最佳匹配借方科目"), "reason": result.get("理由")}

# 单例模式
subject_recommender_instance = SubjectRecommender()
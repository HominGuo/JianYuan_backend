from openai import OpenAI
import json
import jieba
import re
from mapper.db_connector import DatabaseConnector
from mapper.db_mapper import QuestionMapper, SceneMapper
from config import Config
from collections import Counter
from pymilvus import connections, Collection
from utils.stop_keywords import STOP_WORDS
# 引入模型单例
from service.model_singleton import ModelSingleton


class SceneRecommender:
    def __init__(self,
                 model_path=None,
                 api_key=None,
                 base_url=None):
        
        # 获取配置
        model_config = Config.get_scene_model_config()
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
        self.scene_collection = Collection("scenes_milvus")
        self.scene_collection.load()
        print("成功连接到Milvus数据库并加载业务场景集合。")

        self.llm_client = OpenAI(api_key=api_key, base_url=base_url)
        self.llm_model = "qwen-plus"

    def _hybrid_search(self, query: str, top_k: int = 10):
        """
        执行混合检索（分词后语义 + 原始查询语义）。
        """
        print(f"\n开始对查询 '{query}' 进行混合检索...")

        # 步骤 A: 获取关键词
        filtered_tokens = self.getquery_tokens(query)

        # 步骤 B: 基于分词的语义检索
        token_semantic_results = []
        if filtered_tokens:
            print("对过滤后的分词进行语义检索...")
            token_query = " ".join(filtered_tokens)
            token_query_vector = self.model.encode([token_query], convert_to_numpy=True).astype('float32')
            
            # 使用Milvus进行检索
            search_params = {"metric_type": "L2", "params": {"nprobe": 10}}
            results = self.scene_collection.search(
                data=token_query_vector.tolist(),
                anns_field="scene_vector",
                param=search_params,
                limit=top_k,
                output_fields=["scene_name"]
            )
            
            token_semantic_results = [hit.entity.get("scene_name") for hit in results[0]]
            print(f"分词语义检索找到 {len(token_semantic_results)} 个匹配项。")
        else:
            print("过滤后分词为空，跳过分词语义检索。")

        # 步骤 C: 基于原始查询的语义检索
        print("对原始查询进行语义检索...")
        query_vector = self.model.encode([query], convert_to_numpy=True).astype('float32')
        
        # 使用Milvus进行检索
        search_params = {"metric_type": "L2", "params": {"nprobe": 10}}
        results = self.scene_collection.search(
            data=query_vector.tolist(),
            anns_field="scene_vector",
            param=search_params,
            limit=top_k,
            output_fields=["scene_name"]
        )
        
        query_semantic_results = [hit.entity.get("scene_name") for hit in results[0]]
        print(f"原始查询语义检索找到 {len(query_semantic_results)} 个匹配项。")

        # 合并检索结果并去重，同时保持顺序
        combined_results = list(dict.fromkeys(token_semantic_results + query_semantic_results))

        print(f"最终检索到 {len(combined_results)} 个候选场景。")
        return combined_results

    def getquery_tokens(self, query: str):
        print("对查询进行分词以进行关键词检索...")
        query_tokens = list(jieba.cut_for_search(query))
        print(f"原始分词结果: {query_tokens}")

        filtered_tokens = [token for token in query_tokens if token.strip() and token not in STOP_WORDS]
        print(f"过滤停用词后结果: {filtered_tokens}")
        return filtered_tokens

    def _llm_recommend(self, query: str, candidates: list, model: str, history_records: list = None):
        prompt = f"""
        你是一个智能业务场景推荐助手。
        根据用户输入的查询，从以下候选业务场景中选择最相关的5-10个场景。

        用户查询: "{query}"

        候选业务场景:
        {', '.join(candidates)}
        
        还有一些用户相似查询和业务场景的历史记录，可以参考:
        {history_records}
        
        现在有要求如下，请你严格遵守每一个要求：
        1. 返回的场景必须是候选业务场景里面的。
        2. 返回的场景数量不超过10个。
        3. 返回的格式必须是一个json，且格式必须如下：
        {{
          "最佳匹配业务场景列表":"业务场景1，业务场景2，业务场景3，业务场景4，业务场景5....",
        }}
        4. 请不要返回其他任何无关内容。
        """
        try:
            max_retries = 10
            for attempt in range(max_retries):
                print(f"调用大模型进行推荐，尝试次数 ({attempt + 1}/{max_retries})...")
                try:
                    response = self.llm_client.chat.completions.create(
                        model=model,
                        messages=[
                            {"role": "system", "content": "你是一个智能业务场景推荐助手，你必须返回一个有效的JSON对象。"},
                            {"role": "user", "content": prompt}
                        ],
                        response_format={"type": "json_object"}
                    )
                    print(response)
                    
                    # 首先尝试从 content 获取内容
                    content_str = response.choices[0].message.content
                    
                    # 如果 content 为空或者不包含有效内容，尝试从 reasoning_content 获取
                    if not content_str:
                        content_str = response.choices[0].message.reasoning_content
                    
                    if not content_str:
                        raise ValueError("大模型返回内容为空")

                    # 清理字符串，移除可能的Markdown标记
                    if content_str.startswith("```json"):
                        content_str = content_str[7:].strip()
                    if content_str.endswith("```"):
                        content_str = content_str[:-3].strip()

                    # 解析JSON
                    result_json = json.loads(content_str)
                    scenes_value = result_json.get("最佳匹配业务场景列表")

                    scenes_list = []
                    if isinstance(scenes_value, str):
                        # 如果返回的是一个长字符串，则按中英文逗号分割
                        scenes_list = [s.strip() for s in re.split(r'[，,]', scenes_value) if s.strip()]
                    elif isinstance(scenes_value, list):
                        # 如果返回的直接是列表
                        scenes_list = scenes_value
                    else:
                        # 如果格式不正确，则抛出异常以触发重试
                        raise ValueError("JSON中'最佳匹配业务场景列表'的值不是预期的字符串或列表格式")

                    if not scenes_list:
                        raise ValueError("解析后的场景列表为空")

                    return scenes_list
                except Exception as retry_error:
                    print(f"重试失败 ({attempt + 1}/{max_retries}): {retry_error}")
        except Exception as e:
            print(f"调用大模型或解析JSON失败: {e}")
            return {"scenes": candidates[:5]}  # 返回部分候选场景

    def recommend(self, query: str, top_k: int = 10, model: str = "qwen-plus"):
        # 使用混合搜索代替原来的_search_candidates
        candidates = self._hybrid_search(query, top_k=top_k)

        # 对用户输入分词，然后模糊查询数据表question_info得到历史记录, 再对历史记录去重
        query_tokens = self.getquery_tokens(query)
        history_records = []

        # 如果有分词结果，则查询数据库获取历史记录，查询的内容有两个，
        # 第一个包含关键词的业务场景模糊匹配，第二个是包含关键词的历史问题和答案对，作为提示案例

        if query_tokens:
            try:
                # 创建数据库连接器实例
                db_connector = DatabaseConnector()

                # 收集所有关键词的查询结果
                all_records = []
                all_scenes = []
                for token in query_tokens:
                    # 使用 QuestionMapper 中的方法查询历史问题和答案对
                    sql_question = QuestionMapper.search_questions_by_keyword(token)
                    records = db_connector.execute_query(sql_question, (f"%{token}%", f"%{token}%"))
                    all_records.extend(records)

                    # 查询包含关键词的业务场景
                    sql_scene = QuestionMapper.search_scene_by_keyword(token)
                    scenes = db_connector.execute_query(sql_scene, (f"%{token}%", f"%{token}%"))
                    all_scenes.extend(scenes)


                # 历史记录可能太多，我们需要统计出现的频次，然后选取前20个最频繁的作为提示案例
                new_candidates = []
                if all_records:
                    # 统计频次，
                    record_tuples = [(record['question'], record['business_scene']) for record in all_records]
                    record_counts = Counter(record_tuples)
                    top_records = record_counts.most_common(20)
                    history_records = [{'question': rec[0], 'business_scene': rec[1]} for rec, count in top_records]

                    # 将问题对中出现的业务场景加入到new_candidates
                    scenes_from_records = [rec[1] for rec, count in top_records]
                    new_candidates.extend(scenes_from_records)
                    # 包含关键词的业务场景也可能太多，我们需要统计出现的频次，然后选取前20个最频繁的业务场景加入candidates

                if all_scenes:
                    # 统计业务场景的频次
                    scene_list = [scene_record['business_scene'] for scene_record in all_scenes]
                    scene_counts = Counter(scene_list)
                    top_scenes = scene_counts.most_common(20)
                    new_candidates = [scene for scene, count in top_scenes]
                    print(f"从数据库场景中提取了 {len(new_candidates)} 个高频场景。")

                # 合并并去重
                if new_candidates:
                    # 将数据库中找到的场景放在前面，然后是向量检索的场景
                    candidates = list(dict.fromkeys(new_candidates + candidates))

            except Exception as e:
                print(f"数据库查询或处理时出错: {e}")
                # 如果数据库查询失败，继续使用空的history_records

        # 打印candidates以调试，同时打印总共有几个候选场景
        print(f"共有候选场景: {len(candidates)}")
        print(f"候选场景: {candidates}")
        if not candidates:
            return []

        recommended_scene_list = self._llm_recommend(query, candidates, model=model, history_records=history_records)
        
        # 对大模型返回的结果校验，确保每个场景确实存在，通过查询数据库中是否有这个业务场景，
        # 去除因为幻觉生成的无效场景，且限制返回的场景数量不超过5个
        validated_scenes = []
        if recommended_scene_list:
            db_connector = DatabaseConnector()
            for scene in recommended_scene_list:
                # 查询数据库中是否存在该场景
                sql = SceneMapper.check_scene_exists_by_content()
                result = db_connector.execute_query(sql, (scene,))
                if result:
                    # 场景存在，添加到验证列表
                    validated_scenes.append(scene)
                else:
                    print(f"警告: 大模型生成的场景 '{scene}' 在数据库中不存在，已过滤掉")
        
        # 限制返回的场景数量不超过5个
        validated_scenes = validated_scenes[:5]
        
        return validated_scenes

# 单例模式
scene_recommender_instance = SceneRecommender()
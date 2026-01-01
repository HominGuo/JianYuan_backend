import re
import json

from openai import OpenAI


from config import Config



model_config = Config.get_scene_model_config()
api_key = model_config['api_key']
base_url = model_config['base_url']
llm_client = OpenAI(api_key=api_key, base_url=base_url)


def _llm_recommend(query: str, candidates: list, model: str, history_records: list = None):
    prompt = f"""
    你是一个智能业务场景推荐助手。
    根据用户输入的查询，从以下候选业务场景中选择最相关的5-10个场景。

    用户查询: "{query}"

    候选业务场景:
    {', '.join(candidates)}

    还有一些用户相似查询和业务场景的历史记录，可以参考:
    {history_records}

    重点：请你严格按照以下格式输出返回一个json格式的结果，不要返回其他任何别的内容,返回的场景必须是候选业务场景里面的,且数量在5-10个之间。
    {{
      "最佳匹配业务场景列表":"业务场景1，业务场景2，业务场景3，业务场景4，业务场景5....",
    }}
    """
    try:
        max_retries = 10
        for attempt in range(max_retries):
            print(f"调用大模型进行推荐，尝试次数 ({attempt + 1}/{max_retries})...")
            try:
                response = llm_client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "你是一个智能业务场景推荐助手，你必须返回一个有效的JSON对象"},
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


# Prepare test data
query = "如何申请年假"
candidates = [
    "员工请假申请流程",
    "年假申请操作指南",
    "病假申请流程",
    "出差申请流程",
    "加班申请流程",
    "事假申请流程",
    "婚假申请流程",
    "产假申请流程",
    "调休申请流程",
    "离职申请流程"
]

# Get model from configuration
model = "deepseek-v3.2"  # Using specific model for testing

history_records = [
    {"question": "怎么请年假", "business_scene": "年假申请操作指南"},
    {"question": "年假最多几天", "business_scene": "假期政策查询"}
]



# Call the method
result = _llm_recommend(query, candidates, model, history_records)

print("推荐结果:", result)


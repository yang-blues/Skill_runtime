
from langchain_openai import ChatOpenAI

from utils.env_utils import QWEN_API_KEY, QWEN_BASE_URL

llm = ChatOpenAI(
    model='qwen3.8-max-0902',
    api_key=QWEN_API_KEY,
    base_url=QWEN_BASE_URL,
)
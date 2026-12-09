import os

from dotenv import load_dotenv

load_dotenv(override=True)

QWEN_API_KEY=os.getenv("QWEN_KEY")
QWEN_BASE_URL=os.getenv("QWEN_BASE_URL")
POSTGRES_URI = os.getenv("POSTGRES_URI")
SKILL_DIR=os.getenv("SKILL_DIR")

LANGFUSE_SECRET_KEY=os.getenv("LANGFUSE_SECRET_KEY")
LANGFUSE_PUBLIC_KEY=os.getenv("LANGFUSE_PUBLIC_KEY")
LANGFUSE_BASE_URL=os.getenv("LANGFUSE_BASE_URL")
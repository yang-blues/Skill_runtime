import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

from agent.graph import create_agent_graph
from infrastructure.checkpointer import managed_postgres_checkpointer

load_dotenv()

POSTGRES_URI = os.getenv("POSTGRES_URI")

if not POSTGRES_URI:
    raise ValueError("缺少POSTGRES_URI环境变量")


@asynccontextmanager
async def lifespan(app:FastAPI):
    """管理应用级资源"""
    async with managed_postgres_checkpointer(
        db_uri=POSTGRES_URI,
        min_size=1,
        max_size=10,
    ) as checkpointer:
        #应用启动时创建Graph
        app.state.graph =await create_agent_graph(checkpointer)

        yield

        #应用退出后，连接池由上下文管理器自动关闭

app = FastAPI(lifespan=lifespan)
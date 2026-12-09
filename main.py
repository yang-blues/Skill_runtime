
from contextlib import asynccontextmanager
from fastapi import FastAPI
from agent.graph import create_agent_graph
from infrastructure.checkpointer import managed_postgres_checkpointer
from runtime.observability.langfuse_client import init_langfuse, shutdown_langfuse
from utils.env_utils import POSTGRES_URI
from utils.log_utils import log
from api.chat import router as chat_router
from api.approval import router as approval_router

@asynccontextmanager
async def lifespan(app:FastAPI):
    """管理应用级资源"""
    #初始化Langfuse(失败不影响业务启动)
    init_langfuse()
    try:
        if not POSTGRES_URI:
            raise ValueError("缺少POSTGRES_URI环境变量")
        async with managed_postgres_checkpointer(
            db_uri=POSTGRES_URI,
            min_size=1,
            max_size=10,
        ) as checkpointer:
            #应用启动时创建Graph
            app.state.graph = create_agent_graph(checkpointer)
            log.info("Langgraph初始化成功")
            yield

        #应用退出后，连接池由上下文管理器自动关闭
    finally:
        #关闭Langfuse
        shutdown_langfuse()
        log.info("Langfuse资源已释放")

app = FastAPI(lifespan=lifespan)

app.include_router(chat_router, prefix="/api", tags=["Chat"])
app.include_router(approval_router, prefix="/api", tags=["Approval"])
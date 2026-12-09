from fastapi import APIRouter, Request, HTTPException

from api.response import build_agent_response
from api.user_chat_dto import ChatRequest
from runtime.observability.langfuse_callback import create_langfuse_handler
from utils.log_utils import log

router = APIRouter()
@router.post("/chat")
async def chat(request:ChatRequest, app_request:Request):
    """
    Agent聊天接口
    """
    #获取应用启动时创建的Graph
    graph = app_request.app.state.graph
    #创建请求级别LangFuse Handler
    handler = create_langfuse_handler()

    callbacks = [handler] if handler else []

    #LangGraph配置
    config = {
        "configurable":{
            "thread_id":request.thread_id,
        },
        "callbacks":callbacks,
        "run_name":"chat",
        "metadata":{
            "thread_id":request.thread_id,
        }
    }
    inputs = {
        "messages":[
            {"role":"user","content":request.message}
        ]
    }

    try:
        #执行Agent
        result = await graph.ainvoke(inputs,config=config)

        return build_agent_response(
            result=result,
            thread_id=request.thread_id,
        )
    except Exception:
        log.error("Agent聊天接口执行失败")
        raise HTTPException(
            status_code=500,
            detail="Agent执行失败"
        )


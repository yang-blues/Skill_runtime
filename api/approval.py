from langgraph.types import Command

from fastapi import APIRouter, Request, HTTPException

from api.response import build_agent_response
from api.user_approval_dto import ApprovalRequest
from runtime.observability.langfuse_callback import create_langfuse_handler
from utils.log_utils import log

router = APIRouter()

@router.post("/approval")

async def approval(request : ApprovalRequest,app_request:Request):
    """
    Agent人工审批与工作流恢复接口(目前我们约定只向graph传递布尔类型数据)
    """

    graph = app_request.app.state.graph

    #创建请求级Langfuse Handler
    handler = create_langfuse_handler()

    callbacks = [handler] if handler else []
    config = {
        "configurable":{
            "thread_id": request.thread_id,
        },
        "callbacks":callbacks,
        "run_name":"approval",
        "metadata":{
            "thread_id":request.thread_id,
        }
    }

    #将审批决定转换成布尔值
    approved = request.decision =="yes"

    try:
        #恢复原有工作流
        result = await graph.ainvoke(
            Command(resume=approved),
            config=config,
        )
        return build_agent_response(
            result=result,
            thread_id=request.thread_id,
        )
    except Exception:
        log.error("Agent审批恢复失败")

        raise HTTPException(
            status_code=500,
            detail = "Agent工作流恢复失败"
        )
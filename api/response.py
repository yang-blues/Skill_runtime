from fastapi.encoders import jsonable_encoder
from langchain_core.messages import AIMessage


def build_agent_response(result:dict,thread_id:str) -> dict:
    """
    统一处理LangGraph执行结果
    """

    #提取最后一条AI消息
    reply = None

    messages = result.get("messages",[])

    for message in reversed(messages):
        if isinstance(message,AIMessage):
            if message.content:
                reply = message.content
                break

    #提取中断信息
    interrupts = result.get("__interrupt__",())

    interrupt_data = [
        {
            "id":item.id,
            "value":item.value
        }
        for item in interrupts
    ]
    #判断工作流状态
    status = "waiting_approval" if interrupts else "completed"

    return jsonable_encoder({
        "thread_id":thread_id,
        "status":status,
        "reply":reply,
        "interrupts":interrupt_data,
    })

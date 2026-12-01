from langchain_core.runnables import RunnableLambda
from langgraph.prebuilt import ToolNode

from runtime.tool.interceptor import ToolInterceptor
from runtime.tool.tool_middleware_wrapper import ToolMiddlewareWrapper
from runtime.tool.tool_registy import ToolPolicyRegistry


def create_tool_node(
        tools:list,
        tool_policy_registry:ToolPolicyRegistry,
        middleware_manager,
):
    """
    创建带执行策略拦截的工具节点。

    Args:
        tools: 当前 Agent 可使用的工具列表。
        tool_policy_registry: 全局工具策略注册表。
        middleware_manager: 中间件管理器

    Returns:
        配置了执行策略的 ToolNode。
    """
    interceptor = ToolInterceptor(tool_policy_registry)

    wrapper = ToolMiddlewareWrapper(
        middleware_manager=middleware_manager,
        interceptor=interceptor,
    )
    return ToolNode(
        tools=tools,
        handle_tool_errors=False,
        wrap_tool_call=wrapper.tool_call_wrapper,
        awrap_tool_call=wrapper.async_tool_call_wrapper,)




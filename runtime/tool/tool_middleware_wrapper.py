from langchain_core.messages import ToolMessage
from langgraph.types import interrupt

from runtime.middleware.tool.context import ToolMiddlewareContext
from runtime.middleware.tool.decision import ToolMiddlewareAction
from runtime.middleware.tool.manager import ToolMiddlewareManager
from runtime.middleware.tool.result import ToolMiddlewareResult
from runtime.tool.interceptor import ToolInterceptor


class ToolMiddlewareWrapper:
    """
    组合 Tool Middleware 和 ToolInterceptor

    执行顺序：
    Before Middleware
        ->ToolInterceptor
        ->Original Tool
        -> After Middleware
    """
    def __init__(self,
                 middleware_manager: ToolMiddlewareManager,
                 interceptor: ToolInterceptor, ):
        self.middleware_manager = middleware_manager
        self.interceptor = interceptor

    @staticmethod
    def _build_error_tool_message(request,reason:str) -> ToolMessage:
        """构造工具拒绝执行时的错误消息"""
        tool_call = request.tool_call

        return ToolMessage(
            content=reason,
            tool_call_id=tool_call["id"],
            name=tool_call["name"],
            status="error",
        )
    @staticmethod
    def _build_context(request) -> ToolMiddlewareContext:
        """构建当前工具调用的治理上下文"""

        return ToolMiddlewareContext.from_tool_call(
            request.tool_call,
        )

    def _run_before(self,context,request) -> ToolMessage | None:
        """执行 Before Middleware ,并处理审批决策"""
        decision = self.middleware_manager.execute_before(context)

        if decision.action == ToolMiddlewareAction.DENY:
            return self._build_error_tool_message(
                request,
                decision.reason,)

        if decision.action == ToolMiddlewareAction.REQUIRE_APPROVAL:
            approved = interrupt({
                "type":"tool_approved",
                "tool_name":context.tool_name,
                "tool_call_id":context.tool_call_id,
                "arguments":dict(context.arguments),
                "reason":decision.reason,
            })
            #只接受明确的True,其他恢复值均视为拒绝
            if approved is not True:
                return self._build_error_tool_message(
                    request,
                    "用户未批准此次工具调用",
                )
        return None

    def _run_after(
            self,
            context:ToolMiddlewareContext,
            result,) -> ToolMessage | None:
        """执行 After Middleware"""

        is_error = (
            isinstance(result,ToolMessage)
            and result.status == "error"
        )

        middleware_result = ToolMiddlewareResult(
            value=result,
            is_error=is_error,
        )
        processed = self.middleware_manager.execute_after(
            context,
            middleware_result,
        )
        return processed.value

    def tool_call_wrapper(self,request,execute):
        """同步工具调用包装器"""
        context = self._build_context(request)

        #1.执行前置治理
        denied_result = self._run_before(context,request)

        if denied_result is not None:
            return denied_result
        #2.执行工具（包含重试，超时，日志）
        result = self.interceptor.tool_call_interceptor(
            request,
            execute,
        )
        #3.执行后置治理
        return self._run_after(context,result)

    async def async_tool_call_wrapper(self,request,execute):
        """异步工具调用包装器"""

        context = self._build_context(request)
        #1.执行前置治理
        denied_result = self._run_before(context,request)

        if denied_result is not None:
            return denied_result

        #2.执行工具（包含超时，重试，日志）
        result = await self.interceptor.async_tool_call_interceptor(
            request,
            execute,
        )
        #3.执行后置治理
        return self._run_after(context,result)

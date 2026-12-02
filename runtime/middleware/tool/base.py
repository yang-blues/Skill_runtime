"""BeforeMiddleware的约定框架接口，不需要强制继承基类"""
from typing import Protocol

from runtime.middleware.tool.context import ToolMiddlewareContext
from runtime.middleware.tool.decision import ToolMiddlewareDecision
from runtime.middleware.tool.result import ToolMiddlewareResult


#Protocol实现结构性子类型，只要一个类具备相同的属性，方法签名，检查器类型就认为实现了这个协议不用写class X(BeforeMiddleware)
class ToolBeforeMiddleware(Protocol):
    """
    工具执行前的Middleware接口。

    负责在工具真正执行之前进行治理判断
    """
    #把name定义成属性，而不是普通方法
    @property
    def name(self) -> str:
        """Middleware唯一名称"""
        ...

    def before(
            self,
            context:ToolMiddlewareContext,
    ) -> ToolMiddlewareDecision:
        """
        执行前治理。

        返回：
            ALLOW:允许执行
            DENY:拒绝执行
            REQUIRE_APPROVAL:需要人工审批
        """

        ...
class ToolAfterMiddleware(Protocol):
    """
    工具执行后的Middleware接口

    负责检查，修改和规范化工具执行结果
    """
    @property
    def name(self) -> str:
        """Middleware 唯一名称"""
        ...

    def after(
            self,
            context:ToolMiddlewareContext,
            result:ToolMiddlewareResult,
    ) -> ToolMiddlewareResult:
        """
        执行后处理。

        返回处理后的 MiddlewareResult
        """
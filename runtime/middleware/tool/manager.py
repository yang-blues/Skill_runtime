"""管理Middleware并组织执行"""
from collections.abc import Iterable

from runtime.middleware.tool.base import (
    ToolBeforeMiddleware,
    ToolAfterMiddleware,
)
from runtime.middleware.tool.context import ToolMiddlewareContext
from runtime.middleware.tool.decision import (
    ToolMiddlewareAction,
    ToolMiddlewareDecision,
)
from runtime.middleware.tool.result import ToolMiddlewareResult

class ToolMiddlewareManager:
    """
    Middleware 调度管理器
    负责：
    1.管理Before Middleware
    2.管理After Middleware
    3.按顺序执行 Before Middleware
    4.按顺序执行 After Middleware
    """
    def __init__(
            self,
            before_middlewares: Iterable[ToolBeforeMiddleware] | None = None,
            after_middlewares: Iterable[ToolAfterMiddleware] | None = None,):
        self._before_middlewares = []
        self._after_middlewares = []
        if before_middlewares is not None:
            for middleware in before_middlewares:
                self.register_before(middleware)

        if after_middlewares is not None:
            for middleware in after_middlewares:
                self.register_after(middleware)

    def register_before(self, middleware: ToolBeforeMiddleware) -> None:
        """注册 Before Middleware"""
        self._validate_middleware(middleware)
        self._validate_unique_name(
            middleware.name,
            self._before_middlewares,
        )
        self._before_middlewares.append(middleware)

    def register_after(self, middleware: ToolAfterMiddleware) -> None:
        """注册 After Middleware"""
        self._validate_middleware(middleware)
        self._validate_unique_name(
            middleware.name,
            self._after_middlewares,
        )
        self._after_middlewares.append(middleware)

    @staticmethod
    def _validate_middleware(middleware) -> None:
        """校验Middleware 的基本接口"""
        name_val = getattr(middleware, "name", None)
        #完全没有name属性/None/不是字符串，也不是可调用
        if name_val is None:
            raise TypeError("Middleware必须提供字符串name属性")
        if callable(name_val):
            raise TypeError("name不能是可调用对象，必须是字符串属性(请使用@property)")
        if not isinstance(name_val, str):
            raise TypeError("Middleware name必须是字符串")
        if not name_val.strip():
            raise ValueError("Middleware name 必须是非空字符串")

    @staticmethod
    def _validate_unique_name(name,middlewares) -> None:
        """同一阶段不允许重复名称"""
        if any(item.name == name for item in middlewares):
            raise ValueError(f"Middleware 名称重复：{name}")

    def execute_before(self,
                       context: ToolMiddlewareContext,
                       )-> ToolMiddlewareDecision :
        """
        按顺序执行 Before Middleware

        遇到 DENY或REQUIRE_APPROVAL时立即短路
        """
        for middleware in self._before_middlewares:
            decision = middleware.before(context)

            if not isinstance(decision, ToolMiddlewareDecision):
                raise TypeError(
                    f"Middleware{middleware.name}"
                    "必须返回MiddlewareDecision"
                )

            if decision.action != ToolMiddlewareAction.ALLOW:
                return decision

        return ToolMiddlewareDecision.allow()

    def execute_after(
            self,
            context: ToolMiddlewareContext,
            result: ToolMiddlewareResult,
    )-> ToolMiddlewareResult:
        """
        按顺序执行 After Middleware

        上一个Middleware的输出会传递给下一个Middleware
        """
        current_result = result

        for middleware in self._after_middlewares:
            next_result = middleware.after(
                context,
                current_result,
            )

            if not isinstance(next_result, ToolMiddlewareResult):
                raise TypeError(
                    f"Middleware{middleware.name}"
                    "必须返回MiddlewareResult"
                )
            current_result = next_result

        return current_result

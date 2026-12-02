"""描述Middleware对当前调用做出的治理决策"""
from dataclasses import dataclass
from enum import Enum


class ToolMiddlewareAction(Enum):
    """Middleware 治理决策类型"""

    ALLOW = "allow"  #允许执行，继续执行下一个Middleware
    DENY = "deny" #拒绝执行，终止治理链，返回拒绝结果
    REQUIRE_APPROVAL = "require_approval" #需要人工审批，暂停执行，等待审批结果


@dataclass(frozen=True,slots=True)
class ToolMiddlewareDecision:
    """
    Middleware 治理决策结果

    action : 治理决策类型
    reason : 决策原因
    """
    action: ToolMiddlewareAction
    reason : str | None = None

    def __post_init__(self):
        #1.校验决策类型
        if not isinstance(self.action, ToolMiddlewareAction):
            raise TypeError("action 必须是 MiddlewareAction类型")

        if self.reason is not None:
            if not isinstance(self.reason,str):
                raise TypeError("reason 必须是字符串或None")
            if not self.reason.strip():
                raise ValueError("reason 不能是空字符串")

        #3.DENY和REQUIRE_APPROVAL必须提供原因
        if self.action in (
                ToolMiddlewareAction.DENY,
                ToolMiddlewareAction.REQUIRE_APPROVAL,
        ) and self.reason is None:
            raise ValueError(
                f"{self.action.value} 决策必须提供 reason"
            )

    @classmethod
    def allow(cls, reason: str | None = None) -> "ToolMiddlewareDecision":
        """创建允许执行的决策"""
        return cls(
            action=ToolMiddlewareAction.ALLOW,
            reason=reason,
        )

    @classmethod
    def deny(cls, reason: str) -> "ToolMiddlewareDecision":
        """创建拒绝执行的决策"""
        return cls(
            action=ToolMiddlewareAction.DENY,
            reason=reason,
        )

    @classmethod
    def require_approval(cls, reason: str) -> "ToolMiddlewareDecision":
        """创建需要人工审批的决策"""
        return cls(
            action=ToolMiddlewareAction.REQUIRE_APPROVAL,
            reason=reason,
        )
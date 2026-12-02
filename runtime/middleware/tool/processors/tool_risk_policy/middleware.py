"""工具风险策略中间件"""
from runtime.middleware.tool.context import ToolMiddlewareContext
from runtime.middleware.tool.decision import ToolMiddlewareDecision
from runtime.middleware.tool.policies import ToolRiskPolicyRegistry


class ToolRiskPolicyMiddleware:
    """工具风险策略中间件

    根据ToolRiskPolicyRegistry中的配置，
    决定工具是否允许执行，是否需要人工确认
    """
    def __init__(self,registry: ToolRiskPolicyRegistry):
        if not isinstance(registry, ToolRiskPolicyRegistry):
            raise TypeError(
                "registry必须是ToolRiskPolicyRegistry类型"
            )
        self._registry = registry

    @property
    def name(self) -> str:
        return "tool_risk_policy"

    def before(
            self,
            context: ToolMiddlewareContext,
    ) -> ToolMiddlewareDecision:
        """执行工具风险检测"""

        #1.查询工具风险策略
        try:
            policy = self._registry.get_policy(context.tool_name)
        except KeyError:
            #未配置风险策略的工具，一律拒绝执行
            return ToolMiddlewareDecision.deny(
                f"工具{context.tool_name}没有配置风险策略，拒绝执行",
            )
        #2.检查工具是否启用
        if not policy.enabled:
            reason = (
                policy.description
                or f"工具{context.tool_name}当前已被禁用"
            )
            return ToolMiddlewareDecision.deny(reason)
        #3.检查是否需要人工确认
        if policy.approval_required:
            reason = (
                f"工具{context.tool_name}"
                f"属于{policy.risk_level.value}风险等级，"
                f"需要人工确认后才能执行。"
            )
            if policy.description:
                reason += f"原因：{policy.description}"
            return ToolMiddlewareDecision.require_approval(reason)
        #4.允许执行
        return ToolMiddlewareDecision.allow()
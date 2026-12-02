from runtime.middleware.tool.policies import ToolRiskPolicy, RiskLevel
from runtime.tool.tool_policy import ToolPolicy, ToolType


TOOL_POLICY_CONFIG = {
    "load_skill": ToolPolicy(
        tool_type=ToolType.SAFE,
        timeout=10,
        max_attempts=3,
        retryable=True,
    ),

    "read_resource": ToolPolicy(
        tool_type=ToolType.SAFE,
        timeout=20,
        max_attempts=3,
        retryable=True,
    ),

    "run_script": ToolPolicy(
        tool_type=ToolType.SENSITIVE,
        timeout=15,
        max_attempts=1,
        retryable=False,
    ),
    "list_skills": ToolPolicy(
        tool_type=ToolType.SAFE,
        timeout=10,
        max_attempts=3,
        retryable=True,
    ),

    "refresh_skills": ToolPolicy(
        tool_type=ToolType.SAFE,
        timeout=20,
        max_attempts=3,
        retryable=True,
    ),
    "unload_skill": ToolPolicy(
        tool_type=ToolType.SENSITIVE,
        timeout=15,
        max_attempts=1,
        retryable=False,
    ),
    "reload_skill": ToolPolicy(
        tool_type=ToolType.SENSITIVE,
        timeout=15,
        max_attempts=1,
        retryable=False,
    ),

}

TOOL_RISK_POLICY_CONFIG = {
    "load_skill": ToolRiskPolicy(
        risk_level=RiskLevel.LOW,
        enabled=True,
        approval_required=False,
        description="加载 Skill 到当前 Agent 上下文",
    ),

    "read_resource": ToolRiskPolicy(
        risk_level=RiskLevel.LOW,
        enabled=True,
        approval_required=False,
        description="读取 Skill 目录下的资源文件",
    ),

    "run_script": ToolRiskPolicy(
        risk_level=RiskLevel.CRITICAL,
        enabled=True,
        approval_required=True,
        description="执行 Python 脚本，可能产生文件读写或网络访问等副作用",
    ),

    "list_skills": ToolRiskPolicy(
        risk_level=RiskLevel.LOW,
        enabled=True,
        approval_required=False,
        description="查询当前可用的 Skill 列表",
    ),

    "refresh_skills": ToolRiskPolicy(
        risk_level=RiskLevel.MEDIUM,
        enabled=True,
        approval_required=False,
        description="重新扫描 Skill 目录并更新 Skill Registry",
    ),

    "unload_skill": ToolRiskPolicy(
        risk_level=RiskLevel.MEDIUM,
        enabled=True,
        approval_required=False,
        description="从当前 Agent 上下文中卸载 Skill",
    ),

    "reload_skill": ToolRiskPolicy(
        risk_level=RiskLevel.MEDIUM,
        enabled=True,
        approval_required=False,
        description="重新加载 Skill 并更新当前 Agent 上下文",
    ),
}


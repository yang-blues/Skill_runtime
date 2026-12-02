"""工具风险策略模型与注册表"""
from dataclasses import dataclass
from enum import Enum
from typing import Mapping, Any, Iterable


class RiskLevel(str, Enum):
    LOW = "low"           #只读，无明显副作用    直接放行
    MEDIUM = "medium"     #有一定影响，但可恢复   根据策略判断
    HIGH = "high"         #可能产生重要业务副作用 需要人工确认
    CRITICAL = "critical" #高危，不可轻易撤销    强制人工确认

@dataclass(frozen=True,slots=True)
class ToolRiskPolicy:
    """单个工具的风险治理策略,我们仅仅设置风险等级但是是否需要人工确认依旧要更新这个这个字段，和我们人为定义的风险等级其实没有必然关系"""

    risk_level: RiskLevel

    # 是否必须经过人工确认
    approval_required: bool = False

    # 是否允许执行
    enabled: bool = True

    # 策略说明
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.risk_level, RiskLevel):
            raise TypeError("risk_level 把必须是RiskLevel类型")

        if not isinstance(self.approval_required, bool):
            raise TypeError("approval_required必须是bool类型")

        if not isinstance(self.enabled, bool):
            raise TypeError("enable必须是bool类型")

        if not isinstance(self.description, str):
            raise TypeError("description必须是字符串")

        #CRITICAL工具要求人工确认
        if (
            self.risk_level == RiskLevel.CRITICAL
            and not self.approval_required
        ):
            raise ValueError(
                "CRITICAL风险等级要求人工确认"
            )

class ToolRiskPolicyRegistry:
    """工具风险策略注册表

    负责：
    1.管理工具名称与风险策略的映射关系
    2.验证策略配置
    3.检查实际工具与配置策略是否匹配
    4.初始化完成后冻结注册表
    """

    def __init__(self) :
        self._policies:dict[str, ToolRiskPolicy] = {}
        self._frozen = False

    @property
    def is_frozen(self) -> bool:
        """当前注册表是否已经冻结"""
        return self._frozen

    def register(
            self,
            tool_name:str,
            policy:ToolRiskPolicy,) -> None:
        """注册单个工具风险策略"""
        #检查是否已经冻结
        self._ensure_mutable()
        #注册之前做参数校验
        self._validata_entry(tool_name, policy)

        if tool_name in self._policies:
            raise KeyError(
                f"Tool {tool_name}不允许重复注册"
            )
        self._policies[tool_name] = policy

    def registry_all(
            self,
            policy:Mapping[str, ToolRiskPolicy],
    ) -> None:
        """批量注册

        全部成功后才提交，避免部分注册。
        """
        #检查是否已经冻结
        self._ensure_mutable()

        if not isinstance(policy, Mapping):
            raise TypeError("policies 必须是Mapping")

        new_policies : dict[str, ToolRiskPolicy] = {}
        #第一阶段：验证并构建临时字典
        for tool_name, policy in policy.items():
            # 注册之前做参数校验
            self._validata_entry(tool_name, policy)

            if tool_name in new_policies:
                raise KeyError(
                    f"批量注册中存在重复工具：{tool_name}"
                )

            if tool_name in self._policies:
                raise KeyError(
                    f"Tool{tool_name}不允许重复注册"
                )
            new_policies[tool_name] = policy
        #第二阶段：全部验证成功后提交
        self._policies.update(new_policies)

    def get_policy(self, tool_name:str) -> ToolRiskPolicy:
        """获取指定工具的风险策略"""
        if tool_name not in self._policies:
            raise KeyError(
                f"Tool{tool_name}没有注册风险策略"
            )
        return self._policies[tool_name]

    def has_policy(self,tool_name:str) -> bool:
        """判断工具是否已注册风险策略"""
        return tool_name in self._policies

    def list_tools(self) -> list[str]:
        """返回已经注册的工具名称"""
        return list(self._policies.keys())

    def freeze(self) -> None:
        """冻结注册表，禁止后续修改"""
        self._frozen = True

    def __len__(self) -> int:
        return len(self._policies)

    def _ensure_mutable(self) -> None:
        """检查注册表是否允许修改"""

        if self._frozen:
            raise RuntimeError(
                "ToolRiskPolicyRegistry已冻结，不能修改"
            )

    @staticmethod
    def _validata_entry(tool_name: str, policy: ToolRiskPolicy) -> None:
        """验证单挑配置策略"""
        if(
            not isinstance(tool_name, str)
            or not tool_name.strip()
        ):
            raise ValueError(
                "tool_name必须是非空字符串"
            )

        if not isinstance(policy, ToolRiskPolicy):
            raise TypeError(
                "policy必须是ToolRiskPolicy类型"
            )

    @staticmethod
    def _get_tool_name(tool:Any) -> str:
        """获取工具名称

        兼容Langchain BaseTool和普通Python Callable
        """
        tool_name = getattr(tool,"name",None)
        if tool_name is None:
            tool_name = getattr(tool,"__name__",None)

        if (
            not isinstance(tool_name,str)
            or not tool_name.strip()
        ):
            raise ValueError(
                f"无法获取有效的工具名称：{tool!r}"
            )
        return tool_name

    def initialize(
            self,
            tools:Iterable[Any],
            policy_config:Mapping[str,ToolRiskPolicy],)->None:
        """根据实际工具列表初始化风险策略注册表

        初始化过程：
        1.检查配置类型
        2.获取实际工具名称并检查重复
        3.检查缺失策略和多余策略
        4.批量注册策略
        5.冻结注册表
        """
        self._ensure_mutable()

        if not isinstance(policy_config, Mapping):
            raise TypeError(
                "policy_config必须是Mapping"
            )
        #第一阶段：获取实际工具名称并检查重复
        tool_names:list[str] = []
        for tool in tools:
            tool_name = self._get_tool_name(tool)
            if tool_name in tool_names:
                raise ValueError(
                    f"实际工具列表存在重复工具：{tool_name}"
                )
            tool_names.append(tool_name)
        #第二阶段：验证配置名称
        for tool_name,policy in policy_config.items():
            self._validata_entry(tool_name, policy)

        actual_names = set(tool_names)
        policy_names = set(policy_config.keys())
        #第三阶段：检查配置是否完整
        #有工具但是没有配置策略的
        missing_policies = actual_names - policy_names
        #有策略但是工具不存在的
        unknown_policies = policy_names - actual_names
        if missing_policies or unknown_policies:
            raise ValueError(
                "工具与风险策略配置不匹配："
                f"缺失策略={sorted(missing_policies)},"
                f"多余策略={sorted(unknown_policies)}"
            )
        #第四阶段：批量注册
        self.registry_all(policy_config)
        #第五阶段：初始化成功后冻结
        self.freeze()

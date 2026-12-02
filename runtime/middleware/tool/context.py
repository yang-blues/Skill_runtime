"""描述当前工具调用的治理上下文"""
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping, Any

#frozen=True,实例创建之后不能直接给实例属性重新赋值，slots,不生成实例的_dict_,固定允许的属性列表
@dataclass(frozen=True,slots=True)
class ToolMiddlewareContext:
    """
    Middleware 执行上下文

    当前阶段只保存工具治理所需要的信息，
    不直接依赖LangChain和ToolCallRequest
    """
    tool_name: str               #当前调用的工具名称
    tool_call_id: str            #当前Tool Call的唯一标识
    arguments:Mapping[str, Any]  #模型传递的工具参数
    metadata:Mapping[str, Any] = field(default_factory=dict)#其他治理上下文的扩展信息


    def __post_init__(self):
        """dataclass构造完成之后自动执行的钩子，用来做校验和二次包装"""
        #1.校验工具名称
        if not isinstance(self.tool_name, str) or not self.tool_name.strip():
            raise ValueError("tool_name 必须是非空字符串")
        #2.校验Tool Call ID
        if not isinstance(self.tool_call_id, str) or not self.tool_call_id.strip():
            raise ValueError("tool_call_id 必须是非空字符串")
        #3.校验 arguments
        if not isinstance(self.arguments, Mapping):
            raise TypeError("arguments 必须是Mapping结构")
        #4.校验 metadata
        if not isinstance(self.metadata, Mapping):
            raise TypeError("metadata 必须是Mapping类型")
        # 5. 创建只读映射，避免 Middleware 随意修改上下文
        object.__setattr__(
            self,
            "arguments",
            MappingProxyType(dict(self.arguments))
        )

        object.__setattr__(
            self,
            "metadata",
            MappingProxyType(dict(self.metadata))
        )
    #调用时不需要先创建实例，可以直接用类名.方法
    @classmethod
    def from_tool_call(cls,
                       tool_call: Mapping[str, Any],
                       metadata: Mapping[str, Any] | None = None) -> "ToolMiddlewareContext":
        """
        从通用Tool Call字典构建MiddlewareContext

        不要求调用方传入LangChain的具体请求类型
        """
        if not isinstance(tool_call, Mapping):
            raise TypeError("tool_call 必须是Mapping类型")

        return cls(
            tool_name=tool_call.get("name"),
            tool_call_id=tool_call.get("id"),
            arguments=tool_call.get("args",{}),
            metadata=metadata or {}
        )
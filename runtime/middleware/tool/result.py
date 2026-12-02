"""接受工具执行返回的结果"""
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True,slots=True)
class ToolMiddlewareResult:
    """
    Middleware之间传递的工具执行结果。

    value:
        当前工具执行结果，允许是任意类型
    is_error:
        当前结果是否代表工具执行失败
    """

    value: Any
    is_error: bool = False
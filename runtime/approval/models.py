from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Mapping, Any


class ApprovalSource(Enum):
    """审批请求来源"""

    TOOL_MIDDLEWARE = "tool_middleware" #工具中间件发起审批
    GRAPH_NODE = "graph_node"           #Graph单个节点内部主动发起审批
    GRAPH_LEVEL = "graph_level"         #Graph全局层面发起审批

class ApprovalStatus(Enum):
    """审批生命周期状态"""

    PENDING = "pending"     #待审批
    APPROVED = "approved"   #已通过
    REJECTED = "rejected"   #已驳回
    EXPIRED = "expired"     #已过期
    CANCELLED = "cancelled" #已取消

@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    """审批请求输入模型"""

    idempotency_key: str   #幂等键
    source: ApprovalSource #审批来源

    payload: Mapping[str, Any]#待审批的原始载荷，审批核心数据

    reason: str #审批原因/提示文案

    # Graph 执行上下文
    thread_id: str | None = None

    # 工具调用上下文
    tool_call_id: str | None = None
    tool_name: str | None = None

    # Graph Node 上下文
    node_name: str | None = None

    def __post_init__(self):
        if not isinstance(self.idempotency_key, str) or not self.idempotency_key.strip():
            raise ValueError("idempotency_key 必须是非空字符串")

        if not isinstance(self.source, ApprovalSource):
            raise TypeError("source 必须是 ApprovalSource")

        if not isinstance(self.payload, Mapping):
            raise TypeError("payload 必须是 Mapping")

        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason 必须是非空字符串")

        if self.thread_id is not None and not self.thread_id.strip():
            raise ValueError("thread_id 不能为空字符串")

        if self.tool_call_id is not None and not self.tool_call_id.strip():
            raise ValueError("tool_call_id 不能为空字符串")

        if self.tool_name is not None and not self.tool_name.strip():
            raise ValueError("tool_name 不能为空字符串")

        if self.node_name is not None and not self.node_name.strip():
            raise ValueError("node_name 不能为空字符串")

        # 顶层只读，避免外部直接修改请求内容
        object.__setattr__(
            self,
            "payload",
            MappingProxyType(dict(self.payload))
        )

@dataclass(frozen=True, slots=True)
class ApprovalRecord:
    """完整审批记录"""

    #审批记录唯一ID
    approval_id: str

    #原始审批请求
    request: ApprovalRequest

    #审批内容摘要，用于幂等校验
    payload_hash: str

    #审批状态
    status: ApprovalStatus = ApprovalStatus.PENDING

    #时间信息
    created_at: datetime = field(
        default_factory=lambda: datetime.now().astimezone()
    )

    updated_at: datetime = field(
        default_factory=lambda: datetime.now().astimezone()
    )
    decided_at: datetime | None = None
    #审批人及审批人意见
    decided_by: str | None = None
    decision_comment: str | None = None

    def __post_init__(self):
        if not isinstance(self.approval_id, str) or not self.approval_id.strip():
            raise ValueError("approval_id 必须是非空字符串")

        if not isinstance(self.request, ApprovalRequest):
            raise TypeError("request 必须是 ApprovalRequest")

        if not isinstance(self.payload_hash, str) or not self.payload_hash.strip():
            raise ValueError("payload_hash 必须是非空字符串")

        if not isinstance(self.status, ApprovalStatus):
            raise TypeError("status 必须是 ApprovalStatus")

        for name in ("created_at", "updated_at"):
            value = getattr(self, name)
            if not isinstance(value, datetime) or value.utcoffset() is None:
                raise ValueError(f"{name} 必须是带时区的 datetime")

        if self.decided_at is not None:
            if (
                    not isinstance(self.decided_at, datetime)
                    or self.decided_at.utcoffset() is None
            ):
                raise ValueError("decided_at 必须是带时区的 datetime")

        if self.status == ApprovalStatus.PENDING and self.decided_at is not None:
            raise ValueError("PENDING 状态不能设置 decided_at")

        if self.status in {
            ApprovalStatus.APPROVED,
            ApprovalStatus.REJECTED,
            ApprovalStatus.EXPIRED,
            ApprovalStatus.CANCELLED,
        } and self.decided_at is None:
            raise ValueError("审批进入终态时必须设置 decided_at")
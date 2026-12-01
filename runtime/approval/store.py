from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from runtime.approval.models import ApprovalRecord, ApprovalStatus


class CreateApprovalStatus(Enum):
    """审批记录创建结果"""

    CREATED = "created"  #创建中
    ALREADY_EXISTS = "already_exists"#已存在

@dataclass(frozen=True, slots=True)
class CreateApprovalResult:
    """创建审批记录的结果。"""

    record: ApprovalRecord
    status: CreateApprovalStatus


class TransitionStatus(Enum):
    """审批状态转换结果。"""

    UPDATED = "updated"     #修改中
    NOT_FOUND = "not_found" #没找到
    STATUS_MISMATCH = "status_mismatch"#状态不匹配


@dataclass(frozen=True, slots=True)
class TransitionApprovalResult:
    """审批状态转换结果。"""

    status: TransitionStatus
    record: ApprovalRecord | None

class ApprovalStore(Protocol):
    """审批记录存储接口

    具体存储后端负责实现原子创建，查询和条件状态更新
    不负责审批业务规则是否合法
    """

    def create_if_absent(
            self,
            record: ApprovalRecord,
    ) -> CreateApprovalResult:
        """按幂等键创建记录。

        如果幂等键已存在，返回已存在的记录，不覆盖。
        """

    def get_by_id(
            self,
            approval_id: str,
    ) -> ApprovalRecord | None:
        """根据审批 ID 查询记录。"""

    def get_by_idempotency_key(
            self,
            idempotency_key: str,
    ) -> ApprovalRecord | None:
        """根据幂等键查询记录。"""

    def transition_status(
            self,
            approval_id: str,
            expected_status: ApprovalStatus,
            new_record: ApprovalRecord,
    ) -> TransitionApprovalResult:
        """根据预期状态原子更新审批记录。

        要求：
        1. 记录不存在，返回 NOT_FOUND。
        2. 当前状态不等于 expected_status，返回 STATUS_MISMATCH。
        3. 状态符合预期，更新成功，返回 UPDATED 和更新后的记录。
        4. new_record 必须属于同一个 approval_id。
        5. 不允许借助此方法修改审批请求的身份信息或幂等键。
        """
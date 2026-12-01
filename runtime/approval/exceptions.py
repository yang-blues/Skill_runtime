
class ApprovalError(Exception):
    """审批子系统基础异常。"""


class ApprovalStoreError(ApprovalError):
    """审批存储层异常。

    例如 Redis 连接失败、序列化失败、存储操作失败。
    """


class ApprovalIdempotencyConflictError(ApprovalError):
    """相同幂等键对应了不同的审批请求。"""


class ApprovalNotFoundError(ApprovalError):
    """审批记录不存在。"""

class ApprovalStateTransitionError(ApprovalError):
    """审批状态转换不合法。"""

class ApprovalVerificationError(ApprovalError):
    """审批结果验证失败。"""

import hashlib
import json
import math
import uuid
from dataclasses import replace
from collections.abc import Mapping
from datetime import datetime, timezone
from runtime.approval.models import (
    ApprovalRequest,
    ApprovalRecord,
    ApprovalStatus,
)
from runtime.approval.exceptions import (
    ApprovalIdempotencyConflictError,
    ApprovalNotFoundError,
    ApprovalStateTransitionError,
    ApprovalVerificationError,
)
from runtime.approval.store import (
    ApprovalStore,
    CreateApprovalStatus,
    TransitionStatus,
)


class ApprovalManager:
    """审批业务管理器。

    负责审批请求的创建、幂等管理和生命周期管理。

    不负责：
    1. 具体存储实现
    2. LangGraph interrupt / resume
    3. 业务工具的执行
    """

    def __init__(self, store: ApprovalStore):
        self.store = store

    @staticmethod
    def _normalize_json_value(value):
        """递归规范化 JSON 数据。

        MappingProxyType 等 Mapping 类型会被转换为普通 dict。

        只接受 JSON 兼容的数据类型：
        None、str、bool、int、float、list、Mapping。

        非法类型直接拒绝，避免生成不稳定的请求指纹。
        """

        if value is None:
            return None

        if isinstance(value, (str, bool)):
            return value

        if isinstance(value, int):
            return value

        if isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError(
                    "Approval payload 不允许 NaN 或 Infinity"
                )
            return value

        if isinstance(value, Mapping):
            normalized = {}

            for key, item in value.items():
                if not isinstance(key, str):
                    raise TypeError(
                        "Approval payload 的字典键必须是字符串"
                    )

                normalized[key] = (
                    ApprovalManager._normalize_json_value(item)
                )

            return normalized

        if isinstance(value, list):
            return [
                ApprovalManager._normalize_json_value(item)
                for item in value
            ]

        raise TypeError(
            f"Approval payload 包含不支持的类型: {type(value).__name__}"
        )

    @classmethod
    def _build_request_fingerprint(
        cls,
        request: ApprovalRequest,
    ) -> str:
        """构建完整审批请求指纹。

        不仅计算 payload，还包含审批来源、原因及上下文信息。

        相同幂等键如果对应不同审批语义，必须产生不同指纹。
        """

        fingerprint_data = {
            "idempotency_key": request.idempotency_key,
            "source": request.source.value,
            "payload": cls._normalize_json_value(request.payload),
            "reason": request.reason,
            "thread_id": request.thread_id,
            "tool_call_id": request.tool_call_id,
            "tool_name": request.tool_name,
            "node_name": request.node_name,
        }

        canonical_json = json.dumps(
            fingerprint_data,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

        return hashlib.sha256(
            canonical_json.encode("utf-8")
        ).hexdigest()

    def request_approval(
        self,
        request: ApprovalRequest,
    ) -> ApprovalRecord:
        """创建审批请求或获取已有审批记录。

        规则：
        1. 幂等键不存在：创建新的 PENDING 记录。
        2. 幂等键已存在且指纹相同：返回原记录。
        3. 幂等键已存在但指纹不同：抛出幂等冲突异常。
        """

        if not isinstance(request, ApprovalRequest):
            raise TypeError(
                "request 必须是 ApprovalRequest 类型"
            )

        # 1. 计算当前请求指纹，同时验证 payload 是否 JSON 兼容
        payload_hash = self._build_request_fingerprint(request)

        # 2. 构建新的审批记录
        now = datetime.now(timezone.utc)

        candidate_record = ApprovalRecord(
            approval_id=str(uuid.uuid4()),
            request=request,
            payload_hash=payload_hash,
            status=ApprovalStatus.PENDING,
            created_at=now,
            updated_at=now,
            decided_at=None,
            decided_by=None,
            decision_comment=None,
        )

        # 3. 尝试创建记录
        result = self.store.create_if_absent(candidate_record)

        # 4. 校验 Store 返回结果
        if result.status == CreateApprovalStatus.CREATED:
            return result.record

        if result.status == CreateApprovalStatus.ALREADY_EXISTS:
            existing_record = result.record

            # 5. 相同幂等键必须对应相同请求指纹
            if existing_record.payload_hash != payload_hash:
                raise ApprovalIdempotencyConflictError(
                    "相同 idempotency_key 对应了不同的审批请求: "
                    f"{request.idempotency_key}"
                )

            # 6. 指纹一致，返回原审批记录
            return existing_record

        raise RuntimeError(
            f"未知的审批创建结果: {result.status}"
        )


    def get_approval(
        self,
        approval_id: str,
    ) -> ApprovalRecord | None:
        """根据审批 ID 查询记录。"""
        return self.store.get_by_id(approval_id)

    def get_by_idempotency_key(
        self,
        idempotency_key: str,
    ) -> ApprovalRecord | None:
        """根据幂等键查询审批记录。"""
        return self.store.get_by_idempotency_key(
            idempotency_key
        )

    def _transition_status(
            self,
            approval_id: str,
            target_status: ApprovalStatus,
            decided_by: str,
            comment: str | None = None,
    ) -> ApprovalRecord:
        """执行 PENDING 到终态的状态转换。"""

        if not isinstance(approval_id, str) or not approval_id.strip():
            raise ValueError("approval_id 不能为空")

        if not isinstance(decided_by, str) or not decided_by.strip():
            raise ValueError("decided_by 不能为空")

        if comment is not None and not isinstance(comment, str):
            raise TypeError("comment 必须是 str 或 None")

        terminal_statuses = {
            ApprovalStatus.APPROVED,
            ApprovalStatus.REJECTED,
            ApprovalStatus.EXPIRED,
            ApprovalStatus.CANCELLED,
        }

        if target_status not in terminal_statuses:
            raise ValueError("目标状态必须是终态")

        record = self.store.get_by_id(approval_id)

        if record is None:
            raise ApprovalNotFoundError(
                f"审批记录不存在: {approval_id}"
            )

        # 相同终态的重复操作视为幂等操作
        if record.status == target_status:
            return record

        # 其他终态不允许再次转换
        if record.status != ApprovalStatus.PENDING:
            raise ApprovalStateTransitionError(
                f"不允许从 {record.status.value} "
                f"转换到 {target_status.value}"
            )

        now = datetime.now(timezone.utc)

        new_record = replace(
            record,
            status=target_status,
            updated_at=now,
            decided_at=now,
            decided_by=decided_by,
            decision_comment=comment,
        )

        result = self.store.transition_status(
            approval_id=approval_id,
            expected_status=ApprovalStatus.PENDING,
            new_record=new_record,
        )

        if result.status == TransitionStatus.UPDATED:
            return result.record

        if result.status == TransitionStatus.NOT_FOUND:
            raise ApprovalNotFoundError(
                f"审批记录不存在: {approval_id}"
            )

        if result.status == TransitionStatus.STATUS_MISMATCH:
            raise ApprovalStateTransitionError(
                f"审批记录状态已发生变化: {approval_id}"
            )

        raise RuntimeError(
            f"未知的状态转换结果: {result.status}"
        )

    def approve(
        self,
        approval_id: str,
        decided_by: str,
        comment: str | None = None,
    ) -> ApprovalRecord:
        """批准审批请求。"""
        return self._transition_status(
            approval_id=approval_id,
            target_status=ApprovalStatus.APPROVED,
            decided_by=decided_by,
            comment=comment,
        )

    def reject(
        self,
        approval_id: str,
        decided_by: str,
        comment: str | None = None,
    ) -> ApprovalRecord:
        """拒绝审批请求。"""
        return self._transition_status(
            approval_id=approval_id,
            target_status=ApprovalStatus.REJECTED,
            decided_by=decided_by,
            comment=comment,
        )



    def verify_approval(
        self,
        approval_id: str,
        expected_idempotency_key: str,
    ) -> ApprovalRecord:
        """验证审批记录是否满足放行条件。

        必须同时满足：
        1. 审批记录存在。
        2. 幂等键与当前审批请求一致。
        3. 审批状态为 APPROVED。

        不信任外部传入的 approved=True。
        """

        if not isinstance(approval_id, str) or not approval_id.strip():
            raise ValueError("approval_id 不能为空")

        if (
            not isinstance(expected_idempotency_key, str)
            or not expected_idempotency_key.strip()
        ):
            raise ValueError(
                "expected_idempotency_key 不能为空"
            )

        # 1. 获取真实审批记录
        record = self.store.get_by_id(approval_id)

        if record is None:
            raise ApprovalNotFoundError(
                f"审批记录不存在: {approval_id}"
            )

        # 2. 验证当前审批请求身份
        if (
            record.request.idempotency_key
            != expected_idempotency_key
        ):
            raise ApprovalVerificationError(
                "审批记录与当前等待的审批请求不匹配"
            )

        # 3. 验证审批状态
        if record.status != ApprovalStatus.APPROVED:
            raise ApprovalVerificationError(
                f"审批尚未通过，当前状态: {record.status.value}"
            )

        return record

    def expire(
            self,
            approval_id: str,
            decided_by: str = "system",
            comment: str | None = None,
    ) -> ApprovalRecord:
        """将待审批记录标记为过期。"""

        return self._transition_status(
            approval_id=approval_id,
            target_status=ApprovalStatus.EXPIRED,
            decided_by=decided_by,
            comment=comment,
        )

    def cancel(
            self,
            approval_id: str,
            decided_by: str = "system",
            comment: str | None = None,
    ) -> ApprovalRecord:
        """取消待审批记录。"""

        return self._transition_status(
            approval_id=approval_id,
            target_status=ApprovalStatus.CANCELLED,
            decided_by=decided_by,
            comment=comment,
        )


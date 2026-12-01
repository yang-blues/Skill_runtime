
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any

import redis

from runtime.approval.models import (
    ApprovalRequest,
    ApprovalRecord,
    ApprovalSource,
    ApprovalStatus,
)
from runtime.approval.store import (
    ApprovalStore,
    CreateApprovalResult,
    CreateApprovalStatus,
    TransitionApprovalResult,
    TransitionStatus,
)
from runtime.approval.exceptions import ApprovalStoreError


class RedisApprovalStore(ApprovalStore):
    """基于 Redis 的审批记录存储实现。

    Redis 数据结构：

    1. approval:record:{approval_id}
       保存完整审批记录。

    2. approval:idempotency:{idempotency_key}
       保存幂等键与 approval_id 的映射。

    终态记录使用 TTL 自动过期。
    PENDING 记录不使用终态 TTL。
    """

    TERMINAL_STATUSES = {
        ApprovalStatus.APPROVED,
        ApprovalStatus.REJECTED,
        ApprovalStatus.EXPIRED,
        ApprovalStatus.CANCELLED,
    }

    CREATE_SCRIPT = """
    local idempotency_key = KEYS[1]
    local record_key = KEYS[2]

    local approval_id = ARGV[1]
    local record_json = ARGV[2]

    -- 检查幂等索引是否存在
    local existing_id = redis.call(
        'GET',
        idempotency_key
    )

    if existing_id then

        local existing_record = redis.call(
            'GET',
            'approval:record:' .. existing_id
        )

        -- 索引和记录均存在，直接返回原记录
        if existing_record then
            return {0, existing_record}
        end

        -- 索引存在但记录已经过期，清理无效索引
        redis.call('DEL', idempotency_key)
    end

    -- 检查审批 ID 是否冲突
    if redis.call('EXISTS', record_key) == 1 then
        return {-1, ''}
    end

    -- 创建审批记录
    redis.call(
        'SET',
        record_key,
        record_json
    )

    -- 创建幂等索引
    redis.call(
        'SET',
        idempotency_key,
        approval_id
    )

    return {1, record_json}
    """

    TRANSITION_SCRIPT = """
    local record_key = KEYS[1]
    local idempotency_key = KEYS[2]

    local expected_status = ARGV[1]
    local new_record_json = ARGV[2]
    local terminal_ttl = tonumber(ARGV[3])

    -- 查询当前记录
    local current_json = redis.call(
        'GET',
        record_key
    )

    if not current_json then
        return {0, ''}
    end

    local current = cjson.decode(current_json)
    local new_record = cjson.decode(new_record_json)

    -- 检查当前状态
    if current.status ~= expected_status then
        return {-1, ''}
    end

    -- 检查身份字段，防止状态转换篡改审批记录身份
    if current.approval_id ~= new_record.approval_id then
        return {-2, ''}
    end

    if current.payload_hash ~= new_record.payload_hash then
        return {-2, ''}
    end

    if current.created_at ~= new_record.created_at then
        return {-2, ''}
    end

    if current.request.idempotency_key
        ~= new_record.request.idempotency_key then
        return {-2, ''}
    end

    -- 更新记录
    if terminal_ttl > 0 then

        redis.call(
            'SET',
            record_key,
            new_record_json,
            'EX',
            terminal_ttl
        )

        redis.call(
            'SET',
            idempotency_key,
            new_record.approval_id,
            'EX',
            terminal_ttl
        )

    else

        redis.call(
            'SET',
            record_key,
            new_record_json
        )

        redis.call(
            'SET',
            idempotency_key,
            new_record.approval_id
        )

    end

    return {1, new_record_json}
    """

    def __init__(
        self,
        client: redis.Redis,
        terminal_ttl_seconds: int = 7 * 24 * 60 * 60,
        key_prefix: str = "approval",
    ):
        """初始化 RedisApprovalStore。

        Args:
            client:
                redis-py 同步 Redis 客户端。

            terminal_ttl_seconds:
                终态审批记录保留时间，默认 7 天。

            key_prefix:
                Redis Key 前缀。
        """

        if terminal_ttl_seconds <= 0:
            raise ValueError(
                "terminal_ttl_seconds 必须大于 0"
            )

        if not key_prefix or not key_prefix.strip():
            raise ValueError("key_prefix 不能为空")

        self.client = client
        self.terminal_ttl_seconds = terminal_ttl_seconds
        self.key_prefix = key_prefix.rstrip(":")

    # --------------------------------------------------
    # Key 构建
    # --------------------------------------------------

    def _record_key(self, approval_id: str) -> str:
        return (
            f"{self.key_prefix}:record:{approval_id}"
        )

    def _idempotency_key(self, idempotency_key: str) -> str:
        return (
            f"{self.key_prefix}:idempotency:{idempotency_key}"
        )

    # --------------------------------------------------
    # 序列化
    # --------------------------------------------------

    @staticmethod
    def _serialize_record(
        record: ApprovalRecord,
    ) -> str:
        """将 ApprovalRecord 转换为 JSON。"""

        def normalize(value: Any):
            if isinstance(value, datetime):
                return value.isoformat()

            if isinstance(value, Enum):
                return value.value

            if isinstance(value, dict):
                return {
                    key: normalize(item)
                    for key, item in value.items()
                }

            if isinstance(value, (list, tuple)):
                return [
                    normalize(item)
                    for item in value
                ]

            if hasattr(value, "items"):
                return {
                    key: normalize(item)
                    for key, item in value.items()
                }

            return value

        data = {
            "approval_id": record.approval_id,
            "request": {
                "idempotency_key": record.request.idempotency_key,
                "source": record.request.source.value,
                "payload": normalize(record.request.payload),
                "reason": record.request.reason,
                "thread_id": record.request.thread_id,
                "tool_call_id": record.request.tool_call_id,
                "tool_name": record.request.tool_name,
                "node_name": record.request.node_name,
            },
            "payload_hash": record.payload_hash,
            "status": record.status.value,
            "created_at": record.created_at.isoformat(),
            "updated_at": record.updated_at.isoformat(),
            "decided_at": (
                record.decided_at.isoformat()
                if record.decided_at
                else None
            ),
            "decided_by": record.decided_by,
            "decision_comment": record.decision_comment,
        }

        return json.dumps(
            data,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    @staticmethod
    def _deserialize_record(
        raw: str | bytes,
    ) -> ApprovalRecord:
        """将 Redis JSON 还原为 ApprovalRecord。"""

        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")

        data = json.loads(raw)

        request_data = data["request"]

        request = ApprovalRequest(
            idempotency_key=request_data["idempotency_key"],
            source=ApprovalSource(request_data["source"]),
            payload=request_data["payload"],
            reason=request_data["reason"],
            thread_id=request_data.get("thread_id"),
            tool_call_id=request_data.get("tool_call_id"),
            tool_name=request_data.get("tool_name"),
            node_name=request_data.get("node_name"),
        )

        return ApprovalRecord(
            approval_id=data["approval_id"],
            request=request,
            payload_hash=data["payload_hash"],
            status=ApprovalStatus(data["status"]),
            created_at=datetime.fromisoformat(
                data["created_at"]
            ),
            updated_at=datetime.fromisoformat(
                data["updated_at"]
            ),
            decided_at=(
                datetime.fromisoformat(data["decided_at"])
                if data["decided_at"]
                else None
            ),
            decided_by=data.get("decided_by"),
            decision_comment=data.get("decision_comment"),
        )

    # --------------------------------------------------
    # 创建
    # --------------------------------------------------

    def create_if_absent(
        self,
        record: ApprovalRecord,
    ) -> CreateApprovalResult:

        try:
            record_json = self._serialize_record(record)

            idempotency_key = self._idempotency_key(
                record.request.idempotency_key
            )

            record_key = self._record_key(
                record.approval_id
            )

            result = self.client.eval(
                self.CREATE_SCRIPT,
                2,
                idempotency_key,
                record_key,
                record.approval_id,
                record_json,
            )

            status_code = int(result[0])

            if status_code == -1:
                raise ApprovalStoreError(
                    "生成的 approval_id 已存在"
                )

            existing_record = self._deserialize_record(
                result[1]
            )

            if status_code == 1:
                return CreateApprovalResult(
                    record=existing_record,
                    status=CreateApprovalStatus.CREATED,
                )

            if status_code == 0:
                return CreateApprovalResult(
                    record=existing_record,
                    status=CreateApprovalStatus.ALREADY_EXISTS,
                )

            raise ApprovalStoreError(
                f"未知的 Redis 创建结果: {status_code}"
            )

        except ApprovalStoreError:
            raise

        except Exception as exc:
            raise ApprovalStoreError(
                "Redis 创建审批记录失败"
            ) from exc

    # --------------------------------------------------
    # 查询
    # --------------------------------------------------

    def get_by_id(
        self,
        approval_id: str,
    ) -> ApprovalRecord | None:

        try:
            raw = self.client.get(
                self._record_key(approval_id)
            )

            if raw is None:
                return None

            return self._deserialize_record(raw)

        except Exception as exc:
            raise ApprovalStoreError(
                "Redis 查询审批记录失败"
            ) from exc

    def get_by_idempotency_key(
        self,
        idempotency_key: str,
    ) -> ApprovalRecord | None:

        try:
            approval_id = self.client.get(
                self._idempotency_key(idempotency_key)
            )

            if approval_id is None:
                return None

            if isinstance(approval_id, bytes):
                approval_id = approval_id.decode("utf-8")

            return self.get_by_id(approval_id)

        except ApprovalStoreError:
            raise

        except Exception as exc:
            raise ApprovalStoreError(
                "Redis 根据幂等键查询审批记录失败"
            ) from exc

    # --------------------------------------------------
    # 状态转换
    # --------------------------------------------------

    def transition_status(
        self,
        approval_id: str,
        expected_status: ApprovalStatus,
        new_record: ApprovalRecord,
    ) -> TransitionApprovalResult:

        try:
            if new_record.approval_id != approval_id:
                raise ApprovalStoreError(
                    "new_record 的 approval_id 不匹配"
                )

            current_record = self.get_by_id(approval_id)

            if current_record is None:
                return TransitionApprovalResult(
                    status=TransitionStatus.NOT_FOUND,
                    record=None,
                )

            # 检查不可变身份字段
            if (
                current_record.request
                != new_record.request
                or current_record.payload_hash
                != new_record.payload_hash
                or current_record.created_at
                != new_record.created_at
            ):
                raise ApprovalStoreError(
                    "状态转换不能修改审批记录身份信息"
                )

            # 当前记录状态与预期状态不一致
            if current_record.status != expected_status:
                return TransitionApprovalResult(
                    status=TransitionStatus.STATUS_MISMATCH,
                    record=None,
                )

            if new_record.status == expected_status:
                raise ApprovalStoreError(
                    "新记录状态不能与预期状态相同"
                )

            # 判断是否为终态
            terminal_ttl = (
                self.terminal_ttl_seconds
                if new_record.status in self.TERMINAL_STATUSES
                else 0
            )

            record_key = self._record_key(approval_id)

            idempotency_key = self._idempotency_key(
                current_record.request.idempotency_key
            )

            new_record_json = self._serialize_record(
                new_record
            )

            result = self.client.eval(
                self.TRANSITION_SCRIPT,
                2,
                record_key,
                idempotency_key,
                expected_status.value,
                new_record_json,
                terminal_ttl,
            )

            status_code = int(result[0])

            if status_code == 0:
                return TransitionApprovalResult(
                    status=TransitionStatus.NOT_FOUND,
                    record=None,
                )

            if status_code == -1:
                return TransitionApprovalResult(
                    status=TransitionStatus.STATUS_MISMATCH,
                    record=None,
                )

            if status_code == -2:
                raise ApprovalStoreError(
                    "Redis 检测到审批记录身份信息不一致"
                )

            if status_code == 1:
                updated_record = self._deserialize_record(
                    result[1]
                )

                return TransitionApprovalResult(
                    status=TransitionStatus.UPDATED,
                    record=updated_record,
                )

            raise ApprovalStoreError(
                f"未知的 Redis 状态转换结果: {status_code}"
            )

        except ApprovalStoreError:
            raise

        except Exception as exc:
            raise ApprovalStoreError(
                "Redis 更新审批状态失败"
            ) from exc

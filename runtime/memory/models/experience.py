from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)

class ExperienceEventType(str, Enum):
    """经历事件类型"""
    USER_MESSAGE = "user_message"
    ASSISTANT_MESSAGE = "assistant_message"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"

class ExperienceEvent(BaseModel):
    """Agent经历中的原始交互事件"""
    model_config = ConfigDict(
        validate_assignment=True,
    )
    #事件唯一标识
    event_id:UUID = Field(default_factory=uuid4)

    #事件类型
    event_type : ExperienceEventType

    #事件原始内容
    content:dict[str, Any]
    #事件发生时间
    timestamp: datetime = Field(default_factory=utc_now)

class ExperienceStatus(str, Enum):
    """经历执行状态"""

    IN_PROGRESS = "in_progress" #经历正在进行
    COMPLETED = "completed" #经历正常完成
    FAILED = "failed" #经历执行失败
    CANCELLED = "cancelled" #经历被主动取消
    INTERRUPTED = "interrupted" #经历暂停中断，后续可能恢复

class Experience(BaseModel):
    """Agent一次完整经历的原始归档对象"""
    model_config = ConfigDict(
        validate_assignment=True,
    )
    # =========================
    # Identity
    # =========================
    experience_id:UUID = Field(default_factory=uuid4)

    thread_id: str

    #预留Task Runtime关联
    task_id: str | None = None

    # =========================
    # Description
    # =========================

    title: str #经历标题

    goal: str #用户希望完成的目标
    # =========================
    # Raw Experience
    # =========================
    events: list[ExperienceEvent] = Field(default_factory=list)#事件列表，不传字段的时候自动调用list()生成独立空列表作为默认值
    # =========================
    # Outcome
    # =========================
    outcome:str | None = None#对本次经历最终结果的描述
    # =========================
    # Lifecycle
    # =========================
    status: ExperienceStatus = ExperienceStatus.IN_PROGRESS

    started_at: datetime = Field(default_factory=utc_now) #实际经历开始时间

    ended_at: datetime | None = None

    created_at: datetime = Field(default_factory=utc_now)#Experience记录创建时间

    @field_validator("thread_id", "title", "goal")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        """校验必填字符串不能是空字符串"""
        if not value.strip():
            raise ValueError("字段内容不能为空")

        return value

    @model_validator(mode="after")
    def validate_lifecycle(self):
        """校验经历状态与结束时间的一致性"""

        terminal_statuses = {
            ExperienceStatus.COMPLETED,
            ExperienceStatus.FAILED,
            ExperienceStatus.CANCELLED,
        }

        if self.status in terminal_statuses and self.ended_at is None:
            raise ValueError(
                f"状态为 {self.status.value} 时必须提供 ended_at"
            )

        if self.status in {
            ExperienceStatus.IN_PROGRESS,
            ExperienceStatus.INTERRUPTED,
        } and self.ended_at is not None:
            raise ValueError(
                f"状态为 {self.status.value} 时 ended_at 应为空"
            )

        return self





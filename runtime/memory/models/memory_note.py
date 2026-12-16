from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)

class MemoryType(str, Enum):
    """长期记忆类型"""

    FACT = "fact"                #事实
    PREFERENCE = "preference"    #用户偏好
    DECISION = "decision"        #决定
    PROCEDURE = "procedure"      #可复用流程
    LESSON = "lesson"            #经验教训


class MemoryStatus(str, Enum):
    """长期记忆生命周期状态"""
    ACTIVE = "active"             #当前有效，可以参与检索
    ARCHIVED = "archived"         #已归档，不再作为默认检索结果
    SUPERSEDED = "superseded"     #已被更新的记忆替代

class MemoryNote(BaseModel):
    """经过提炼，可以重复利用的长期记忆"""

    model_config = ConfigDict(
        validate_assignment=True,   #给模型实例字段赋值的时候，也触发校验
    )
    # =========================
    # Identity
    # =========================
    memory_id:UUID = Field(default_factory=uuid4)

    # =========================
    # Content
    # =========================
    memory_type: MemoryType #记忆类型

    title:str               #记忆标题

    content:str             #记忆具体内容

    # =========================
    # Provenance
    # =========================
    source_experience_ids: list[UUID] = Field(default_factory=list) #经验来源对应的经历
    # =========================
    # Reliability
    # =========================
    confidence:float = Field(ge=0.0,le=1.0)#经验可信度

    # =========================
    # Lifecycle
    # =========================
    status:MemoryStatus = MemoryStatus.ACTIVE #记忆生命周期的状态

    # =========================
    # Timestamps
    # =========================
    created_at: datetime = Field(default_factory=utc_now)#创建时间
    updated_at: datetime = Field(default_factory=utc_now)#修改时间

    @field_validator("title", "content")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        """校验必填字符串不能是空字符串"""
        if not value.strip():
            raise ValueError("字段内容不能为空")

        return value

    @field_validator("source_experience_ids")
    @classmethod
    def validate_source_ids(
            cls,
            value: list[UUID],
    ) -> list[UUID]:
        """检查来源 Experience ID 是否重复"""

        if len(value) != len(set(value)):
            raise ValueError("来源 Experience ID 不能重复")

        return value

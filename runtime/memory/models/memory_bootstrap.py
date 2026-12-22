
from datetime import datetime, timezone
from enum import Enum
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

def utc_now() -> datetime:
    """获取当前UTC时间"""
    return datetime.now(timezone.utc)

class BootstrapTargetType(str, Enum):
    """Bootstrap允许引用的记忆类型"""

    MEMORY_NOTE = "memory_note"
    WIKI_PAGE = "wiki_page"

class BootstrapEntry(BaseModel):
    """Bootstrap中的一条记忆入口"""
    model_config = ConfigDict(
        validate_assignment=True,
    )
    target_type: BootstrapTargetType #目标类型
    target_id: UUID                  #目标对象的UUID
    label:str                        #入口名称，帮助Agent理解指向什么
    priority:int = Field(ge=1)       #优先级，数值越小优先级越高
    hint:str | None = None           #可选的检索提示，说明什么时候应该读取该入口。

    @field_validator("label")
    @classmethod
    def validate_label(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("入口名称不能为空")
        return value

    @field_validator("hint")
    @classmethod
    def validate_hint(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("检索提示不能为空")
        return value

class MemoryBootstrap(BaseModel):
    """长期记忆系统的轻量入口索引"""
    model_config = ConfigDict(
        validate_assignment=True,
    )
    #索引Id
    bootstrap_id: UUID = Field(default_factory=uuid4)
    #简短的整体说明，帮助Agent理解当前长期记忆的组织情况
    overview:str | None = None
    #入口列表
    entries: list[BootstrapEntry] = Field(default_factory=list)
    #最后修改时间
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("overview")
    @classmethod
    def validate_overview(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Bootstrap 概述不能为空")
        return value

    @model_validator(mode="after")
    def validate_entries(self):
        seen_entries = set()

        for entry in self.entries:
            entry_key = (entry.target_type, entry.target_id)

            if entry_key in seen_entries:
                raise ValueError("Bootstrap 不能重复引用同一个记忆对象")

            seen_entries.add(entry_key)

        return self




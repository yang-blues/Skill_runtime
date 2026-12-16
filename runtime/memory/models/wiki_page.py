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

class WikiLinkType(str, Enum):
    """Wiki 引用目标类型"""
    MEMORY_NOTE = "memory_note"
    EXPERIENCE = "experience"
    WIKI_PAGE = "wiki_page"



class WikiPageStatus(str, Enum):
    """wiki页面状态"""
    ACTIVE = "active"      #可用
    ARCHIVED = "archived"  #已归档

class WikiLink(BaseModel):
    """Wiki页面引用关系"""

    model_config = ConfigDict(
        validate_assignment=True,
    )

    #引用目标类型
    target_type: WikiLinkType

    #引用目标ID
    target_id: UUID

    #引用展示名称
    label:str |None = None

    @field_validator("label")
    @classmethod
    def validate_label(cls, value: str | None) -> str | None:
        """如果提供了标签，则不能是空字符串"""
        if value is not None and not value.strip():
            raise ValueError("引用标签不能为空")

        return value

class WikiPage(BaseModel):
    """知识Wiki页面"""
    model_config = ConfigDict(
        validate_assignment=True,
    )
    # =========================
    # Identity
    # =========================
    page_id: UUID = Field(default_factory=uuid4)

    # =========================
    # Content
    # =========================
    title:str                     #页面标题

    content:str                   #页面主体内容

    summary:str | None = None     #页面简要摘要
    # =========================
    # Links
    # =========================
    links:list[WikiLink] = Field(default_factory=list) #wiki关联的关系

    # =========================
    # Lifecycle
    # =========================

    status: WikiPageStatus = WikiPageStatus.ACTIVE #当前wiki的状态默认可用

    # =========================
    # Timestamps
    # =========================

    created_at: datetime = Field(default_factory=utc_now)

    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("title", "content")
    @classmethod
    def validate_required_strings(cls, value: str) -> str:
        """校验必填字符串不能是空字符串"""
        if not value.strip():
            raise ValueError("字段内容不能为空")

        return value

    @field_validator("summary")
    @classmethod
    def validate_summary(
        cls,
        value: str | None,
    ) -> str | None:
        """如果提供摘要，则不能是空字符串"""
        if value is not None and not value.strip():
            raise ValueError("页面摘要不能为空")

        return value

    @model_validator(mode="after")
    def validate_links(self):
        """检查重复引用以及页面自身引用"""

        seen_links = set()

        for link in self.links:
            link_key = (link.target_type, link.target_id)

            if link_key in seen_links:
                raise ValueError("Wiki 页面不能包含重复引用")

            seen_links.add(link_key)

            if (
                link.target_type == WikiLinkType.WIKI_PAGE
                and link.target_id == self.page_id
            ):
                raise ValueError("Wiki 页面不能引用自身")

        return self


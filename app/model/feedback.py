"""用户反馈与处理结果的上游中间件契约与共享枚举常量。"""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.model.middleware_user import PlatformCode

# 中间件允许的截图扩展名（小写）及对应只读响应 MIME 类型。
ALLOWED_FEEDBACK_EXTENSIONS: frozenset[str] = frozenset({"png", "jpg", "jpeg", "webp"})
FEEDBACK_MEDIA_TYPES: dict[str, str] = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


class FeedbackCategory(StrEnum):
    """用户反馈类别，与中间件枚举保持一致。"""

    BUG = "bug"
    FEATURE = "feature"
    DATA_ISSUE = "data_issue"


class FeedbackResultStatus(StrEnum):
    """反馈处理状态：pending 表示本地等待结果，其余值对应中间件处理结果。"""

    PENDING = "pending"
    RESOLVED = "resolved"
    REJECTED = "rejected"
    DEFERRED = "deferred"


class MiddlewareFeedbackFile(BaseModel):
    """中间件返回的反馈截图元数据。"""

    model_config = ConfigDict(frozen=True, extra="ignore")

    file_id: str = Field(min_length=1, max_length=128, strict=True)
    file_extension: Literal["png", "jpg", "jpeg", "webp"]

    @model_validator(mode="after")
    def valid_file(self):
        if not self.file_id.strip():
            raise ValueError("反馈截图 file_id 不能为空白")
        return self


class MiddlewareFeedbackChannelStatus(BaseModel):
    """中间件反馈通道及用户提交状态响应。"""

    model_config = ConfigDict(frozen=True, extra="ignore")

    enabled: bool = Field(strict=True)
    batch_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    has_submitted: bool | None = Field(default=None, strict=True)
    feedback_id: str | None = None

    @model_validator(mode="after")
    def valid_status(self):
        for dt in (self.created_at, self.updated_at):
            if dt is not None and dt.utcoffset() is None:
                raise ValueError("反馈通道时间必须包含时区")
        if self.enabled:
            if not self.batch_id or not self.batch_id.strip():
                raise ValueError("开启反馈通道时必须返回 batch_id")
            if self.has_submitted is None:
                raise ValueError("开启反馈通道并携带 userid 时必须返回 has_submitted")
        return self


class MiddlewareFeedbackItem(BaseModel):
    """中间件发布接口返回的反馈主体信息。"""

    model_config = ConfigDict(frozen=True, extra="ignore")

    feedback_id: str = Field(min_length=1, max_length=128, strict=True)
    batch_id: str = Field(min_length=1, max_length=128, strict=True)
    source_platform_code: PlatformCode
    userid: str = Field(min_length=1, max_length=128, strict=True)
    page_url: str = Field(min_length=1, max_length=512, strict=True)
    page_title: str | None = Field(default=None, max_length=128)
    category: Literal["bug", "feature", "data_issue"]
    description: str = Field(min_length=1, max_length=2000, strict=True)
    suggestion: str | None = Field(default=None, max_length=2000)
    request_id: str | None = Field(default=None, max_length=128)
    files: list[MiddlewareFeedbackFile] = Field(default_factory=list)
    created_at: datetime

    @model_validator(mode="after")
    def valid_item(self):
        if any(not v.strip() for v in (self.feedback_id, self.batch_id, self.userid, self.page_url, self.description)):
            raise ValueError("反馈主体必填字段不能为空白")
        if self.created_at.utcoffset() is None:
            raise ValueError("反馈创建时间必须包含时区")
        return self


class MiddlewareFeedbackPublishResponse(BaseModel):
    """中间件反馈发布接口 201 响应。"""

    model_config = ConfigDict(frozen=True, extra="ignore")

    status: Literal["published"]
    duplicate: bool = Field(strict=True)
    feedback: MiddlewareFeedbackItem


class MiddlewareFeedbackResultMessage(BaseModel):
    """中间件反馈处理结果队列消息体。"""

    model_config = ConfigDict(frozen=True, extra="ignore")

    message_id: str = Field(min_length=1, max_length=128, strict=True)
    target_platform_code: PlatformCode
    feedback_id: str = Field(min_length=1, max_length=128, strict=True)
    userid: str = Field(min_length=1, max_length=128, strict=True)
    status: Literal["resolved", "rejected", "deferred"]
    description: str = Field(max_length=2000, strict=True)
    created_at: datetime

    @model_validator(mode="after")
    def valid_message(self):
        if any(not v.strip() for v in (self.message_id, self.feedback_id, self.userid)):
            raise ValueError("反馈结果消息标识与用户不得为空白")
        if self.status == "rejected" and not self.description.strip():
            raise ValueError("拒绝处理结果必须包含说明")
        if self.created_at.utcoffset() is None:
            raise ValueError("反馈结果时间必须包含时区")
        return self


class MiddlewareFeedbackResultDelivery(BaseModel):
    """中间件反馈处理结果拉取响应（无 offset，按租约和 message_id 确认）。"""

    model_config = ConfigDict(frozen=True, extra="ignore")

    message: MiddlewareFeedbackResultMessage
    lease_expires_at: datetime

    @model_validator(mode="after")
    def valid_delivery(self):
        if self.lease_expires_at.utcoffset() is None:
            raise ValueError("反馈结果租约时间必须包含时区")
        return self


class MiddlewareFeedbackResultAck(BaseModel):
    """中间件反馈处理结果确认响应。"""

    model_config = ConfigDict(frozen=True, extra="ignore")

    message_id: str = Field(min_length=1, max_length=128, strict=True)
    status: Literal["acknowledged"]
    duplicate: bool = Field(strict=True)

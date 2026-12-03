"""用户需求反馈本地存储与中间件结果轮询配置，进程环境优先于 .env。"""

import os
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.config.middleware import PROJECT_ROOT


class FeedbackSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    directory: Path = PROJECT_ROOT / "data/feedback"
    result_poll_interval_seconds: float = Field(default=30, gt=0, allow_inf_nan=False)
    result_batch_size: int = Field(default=10, ge=1, le=100)
    max_files: int = Field(default=5, ge=1, le=20)
    max_file_bytes: int = Field(default=10 * 1024 * 1024, ge=1)
    result_consumer_enabled: bool = True

    @field_validator("directory", mode="before")
    @classmethod
    def resolve_directory(cls, value):
        raw = str(value).strip() if value is not None else ""
        if not raw or raw == ":memory:" or raw.startswith("file:"):
            raise ValueError("反馈存储目录不能为空或使用内存数据库标识")
        path = Path(raw)
        return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def load_feedback_settings(env_file: Path | None = None) -> FeedbackSettings:
    values = {**dotenv_values(env_file or PROJECT_ROOT / ".env", interpolate=False), **os.environ}
    try:
        return FeedbackSettings(
            directory=values.get("FEEDBACK_DIRECTORY", "data/feedback"),
            result_poll_interval_seconds=values.get("FEEDBACK_RESULT_POLL_INTERVAL_SECONDS", "30"),
            result_batch_size=values.get("FEEDBACK_RESULT_BATCH_SIZE", "10"),
            max_files=values.get("FEEDBACK_MAX_FILES", "5"),
            max_file_bytes=values.get("FEEDBACK_MAX_FILE_BYTES", str(10 * 1024 * 1024)),
            result_consumer_enabled=values.get("FEEDBACK_RESULT_CONSUMER_ENABLED", "true"),
        )
    except (ValueError, TypeError, ValidationError):
        # 不回显原始配置值，避免错误日志暴露环境信息。
        raise ValueError("用户反馈配置不合法，请检查存储目录、轮询周期和附件上限") from None

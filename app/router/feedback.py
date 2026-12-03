"""用户需求反馈接口：探活通道、提交反馈（JSON/Multipart）、列表详情及已读确认。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.router.dependency import PlatformAdminUserDependency
from app.schema.feedback import (
    FeedbackChannelStatusResponse,
    FeedbackListResponse,
    FeedbackPublishRequest,
    FeedbackPublishResponse,
    FeedbackReadResponse,
    FeedbackRecordView,
)
from app.service.feedback import FeedbackService, FeedbackServiceError

router = APIRouter(
    prefix="/feedbacks",
    tags=["feedback"],
    responses={
        401: {"description": "access-token 缺失、无效或已过期"},
        403: {"description": "当前用户无权管理注册中心平台"},
        503: {"description": "反馈服务或依赖暂不可用"},
    },
)

_MULTIPART_TEXT_FIELDS = frozenset({
    "page_url",
    "page_title",
    "category",
    "description",
    "suggestion",
    "request_id",
})
_OPTIONAL_MULTIPART_FIELDS = frozenset({"page_title", "suggestion", "request_id"})
_NO_STORE = {"Cache-Control": "no-store"}


def get_feedback_service(request: Request) -> FeedbackService:
    service = getattr(request.app.state, "feedback_service", None)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="用户反馈服务不可用",
            headers=_NO_STORE,
        )
    return service


FeedbackServiceDependency = Annotated[FeedbackService, Depends(get_feedback_service)]


def _to_http_exception(exc: FeedbackServiceError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.detail, headers=_NO_STORE)


def _sanitized_validation_detail(exc: ValidationError) -> list[dict]:
    # 与全局 422 处理一致，只返回结构位置和错误类型，不回显原始用户输入。
    return [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]


async def _read_bounded_upload(upload: UploadFile, *, max_file_bytes: int) -> bytes:
    """按块读取上传截图，超过单文件上限 1 字节即止，避免超大附件撑爆内存。"""
    buffer = bytearray()
    limit = max_file_bytes + 1
    while len(buffer) < limit:
        chunk = await upload.read(min(1024 * 1024, limit - len(buffer)))
        if not chunk:
            break
        buffer.extend(chunk)
    return bytes(buffer)


async def _parse_publish_payload(
    request: Request,
    *,
    max_files: int,
    max_file_bytes: int,
) -> tuple[FeedbackPublishRequest, list[tuple[str, bytes, str | None]]]:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type == "application/json":
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="请求体必须是合法 JSON 对象",
                headers=_NO_STORE,
            ) from None
        if not isinstance(body, dict):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="请求体必须是 JSON 对象",
                headers=_NO_STORE,
            )
        try:
            payload = FeedbackPublishRequest.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=_sanitized_validation_detail(exc),
                headers=_NO_STORE,
            ) from None
        return payload, []

    if content_type == "multipart/form-data":
        form = None
        try:
            # 允许在 parser 上限多收 1 个文件以便 _prepare_attachments 返回明确的张数 422，同时拦截海量文件攻击。
            form = await request.form(max_files=max_files + 1)
        except StarletteHTTPException:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="表单请求体格式不合法或文件数量超出限制",
                headers=_NO_STORE,
            ) from None
        raw_fields: dict[str, str | None] = {}
        attachments: list[tuple[str, bytes, str | None]] = []
        try:
            for key, value in form.multi_items():
                if key == "files":
                    if not isinstance(value, UploadFile):
                        raise HTTPException(
                            status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="files 字段必须为上传文件",
                            headers=_NO_STORE,
                        )
                    content_bytes = await _read_bounded_upload(value, max_file_bytes=max_file_bytes)
                    attachments.append((value.filename or "", content_bytes, value.content_type))
                    continue
                if key not in _MULTIPART_TEXT_FIELDS:
                    raise HTTPException(
                        status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="包含不支持的表单字段",
                        headers=_NO_STORE,
                    )
                if not isinstance(value, str):
                    raise HTTPException(
                        status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="普通表单字段必须为文本值",
                        headers=_NO_STORE,
                    )
                if key in raw_fields:
                    raise HTTPException(
                        status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="普通表单字段不允许重复提交",
                        headers=_NO_STORE,
                    )
                if key in _OPTIONAL_MULTIPART_FIELDS and not value.strip():
                    raw_fields[key] = None
                else:
                    raw_fields[key] = value
        finally:
            if form is not None:
                await form.close()
        try:
            payload = FeedbackPublishRequest.model_validate(raw_fields)
        except ValidationError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=_sanitized_validation_detail(exc),
                headers=_NO_STORE,
            ) from None
        return payload, attachments

    raise HTTPException(
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        detail="请使用 application/json 或 multipart/form-data 提交反馈",
        headers=_NO_STORE,
    )


@router.get(
    "/channel-status",
    response_model=FeedbackChannelStatusResponse,
    summary="查询用户反馈通道开启状态及当前用户本批次提交状态",
)
async def get_channel_status(
    response: Response,
    user: PlatformAdminUserDependency,
    service: FeedbackServiceDependency,
) -> FeedbackChannelStatusResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return await service.get_channel_status(userid=user.userid)
    except FeedbackServiceError as exc:
        raise _to_http_exception(exc) from None


@router.post(
    "",
    response_model=FeedbackPublishResponse,
    status_code=status.HTTP_201_CREATED,
    summary="发起用户需求反馈（支持 JSON 与 multipart/form-data 截图上传）",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": FeedbackPublishRequest.model_json_schema(),
                },
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["page_url", "category", "description"],
                        "properties": {
                            "page_url": {"type": "string", "description": "发起反馈所在页面 URL"},
                            "page_title": {"type": "string", "description": "页面标题，可选"},
                            "category": {"type": "string", "enum": ["bug", "feature", "data_issue"], "description": "反馈类别"},
                            "description": {"type": "string", "description": "问题描述或需求说明"},
                            "suggestion": {"type": "string", "description": "用户建议方案，可选"},
                            "request_id": {"type": "string", "description": "前端幂等请求编号，可选"},
                            "files": {
                                "type": "array",
                                "items": {"type": "string", "format": "binary"},
                                "description": "最多 5 张截图文件（png/jpg/jpeg/webp）",
                            },
                        },
                    },
                },
            },
        }
    },
    responses={
        409: {"description": "反馈通道未开启、当前用户在本批次本平台已提交过反馈，或 request_id 冲突"},
        413: {"description": "上传截图超过单文件大小上限"},
        415: {"description": "请求媒体类型或截图格式不受支持"},
        429: {"description": "当前活跃反馈批次已达到容量上限"},
    },
)
async def submit_feedback(
    request: Request,
    response: Response,
    user: PlatformAdminUserDependency,
    service: FeedbackServiceDependency,
) -> FeedbackPublishResponse:
    response.headers["Cache-Control"] = "no-store"
    payload, attachments = await _parse_publish_payload(
        request,
        max_files=service.max_files,
        max_file_bytes=service.max_file_bytes,
    )
    try:
        return await service.submit_feedback(
            userid=user.userid,
            payload=payload,
            attachments=attachments,
        )
    except FeedbackServiceError as exc:
        raise _to_http_exception(exc) from None


@router.get(
    "",
    response_model=FeedbackListResponse,
    summary="查看当前用户的反馈列表及未读结果计数",
)
async def list_feedbacks(
    response: Response,
    user: PlatformAdminUserDependency,
    service: FeedbackServiceDependency,
    limit: Annotated[int, Query(ge=1, le=200, description="单页返回条数，默认 50，最大 200。")] = 50,
    offset: Annotated[int, Query(ge=0, description="分页偏移量，默认 0。")] = 0,
) -> FeedbackListResponse:
    response.headers["Cache-Control"] = "no-store"
    return await service.list_feedbacks(userid=user.userid, limit=limit, offset=offset)


@router.get(
    "/{feedback_id}",
    response_model=FeedbackRecordView,
    summary="查看当前用户的单条反馈详情及处理结果",
    responses={404: {"description": "反馈记录不存在或无权查看"}},
)
async def get_feedback(
    response: Response,
    user: PlatformAdminUserDependency,
    service: FeedbackServiceDependency,
    feedback_id: Annotated[str, Path(min_length=1, max_length=128, description="反馈唯一编号。")],
) -> FeedbackRecordView:
    response.headers["Cache-Control"] = "no-store"
    try:
        return await service.get_feedback(userid=user.userid, feedback_id=feedback_id)
    except FeedbackServiceError as exc:
        raise _to_http_exception(exc) from None


@router.post(
    "/{feedback_id}/read",
    response_model=FeedbackReadResponse,
    summary="将当前用户已收到处理结果的反馈标记为已读",
    responses={
        404: {"description": "反馈记录不存在或无权操作"},
        409: {"description": "反馈尚未收到处理结果"},
    },
)
async def mark_feedback_read(
    response: Response,
    user: PlatformAdminUserDependency,
    service: FeedbackServiceDependency,
    feedback_id: Annotated[str, Path(min_length=1, max_length=128, description="反馈唯一编号。")],
) -> FeedbackReadResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return await service.mark_result_read(userid=user.userid, feedback_id=feedback_id)
    except FeedbackServiceError as exc:
        raise _to_http_exception(exc) from None

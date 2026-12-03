# 用户需求反馈 API

> **用途：** 本文档描述用户需求反馈的通道状态探活、反馈提交（JSON 与截图上传）、个人反馈历史与处理结果查询，以及已读确认接口契约。全局前缀、鉴权及错误格式见 [API 参考](readme.md)，截图文件读取接口见 [文件原件与头像 API](resource.md#读取用户反馈截图)。

---

## 接口目录

| 接口 | 方法 | 完整路径 |
| --- | --- | --- |
| [查询反馈通道状态](#查询反馈通道状态) | `GET` | `/knowledge-accumulation/registry/api/feedbacks/channel-status` |
| [发起用户反馈](#发起用户反馈) | `POST` | `/knowledge-accumulation/registry/api/feedbacks` |
| [获取本人反馈列表](#获取本人反馈列表) | `GET` | `/knowledge-accumulation/registry/api/feedbacks` |
| [获取本人单条反馈详情](#获取本人单条反馈详情) | `GET` | `/knowledge-accumulation/registry/api/feedbacks/{feedback_id}` |
| [标记反馈结果已读](#标记反馈结果已读) | `POST` | `/knowledge-accumulation/registry/api/feedbacks/{feedback_id}/read` |

所有接口均挂载在注册中心管理路由组下，需携带 `Authorization: Bearer <access_token>` 并通过中央登录及注册中心管理员校验（未登录返回 `401`，非注册中心管理员返回 `403`，认证或管理员依赖故障返回 `503`），同时由服务端绑定当前管理员 `userid` 并严格按 `userid` 隔离历史列表、详情、已读操作及截图读取（跨管理员访问统一返回 `404`）。所有响应均附带 `Cache-Control: no-store`。

---

## 业务流程与数据边界

1. 前端在展示反馈入口或提交表单前，调用 `GET /feedbacks/channel-status` 向中间件确认反馈通道是否开启以及当前用户在当前活跃批次是否已提交。
2. 用户通过 `POST /feedbacks` 提交反馈（纯文本使用 JSON，包含截图使用 `multipart/form-data`）；后端校验后转发至中间件，并将反馈主体及上传截图的 SHA-256 校验副本持久保存到独立反馈目录 `FEEDBACK_DIRECTORY`（默认 `data/feedback`，含 SQLite `feedbacks.db` 与 `files/`），与审核库 `data/review-log/registry.db` 隔离。
3. 后台消费任务 `FeedbackResultConsumer` 在中间件和消费开关均启用时随应用启动，定时从中间件拉取处理结果消息，先写入本地 SQLite（若本地尚未存在提交记录则创建孤儿兜底记录），确认落库后才向中间件发送 `ack`。
4. 同一 `feedback_id` 可在后续批次接收多次（带新 `message_id` 的）更新处理结果（覆盖原 `deferred` 结转以及拆分多点场景下的 `resolved` / `rejected` 二次推送）：收到新 `message_id` 时覆盖最新 `result_status`、`result_description`、`result_message_id` 与 `result_received_at` 并重置 `result_read_at = null`，使未读计数重新提示；同一 `message_id` 且状态与说明一致视为幂等重试，不重置已读态；同一 `message_id` 内容冲突、跨反馈复用 `message_id` 或 `userid` 不一致则拒绝。
5. 每次提交均视为独立反馈记录；不同批次的提交相互独立，本地记录长期保留。

---

## 查询反馈通道状态

```http
GET /knowledge-accumulation/registry/api/feedbacks/channel-status
Authorization: Bearer <access_token>
```

成功响应 `200 OK`：

```json
{
  "enabled": true,
  "batch_id": "2c91a4f7c9e74f63a849f1e9c210e305",
  "created_at": "2026-12-01T08:00:00Z",
  "updated_at": "2026-12-01T08:00:00Z",
  "has_submitted": false,
  "feedback_id": null
}
```

当中间件反馈通道关闭且无未结清活跃批次时，`enabled` 为 `false`，`batch_id`、`created_at`、`updated_at`、`feedback_id` 为 `null`。

---

## 发起用户反馈

```http
POST /knowledge-accumulation/registry/api/feedbacks
Authorization: Bearer <access_token>
```

### 请求方式

- **无截图附件**：使用 `Content-Type: application/json`。
- **含截图附件**：使用 `Content-Type: multipart/form-data`，普通文本字段不可重复，可选字段（`page_title`、`suggestion`、`request_id`）空白字符串按 `null` 归一化；`files` 字段最多上传 `5` 张（`FEEDBACK_MAX_FILES`），单张不超过 `10 MiB`（`FEEDBACK_MAX_FILE_BYTES`），支持 `png`、`jpg`、`jpeg`、`webp` 格式。

### 字段说明

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `page_url` | string | 是 | 用户发起反馈所在页面 URL（去首尾空白后 1~512 字符）。 |
| `page_title` | string | 否 | 所在页面标题（1~128 字符）。 |
| `category` | enum | 是 | 反馈类别：`bug`、`feature` 或 `data_issue`。 |
| `description` | string | 是 | 问题描述或需求正文（去首尾空白后 1~2000 字符）。 |
| `suggestion` | string | 否 | 用户建议方案（1~2000 字符）。 |
| `request_id` | string | 否 | 前端幂等请求编号（1~128 字符）。 |
| `files` | binary[] | 否 | 仅 `multipart/form-data` 支持，最多 5 张截图文件。 |

### 成功响应（`201 Created`）

```json
{
  "status": "published",
  "duplicate": false,
  "feedback": {
    "feedback_id": "9f8b3c1b2d4e4f709e8c33b4d2a19011",
    "batch_id": "2c91a4f7c9e74f63a849f1e9c210e305",
    "userid": "alice",
    "page_url": "/ingestion-review",
    "page_title": "入库审核页",
    "category": "bug",
    "description": "筛选项无法清空",
    "suggestion": "增加一键重置按钮",
    "request_id": null,
    "files": [
      {
        "file_id": "a1b2c3d4e5f64789a0b1c2d3e4f56789",
        "file_extension": "png",
        "content_type": "image/png",
        "size_bytes": 10240
      }
    ],
    "result_status": "pending",
    "result_description": null,
    "result_received_at": null,
    "result_read_at": null,
    "is_unread": false,
    "created_at": "2026-12-01T08:10:00Z",
    "updated_at": "2026-12-01T08:10:00Z"
  }
}
```

### 错误响应

| 状态码 | 含义 |
| --- | --- |
| `401` | 用户访问令牌缺失、无效或已过期。 |
| `403` | 当前用户不是注册中心管理员。 |
| `409` | 反馈通道未开启；或同批次同用户已提交（返回 `detail: {"message": ..., "feedback_id": ...}`）；或 `request_id` 内容冲突。 |
| `413` | 上传截图超出单文件大小上限。 |
| `415` | 非法提交 Content-Type 或截图扩展名/媒体类型不受支持。 |
| `422` | 参数缺失、超长、空文件或附件数量超过上限（仅返回结构位置与错误类型，不回显原始输入）。 |
| `429` | 中间件批次容量或限流触发，请稍后重试。 |
| `503` | 中间件会话未就绪、平台服务不可用或上游反馈服务暂不可用。 |

---

## 获取本人反馈列表

```http
GET /knowledge-accumulation/registry/api/feedbacks?limit=50&offset=0
Authorization: Bearer <access_token>
```

按 `created_at DESC, feedback_id DESC` 分页返回当前管理员本地持久化保存的全部反馈及结果状态，`limit` 范围 `1..200`（默认 `50`），`offset >= 0`（默认 `0`）。响应包含 `total`、`unread_count`（`result_status != 'pending'` 且 `result_read_at IS NULL` 的条数）与 `items`。

---

## 获取本人单条反馈详情

```http
GET /knowledge-accumulation/registry/api/feedbacks/{feedback_id}
Authorization: Bearer <access_token>
```

仅允许本人查询；记录不存在或归属其他管理员时返回 `404`。

---

## 标记反馈结果已读

```http
POST /knowledge-accumulation/registry/api/feedbacks/{feedback_id}/read
Authorization: Bearer <access_token>
```

将已收到处理结果（`resolved`、`rejected` 或 `deferred`）的本人反馈标记为已读并记录 `result_read_at`。

- `200 OK`：返回 `{feedback_id, result_read_at, is_unread: false}`；重复调用幂等返回原已读时间；若同一反馈后续收到新 `message_id` 的更新结果，已读态会被重置为未读，用户可再次调用本接口记录最新 `result_read_at`。
- `404`：记录不存在或不属于当前管理员。
- `409`：反馈尚处于 `pending` 等待结果状态，不可标记已读。

---

## 验证

```bash
python -B -m unittest tests.test_feedback -v
```

测试使用 `httpx.MockTransport`、ASGI 传输与 `tests/tmp/` 下的隔离 SQLite 目录验证客户端契约、孤儿回填、SHA-256 完整性、后台消费者先落库后 `ack`，以及 401/403/404/409/413/415/422/200/201 完整生命周期，不连接真实中间件或业务数据库，不写 `data/` 目录。

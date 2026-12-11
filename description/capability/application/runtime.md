# 环境配置与容器运行

本文说明后端项目的环境变量、启动入口、镜像构建及文件忽略规则。Python 环境和依赖安装见 [Python 运行环境与依赖](dependencies.md)。

---

## 配置文件

- [.env.example](../../../.env.example) 是可提交的配置示例，保留变量名称与开发默认值，密码和密钥为空。
- `.env` 保存本地实际配置，由 Git 和 Docker 构建上下文忽略。
- [Dockerfile](../../../Dockerfile) 基于 Python `3.12.15-slim-bookworm` 安装项目依赖，以普通用户启动 Uvicorn。
- [.dockerignore](../../../.dockerignore) 排除本地凭据、运行数据、开发环境和文档。
- [.gitignore](../../../.gitignore) 采用允许清单，仅保留部署源码、配置示例、描述文档与必要目录占位，详见[版本管理范围](#版本管理范围)。

首次配置时可在项目根目录执行：

```bash
test -f .env || cp .env.example .env
chmod 600 .env
```

填入与开发数据库一致的业务账号密码；数据库部署入口见 [MySQL 与统一部署](../infrastructure/mysql.md)。已有 `.env` 时保留实际配置，按需补充新增变量。

---

## 版本管理范围

[Git 忽略规则](../../../.gitignore)默认忽略所有文件，只允许以下内容纳入追踪：

| 范围 | 保留内容与用途 |
| --- | --- |
| 应用 | `app/**/*.py` 与 `app/infrastructure/sqlite_schema.sql`，对应镜像运行代码及 SQLite 启动初始化。 |
| 部署 | `Dockerfile`、`requirement.txt`、`.dockerignore`、`.gitignore` 与 `.env.example`，用于构建及配置。 |
| 描述文档 | `README.md`、`AGENTS.md` 与 `description/**/*.md`，保存项目说明、开发规范和接口契约。 |
| 目录层级 | `data/resource/.gitkeep`、`data/review-log/tmp-file/ingestion/.gitkeep`、`data/review-log/tmp-file/deletion/.gitkeep`、`data/feedback/files/.gitkeep`，保留固定运行目录及其父目录。 |

真实 `.env`、数据库、文件原件、日志、平台子目录、开发环境，以及 `tests/`、`experiment/`、`scripts/` 均不提交。忽略规则不删除本地文件；文档中的本地测试与实验命令需要另备对应工具与样本，新克隆不包含这些内容。

Dockerfile 只复制依赖文件与 `app/`，运行数据仍通过挂载持久化，不依赖目录占位文件进入镜像。新增非 Python 的运行必需资源时，需要同时更新 Git 允许清单及 Docker 复制规则；不得用强制添加绕过规则引入凭据或运行数据。

---

## 环境变量

| 变量 | 示例值 | 用途 |
| --- | --- | --- |
| `AUTH_REQUEST_TIMEOUT_SECONDS` | `5` | 中央用户查询、管理员查询及服务间平台令牌校验的单次总超时。 |
| `MYSQL_HOST` | `127.0.0.1` | 本机开发使用的数据库地址。 |
| `MYSQL_PORT` | `3306` | MySQL 连接端口。 |
| `MYSQL_DATABASE` | `registry` | 业务数据库名称。 |
| `MYSQL_USER` | `registry` | 业务数据库账号。 |
| `MYSQL_PASSWORD` | 空 | 业务账号密码，实际值保存在 `.env`。 |
| `SQLITE_PATH` | `data/review-log/registry.db` | SQLite 审核数据库文件路径，相对项目根目录。 |
| `SQLITE_BUSY_TIMEOUT_SECONDS` | `5` | SQLite 锁等待上限秒数。 |
| `OPENAI_API_KEY` | 空 | 模型服务密钥。 |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | 模型服务地址。 |
| `FEEDBACK_DIRECTORY` | `data/feedback` | 用户需求反馈独立 SQLite（`feedbacks.db`）与截图副本（`files/`）存储目录。 |
| `FEEDBACK_RESULT_POLL_INTERVAL_SECONDS` | `30` | 后台轮询中间件反馈处理结果的间隔秒数。 |
| `FEEDBACK_RESULT_BATCH_SIZE` | `10` | 单轮拉取中间件反馈处理结果的最大条数（1～100）。 |
| `FEEDBACK_MAX_FILES` | `5` | 单条用户反馈最多上传的截图数量（1～20）。 |
| `FEEDBACK_MAX_FILE_BYTES` | `10485760` | 单张反馈截图大小上限字节数（默认 10 MiB）。 |
| `FEEDBACK_RESULT_CONSUMER_ENABLED` | `true` | 是否随中间件会话启用反馈处理结果后台消费者。 |

MySQL 连接参数用于正式资源查询、入库与删除接收中的资源核对，以及人工批准后的正式写入。[正式文件目录 API](../../api/catalog.md)可在关闭后台消费时独立使用，首次请求时建立连接。[SQLite 基础设施](../infrastructure/sqlite.md)在应用启动时初始化两张审核表，入库接收与工作流会在 ACK 前保存审核记录；[人工入库审核服务](ingestion-review.md)与[人工删除审核服务](deletion-review.md)保存决定并恢复未完成处理，关闭消息消费也可审核已有申请。OpenAI 配置预留给后续功能。MySQL 超时配置以[数据库连接说明](../infrastructure/mysql.md#后端连接配置)为准。

配置模块通常按“进程环境优先于项目根目录 `.env`”加载，且关闭值插值。`APP_PATH_PREFIX` 是路由导入时读取的进程环境变量：直接执行入口在导入路由和头像代理配置之前设置 `/dev`，统一 Compose 固定为空，不依赖在 `.env` 中声明该变量。修改任一配置后重启服务。

用户在知识后端完成登录，registry 通过[中央用户认证](../infrastructure/middleware-user.md)直接查询用户 token。用户及管理员总表均由知识后端发布，registry 无总表同步开关；缺少平台会话或查询故障返回 503，不使用本地开发凭据放行。

中间件注册与心跳已接入应用启动流程，其配置由[中间件注册与心跳](../infrastructure/middleware-session.md)统一维护，并在启动时从进程环境或项目根目录 `.env` 读取。

[多模态模型基础设施](../infrastructure/mllm.md)使用独立的 `VLLM_MLLM_` 配置，已接入文件判重与通行证推荐。模型、embedding、推荐和 PDF 配置合法时，应用创建、共享和关闭相关客户端，支持异步调用与 PDF 页面引用；关闭后台入库消费也可[手动重新推荐](../../api/ingestion-review.md#重新推荐并保存通行证)。自动消费启用而智能配置无效时启动失败；未启用自动消费时保留审核能力，手动推荐返回 `503`。手动接口为同步 HTTP，客户端及反向代理需为模型计算预留足够超时。

[入库申请接收服务](ingestion-consumer.md)默认在中间件配置完整时启用，待审核文件保存到 `REVIEW_LOG_ROOT/tmp-file/ingestion`，正式资源才使用 `RESOURCE_ROOT`。[删除申请接收服务](deletion-consumer.md)通过 `DELETION_ENABLED` 独立启用，待审引用 resource 中的原文件，收到申请时不移动文件。删除保留目录暂不自动清理，完整规则见[审核文件存储](../infrastructure/review-file-storage.md)。

---

## 头像代理配置

头像的保存、读取及 `AVATAR_*` 配置已迁至知识后端；registry 不再装配头像存储服务，仅提供[HTTP 头像代理](../infrastructure/avatar.md)，通过 `KNOWLEDGE_ACCUMULATION_BASE_URL` 配置服务根地址及端口。员工资料继续只返回头像文件名，目录迁移见[头像迁移说明](../infrastructure/avatar.md)。

---

## 钉钉通讯录刷新配置

DINGTALK_APP_KEY、DINGTALK_APP_SECRET 是本项目手动刷新通讯录使用的应用凭据，不用于登录。DINGTALK_TIMEOUT_SECONDS、DINGTALK_REFRESH_TIMEOUT_SECONDS、DINGTALK_REFRESH_MAX_CONCURRENCY 分别控制单次请求、整轮超时和员工并发；均为空凭据时其他业务正常，刷新接口返回配置错误。配置、MySQL写权限及失败恢复见[已有员工资料刷新](personnel-refresh.md)。

`DINGTALK_PROXY_URL` 可选配置钉钉 HTTP/HTTPS 代理，空值直连，配置后失败不回退；忽略系统代理并保持 TLS 校验。token、员工及部门请求共用此配置，不影响头像、附件、中间件或模型客户端，详见[钉钉固定出口代理](personnel-refresh.md#钉钉固定出口代理)。

---

## 业务路由入口

`app/router/user.py` 已接入带管理员认证的业务路由组，完整前缀为 `/knowledge-accumulation/registry/api/user`。提供[用户列表](../../api/user.md#获取用户列表)、[部门列表](../../api/user.md#获取部门列表)、[资料刷新](../../api/user.md#刷新已有员工资料)及[授权维护](../../api/user.md#更新用户权限与管理员关系)，通过组合根共用员工仓库；不承担知识后端的登录或用户总表注册。

生产业务前缀为 `/knowledge-accumulation/registry/api`，IDE 直接启动前缀为 `/dev/knowledge-accumulation/registry/api`，两者由 `app/config/api.py` 的 `API_PREFIX` 根据进程环境确定。所有业务路由共用该值，反向代理须保留运行方式对应的完整路径。用户列表和平台管理员资料中的 `avatar_url` 只返回文件名，`/auth/me` 不包含头像字段；头像通过知识后端直接入口或 registry 管理员代理读取。

OpenAPI 和 Swagger 入口继续为 `/openapi.json`、`/docs`，Docker 健康检查无需调整。具体业务路径见 [API 参考](../../api/readme.md)。

---

## 本机开发启动

启动前配置中间件 registry 平台凭据和权威人员数据库；登录模式及免登凭据在知识后端配置；registry 如需手动刷新已有员工资料，应单独配置[钉钉通讯录凭据](personnel-refresh.md#配置与应用权限)。完整边界见[人员系统](personnel.md)。

在项目根目录执行：

```bash
conda activate registry-be
python app/main.py
```

也可以在 IDE 中直接运行 `app/main.py`，或执行 `python -m app.main`。文件内启动在导入 `app.config.api` 及业务路由之前设置 `APP_PATH_PREFIX=/dev`，业务接口为 `/dev/knowledge-accumulation/registry/api`；头像代理沿用相同开发前缀。Docker/ASGI 默认仍使用生产路径。文件内启动使用单个 worker，监听 `127.0.0.1:16000`，默认关闭代码热重载，修改代码或 `.env` 后需手动重启；通过 `app.main:app` 导入字符串加载应用，显式监控 `app/`，不依赖 IDE 的工作目录。应用装配当前认证模块、中间件注册、心跳、平台目录刷新、入库与删除接收、人工入库与删除审核恢复及停机清理生命周期；直接运行文件时按文件位置确定项目导入路径。

应用自行读取 `.env` 配置，入口为 `app/main.py` 中的 `app` 对象。直接启动时浏览器访问 `http://127.0.0.1:16000/docs` 查看接口文档，`http://127.0.0.1:16000/openapi.json` 返回当前应用 Schema。

前缀在导入时确定，不能在创建应用后才设置，否则同一进程会继续使用已缓存的旧路由与头像代理前缀。直接运行文件或模块均不依赖 reload；ASGI 导入仍由进程环境决定生产或开发路径。

如需自动重载，也可以通过命令行显式开启：

```bash
APP_PATH_PREFIX=/dev python -m uvicorn app.main:app --host 127.0.0.1 --port 16000 --reload
```

代码自动重载会执行应用关闭和重新启动，并重新登录，可能需要等待旧中间件会话过期；中央用户 token 不因 registry 重启自行失效。`.env` 不在默认 Python 文件监控范围，修改后仍需手动重启。容器入口使用不带 reload 的 Uvicorn 命令。

---

## 镜像构建与运行

在项目根目录执行：

```bash
docker build -t registry-be:dev .
docker run -d --name registry-be-dev \
  --network registry_registry \
  --env-file .env \
  -e MYSQL_HOST=mysql \
  -e MYSQL_PORT=3306 \
  -e APP_PATH_PREFIX= \
  -e KNOWLEDGE_ACCUMULATION_BASE_URL=http://knowledge-backend:8000 \
  -e MIDDLEWARE_BASE_URL=http://host.docker.internal:22000 \
  -p 127.0.0.1:8000:8000 \
  -v registry-backend-data:/workspace/data \
  registry-be:dev
```

容器内 Uvicorn 固定监听 `0.0.0.0:8000`。环境变量在运行时注入，`.env` 不复制进镜像；镜像不再设置已迁出的 `APP_ENV` 登录模式。

中间件与数据库配置由环境变量注入，无需人员名单挂载；不恢复开发登录或本地头像存储配置；通讯录刷新和头像代理按对应专题配置。管理请求校验中央 token 和注册中心管理员，普通用户原件入口校验中央 token 与来源平台文件等级；可信后台入口校验知识后端平台 token 与任务员工的实时权限，超时同样复用 `AUTH_REQUEST_TIMEOUT_SECONDS`。

上述 Docker 命令直接读取 `KEY=value`。本地 `.env` 使用无外围引号的值，保证本机配置读取与 Docker 一致；Docker `--env-file` 不会按 dotenv 规则去除引号。

上例需先启动统一部署项目的 MySQL，使用默认项目名 `registry` 创建的 `registry_registry` 网络，通过 `mysql:3306` 连接数据库，并使用 Docker Desktop 访问宿主机开发中间件。其他部署环境需调整网络和中间件地址。当前服务按单个 worker 运行，避免同一平台的多个实例竞争中间件会话。

容器内项目根目录为 `/workspace`，应用包位于 `/workspace/app`。镜像以 UID/GID `10001` 运行，`/workspace/data` 可写。SQLite 已在应用启动时初始化，必须挂载该目录以持久化审核记录和文件；使用宿主机目录挂载时需确保运行用户具有写权限。

上例将 `/workspace/data` 挂载到命名卷 `registry-backend-data`，保存已确认申请的附件；重新创建容器时继续使用同一数据卷，并与 MySQL 数据一起保留。

查看运行状态与日志：

```bash
docker ps --filter name=registry-be-dev
docker logs -f registry-be-dev
```

镜像健康检查读取 `/openapi.json`，只检查 Web 入口是否可响应。

---

## 员工状态与手动推荐上线检查

本次员工状态和推荐改动不增加 Python 依赖，不要求修改本项目 `Dockerfile`，也不新增 SQLite 表或迁移。`Dockerfile` 已复制整个 `app/`，包含共用推荐服务；实际 `.env` 和运行数据仍不进入镜像。保持单实例、单 worker，按以下顺序确认外部兼容后再更新后端。

| 检查项 | 发布要求 |
| --- | --- |
| 共享人员库 | `employees.employment_status` 为非空 `VARCHAR(16)`，默认 `employed`，约束只允许 `employed`／`resigned`。字段缺失会使人员列表和刷新失败。 |
| 新空卷初始化 | 当前统一部署 `mysql/init/001-schema.sql` 已包含员工在职状态、多部门、任职资料及约束。仅用于空卷初始化，不可用于升级已有库。 |
| 已有数据卷 | 核对实际表定义；历史 022 迁移脚本已归并入统一初始化 `001-schema.sql`（不再单独保留于知识后端），缺列或缺少约束时按 [MySQL 镜像说明](../../../../knowledge-accumulation-deploy/mysql/readme.md#初始化与数据边界)手工补齐。已迁移不重复执行，不清空卷；重建镜像不会升级旧表。 |
| 中间件 | 用户资料更新接受并返回 `employment_status`。registry 写入状态时要求回执一致；不支持会保留待同步项并报错。 |
| 前端 | 用户列表按 `employment_status` 区分在职／离职；手动推荐调用 `POST /ingestion-review/{review_id}/recommendations`，成功后替换建议列表。 |
| 请求等待 | 当前推荐为同步 HTTP；核对浏览器、前端 Nginx 和外层网关的超时。现有 registry-fe 模板为 `proxy_read_timeout 660s`，宿主机配置需独立同步，重建后端镜像不会更新网关。660 秒也不保证覆盖所有候选批次的最坏耗时。 |
| 运行配置 | 模型、embedding、推荐和 PDF 配置有效时装配手动推荐，关闭自动消费也可调用；头像缓存继续读取 `KNOWLEDGE_ACCUMULATION_AVATAR_CACHE_SECONDS`，默认 86400 秒，部署使用 `REGISTRY_KNOWLEDGE_ACCUMULATION_AVATAR_CACHE_SECONDS` 显式注入。 |

在目标数据库执行只读结构检查：

```sql
SHOW CREATE TABLE employees;
```

完整员工字段与权限要求见[员工数据契约](../../architecture/data/employee.md#在职状态)。本项目不自动执行 MySQL DDL；上述核对不代表目标生产数据库已迁移。新列迁移将历史员工默认设为在职，实际离职状态仍需通过权威信息或后续手动刷新确认。

手动推荐的组级失败会保存其余有效结果，全部组失败会保存空数组；检索或公共准备失败保留旧推荐。接口没有后台任务 ID、持久任务队列或重启恢复，网关超时不代表后端未保存，应先刷新列表再判断。接入和错误处理以[重新推荐接口](../../api/ingestion-review.md#重新推荐并保存通行证)为准。

完成数据库和中间件准备后，先发布 registry 后端，再发布依赖新字段的前端。上线验证应至少包括管理员人员列表、离职标识展示、待审列表、手动推荐写回和头像缓存响应头；`/openapi.json` 健康检查只证明 Web 入口可用。

---

## 与统一部署的关系

后端由 `knowledge-accumulation-deploy` 的 Compose `backend` 服务管理，生产源码位于 deploy 下的 `registry-be/`，构建上下文为 `./registry-be`。数据库连接固定为 `mysql:3306`，等待 MySQL 健康检查通过后启动。

运行配置统一来自 deploy 根目录 `.env`，由 Compose `environment` 显式映射；registry 专属项通常加 `REGISTRY_` 前缀，共享数据库、中间件地址和知识后端地址按部署模板填写。不再读取 `REGISTRY_BACKEND_ENV_FILE` 或子项目 `.env`，本项目 `.env` 仅用于 IDE 独立运行。生产 `APP_PATH_PREFIX` 固定为空。

Compose 使用 `backend-data:/workspace/data` 持久化运行数据。头像缓存、钉钉代理等均须在 deploy 配置中填写对应变量；容器访问宿主机代理不能使用 `127.0.0.1`，应使用容器可达地址及实际端口（本机代理为 22888）。用户需求反馈配置 `FEEDBACK_*` 对应 deploy 根目录 `.env` 中的 `REGISTRY_FEEDBACK_*`（容器内存储目录默认 `/workspace/data/feedback`，随现有 `backend-data` 命名卷持久化）。完整步骤见[统一部署说明](../../../../knowledge-accumulation-deploy/readme.md)。手工 `docker run` 示例与 Compose 使用独立数据卷，不自动迁移。

本次心跳恢复优化与额外生成通行证不新增依赖、环境变量或数据库迁移，无需修改 Dockerfile 或 Compose；需更新部署源码并重建 backend 镜像。`REGISTRY_MIDDLEWARE_RETRY_INTERVAL_SECONDS=30` 可以保留，心跳失败已由代码限制短间隔重试。保持单实例、单 worker，前端按[审核接口](../../api/ingestion-review.md)传递 `generate_new_passport`。

接入用户需求反馈通道与 `supports_auto_ops` 兼容时，新增 `python-multipart` 依赖与 6 项 `REGISTRY_FEEDBACK_*` 环境变量，不涉及 MySQL 迁移；上线前须先更新 `middleware-service`、补齐 deploy `.env` 的反馈变量并重建 `backend` 镜像。

Compose 同时提供 `registry-frontend` 服务（默认宿主机端口 `16080`），容器内 Nginx 直接向 `backend:8000` 转发完整生产 API 路径。前端与知识入口需要外层网关提供同源访问，详见[统一部署说明](../../../../knowledge-accumulation-deploy/readme.md#注册中心前端)。

容器内的 `127.0.0.1` 指向后端容器自身，不能直接使用本机开发的 MySQL 地址连接其他容器。宿主机知识后端必须监听容器可达的接口；仅监听 `127.0.0.1` 在部分部署环境中不可达。

镜像基础参考 [Python 官方镜像说明](https://hub.docker.com/_/python)。

---

## 开发前缀回归验证

本地 `tests/test_development_entry_prefix.py` 使用独立子进程验证直接运行文件、`python -m app.main`、默认 ASGI 导入和显式开发前缀。前两种方式在关闭 reload 时仍应注册完整 `/dev/knowledge-accumulation/registry/api` 路径，头像代理前缀与路由一致；默认 ASGI 导入继续注册生产路径。测试通过替换 Uvicorn 启动函数检查真实应用装配，不启动端口或应用生命周期，并显式将数据目录隔离到 `tests/tmp/`。

```bash
python -B -m unittest discover -s tests -p 'test_development_entry_prefix.py' -v
```

测试文件按项目规则仅本地保留，新克隆需另备。生产部署的端口、前缀覆盖与数据卷仍以统一部署配置为准。


---

## 平台默认文件权限上线

发布新平台默认 0 级功能前，必须先安装共享权限 gate、平台登记、人工决策标记和 outbox 四张 MySQL 表，再发布配套知识后端与 registry。首次目录快照仅建立历史基线，不补历史缺权；基线确认后再接入新平台。此版本无新增环境变量，不能只重建后端忽略迁移。步骤与核对 SQL 见[平台权限初始化](platform-permission-initialization.md#迁移与上线)。

# CLAUDE.md

此文件为 Claude Code（claude.ai/code）在此仓库中工作时提供指导。

## 项目概述

`qq-botpy` 是腾讯官方的 [QQ 机器人开放平台 API](https://bot.q.qq.com/wiki/develop/api/) Python SDK。它是一个异步、事件驱动的框架，设计风格类似 Discord.py — 用户继承 `botpy.Client`，注册事件处理器（如 `on_at_message_create`），声明 Intents 意图，然后调用 `client.run(appid, secret)` 启动。

## 构建与测试

```bash
# 安装开发依赖
pip install -r requirements.txt

# 安装 pre-commit 钩子（black + flake8）
pre-commit install

# 运行全部测试
pytest

# 运行单个测试文件
pytest tests/test_flags.py

# 运行测试并输出详细信息
pytest -v

# 代码风格检查（flake8）
flake8 .

# 代码风格检查（pylint — 仅启用了部分规则，见 .pylintrc）
pylint botpy/
```

测试位于 `tests/` 目录。运行前需要将 `tests/.test(demo).yaml` 复制为 `tests/.test.yaml`，并填入真实的 appid、secret 和频道 ID。测试使用 `unittest` + 手动驱动的 `asyncio` 事件循环（未使用 `pytest-asyncio`）。

## CI

CI 通过 Orange CI（`.orange-ci.yml`）运行：Python 3.7-slim 镜像，安装依赖后依次执行 `pylint` 和 `pytest`。

## 架构

```
Client (botpy/client.py)          — 主入口，用户继承此类
  ├── Intents (botpy/flags.py)    — 位标记：订阅哪些网关事件
  ├── BotHttp (botpy/http.py)     — 基于 aiohttp 的 HTTP 客户端，自动刷新 token；通过 Route() 拼接 URL
  ├── BotAPI (botpy/api.py)       — 类型化的 API 方法（get_guild、post_message 等），委托给 BotHttp
  ├── ConnectionSession (botpy/connection.py)
  │     ├── ConnectionState       — 解析网关下发的 payload → 分发到 Client.on_<event>
  │     └── 管理 ws 会话池，控制并发与限速
  ├── BotWebSocket (botpy/gateway.py) — 单个 ws 连接：鉴权、重连、心跳、事件分发
  └── Token (botpy/robot.py)      — access_token 生命周期管理（AppID + AppSecret → OAuth token）
```

**启动流程：** `Client.run()` → `start()` → `_bot_login()`（获取 token，拉取网关 URL）→ `_bot_init()`（创建 N 个分片 session）→ `_pool_init()` → 每个 session 实例化为 `BotWebSocket` → ws_connect → identify → READY → 心跳循环 → 分发事件。

**事件分发链路：** 网关消息 → `BotWebSocket.on_message()` → 查找 `ConnectionState.parsers[event.lower()]` → parser 创建类型化实体（Message、Member 等）→ `ConnectionState._dispatch("at_message_create", entity)` → `Client.ws_dispatch()` → `getattr(self, "on_at_message_create")(entity)`。

### 核心源文件

| 文件 | 职责 |
|---|---|
| `botpy/client.py` | `Client` 类 — 用户继承的主入口。持有事件循环、HTTP、API 和连接会话。 |
| `botpy/flags.py` | `Intents` 和 `Permission` 位标记，基于描述符的 `Flag` 系统。 |
| `botpy/http.py` | `BotHttp` — aiohttp 会话管理、token 刷新、`Route` URL 构建、连接重置时自动重试。 |
| `botpy/api.py` | `BotAPI` — 约 5700 行类型化 API 封装，返回 `botpy/types/` 中的 TypedDict 数据。 |
| `botpy/gateway.py` | `BotWebSocket` — ws 完整生命周期：连接、鉴权(op=2)、重连(op=6)、心跳(op=1，30s间隔)、事件分发(op=0)。 |
| `botpy/connection.py` | `ConnectionSession`（带并发控制的会话池管理器）和 `ConnectionState`（payload 解析 → 事件分发）。 |
| `botpy/message.py` | 数据类：`Message`、`DirectMessage`、`GroupMessage`、`C2CMessage`、`MessageAudit`、`BaseMessage`。每个都带有 `.reply()` 方法。 |
| `botpy/robot.py` | `Token`（OAuth token 生命周期）和 `Robot`（机器人用户信息）。 |
| `botpy/types/` | 所有 API/网关 payload 的 TypedDict 类型定义，与 QQ 机器人 API 数据结构一一对应。 |
| `botpy/ext/` | 可选扩展：`convert_color`（RGB→整数）、`channel_jump`（解析 `#子频道` 引用）、`cog_apscheduler`（APScheduler 集成）、`cog_yaml`（YAML 配置读取）、`command_util`（基于前缀的指令装饰器）。 |
| `botpy/errors.py` | HTTP 错误码 → 异常映射（401→AuthenticationFailedError，404→NotFoundError 等）。 |

## 重要模式

### Intents 必须与事件处理器匹配
每个事件处理器（`on_guild_create`、`on_at_message_create` 等）都需要对应的 `Intents` 标记开启。映射关系见 `botpy/flags.py` 中各 Flag 的 docstring。未开启的 intents 不会收到对应事件。

### Token 管理
每次 HTTP 请求前（`BotHttp.check_session()`）以及网关鉴权/重连前，都会调用 `Token.check_token()`。token 过期时自动刷新。`BotHttp` 负责拼接 `QQBot {token}` 格式的 Authorization 头。

### WebSocket 分片
网关接口返回 `shards` 和 `session_start_limit`。`Client._bot_init()` 为每个分片创建一个 session，根据 `max_concurrency` 计算 `session_interval` 控制建连间隔。每个分片拥有独立的 ws 连接和独立的 `session_id` 用于断线重连。

### 沙盒模式
在 `Client` 或 `BotHttp` 上设置 `is_sandbox=True`，API 请求将发往 `sandbox.api.sgroup.qq.com` 而非 `api.sgroup.qq.com`。

### 测试基础设施
测试使用 `unittest` + 手动 `asyncio.get_event_loop().run_until_complete()` 驱动，未使用 `pytest-asyncio`。测试配置文件 `tests/.test.yaml` 已被 gitignore，需从 `.test(demo).yaml` 复制并填入真实参数。

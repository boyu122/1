---
name: codebuddy-bridge
description: |
  将编程任务委托给本地 CodeBuddy（WorkBuddy）执行。
  当 OpenClaw Agent 遇到复杂编程/调试/代码审查/重构任务时，
  通过此 Skill 将任务发送给桌面端的 CodeBuddy HTTP API，
  等待 CodeBuddy 完成编码后返回结果。

  触发关键词：写代码、修复bug、代码审查、重构、调试、生成脚本、
  优化性能、写测试、部署配置、code review、debug、refactor

  工作流：
  1. OpenClaw Agent 决策需要编程能力
  2. 调用 scripts/call_codebuddy.py 发送任务到 CodeBuddy HTTP API
  3. CodeBuddy 在本地桌面执行（可直接操作文件系统、IDE）
  4. 返回执行结果给 OpenClaw，工作流继续
---

# CodeBuddy Bridge - 编程任务委托

## 概述

此 Skill 让 OpenClaw 的 Agent 能将编程任务委托给本地桌面端的 CodeBuddy（WorkBuddy）。
CodeBuddy 运行在用户的开发机上，拥有完整的文件系统访问权限、IDE 集成和本地工具链。

## 使用场景

当 OpenClaw Agent 遇到以下任务时，应使用本 Skill：

1. **编写代码** - "写一个 Python 脚本来分析数据"
2. **修复 Bug** - "修复 XXX.py 中的空指针异常"
3. **代码审查** - "审查这个项目中的认证逻辑"
4. **重构** - "把 utils.py 拆分成多个模块"
5. **调试** - "为什么启动脚本报错？帮我排查"
6. **生成测试** - "为核心模块编写单元测试"
7. **操作文件** - "在桌面上创建一个自动化脚本"

## 前置条件

CodeBuddy HTTP 服务必须已在桌面端启动。确认方式：

```bash
curl http://DESKTOP_IP:8080/api/v1/health -H "X-CodeBuddy-Request: 1"
```

## 调用方式

### 基本用法

```bash
python scripts/call_codebuddy.py \
  --task "你的编程任务描述" \
  --cwd "/path/to/project" \
  --timeout 300
```

### 参数说明

| 参数 | 必填 | 说明 |
|------|------|------|
| --task | 是 | 编程任务描述（自然语言） |
| --cwd | 否 | 工作目录，默认为 CodeBuddy 当前目录 |
| --timeout | 否 | 超时秒数，默认 300 |
| --model | 否 | 指定模型（如 claude-sonnet-4-20250514） |
| --stream | 否 | 是否流式输出结果，默认 true |

### 返回格式

```json
{
  "success": true,
  "result": "任务执行结果（文字描述）",
  "files_changed": ["path/to/file1.py", "path/to/file2.py"],
  "session_id": "abc123",
  "duration_seconds": 45.2
}
```

## 工作原理

```
OpenClaw Agent (服务器)
    │
    │ 调用 call_codebuddy.py
    ↓
CodeBuddy HTTP API (桌面 :8080)
    │  POST /api/v1/runs
    │  SSE stream 返回结果
    ↓
CodeBuddy/WorkBuddy 执行
    │  文件操作、代码生成、调试
    │  完整 IDE 工具链
    ↓
结果返回 OpenClaw
    │
    │ Agent 继续工作流
    ↓
```

## 桌面端要求

1. 安装 CodeBuddy Code CLI（或 WorkBuddy 已内置）
2. 启动 HTTP 服务：`codebuddy --serve --port 8080`
3. 如需远程访问，搭配隧道工具（frp/ngrok/Cloudflare Tunnel）

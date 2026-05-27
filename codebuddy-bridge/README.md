# CodeBuddy Bridge - OpenClaw ↔ CodeBuddy 编程能力桥接

让 **OpenClaw 多 Agent 工作流** 调用桌面端 **CodeBuddy / WorkBuddy** 执行编程任务。

```
OpenClaw (6 Agent 工作流)          CodeBuddy (桌面端)
┌──────────┐                      ┌──────────────┐
│ 分析师   │                      │              │
│ 协调者   │── HTTP API ──────→  │  编程执行     │
│ 测试者   │  call_codebuddy.py    │  文件操作     │
│ ...      │←── JSON 结果 ──────│  调试/审查    │
└──────────┘                      └──────────────┘
```

## 适用场景

你的 OpenClaw 工作流有 6 个 Agent，但编程 Agent 能力不够？用 CodeBuddy 顶上：

| OpenClaw Agent | 职责 | CodeBuddy 接管 |
|----------------|------|----------------|
| 需求分析 | 分析需求、拆解任务 | ❌ |
| 项目协调 | 管理流转 | ❌ |
| **编程执行** | **写代码、改bug** | ✅ **替换为此** |
| 测试验证 | 运行测试 | ❌ |
| 文档生成 | 写文档 | ❌ |
| 部署运维 | 部署配置 | ❌ |

## 架构

```
方案 A: HTTP API 直连（推荐）
  OpenClaw Server                     Desktop PC
  ┌──────────────┐    HTTP/SSE       ┌────────────────┐
  │ call_codebuddy│ ───────────────→ │ codebuddy --serve│
  │   .py        │ ←─────────────── │   :8080          │
  └──────────────┘    JSON result    └────────────────┘

方案 B: 文件中继（兜底，无需 CLI）
  OpenClaw Server        Shared Dir        Desktop PC
  ┌──────────┐   写任务  ┌──────────┐  监听  ┌──────────┐
  │ OpenClaw  │ ───────→ │ inbox/   │ ←──── │ watchdog  │
  │ Agent    │ ←─────── │ outbox/  │ ────→ │  .py      │
  └──────────┘   读结果  └──────────┘  写入  └──────────┘
```

## 快速开始

### 1. 桌面端：启动 CodeBuddy HTTP 服务

```bash
# 安装 CodeBuddy Code CLI（如果还没有）
npm install -g @tencent-ai/codebuddy-code

# 启动 HTTP API 服务
codebuddy --serve --port 8080 --no-browser
# 或双击桌面脚本
start-server.bat
```

验证服务正常：
```bash
curl http://127.0.0.1:8080/api/v1/health -H "X-CodeBuddy-Request: 1"
# → {"data": {"status": "ok"}}
```

### 2. OpenClaw 端：安装 Skill

```bash
# 将 openclaw-skill 目录复制到 OpenClaw skills 路径
cp -r openclaw-skill/ ~/.openclaw/skills/codebuddy-bridge/

# 或通过 ClawHub 安装（如果已发布）
openclaw skill install codebuddy-bridge
```

### 3. 配置 Agent

参考 `config/openclaw-agents.yaml`，将你的编程 Agent 替换为：

```yaml
- id: coder
  name: 编程执行者 (CodeBuddy)
  skills:
    - codebuddy-bridge
  system_prompt: |
    所有编程任务通过 codebuddy-bridge 委托桌面 CodeBuddy 执行。
```

### 4. 测试

在 OpenClaw 中发送任务：
```
@编程执行者 帮我审查 ktm_helper.py 的错误处理
```

Agent 会自动调用 `call_codebuddy.py`，将任务发送到桌面 CodeBuddy，等待返回结果。

## 远程访问（OpenClaw 在远程服务器时）

桌面端端口 8080 默认仅本地可访问。选择一种隧道方案：

### 方案 A: Cloudflare Tunnel（免费）
```bash
cloudflared tunnel --url http://localhost:8080
# 获得 https://xxx.trycloudflare.com 公网地址
```
然后在 OpenClaw 端设置环境变量：
```bash
export CODEBUDDY_BRIDGE_HOST=xxx.trycloudflare.com
export CODEBUDDY_BRIDGE_PORT=443
```

### 方案 B: frp 内网穿透
```ini
# frpc.ini (桌面端)
[codebuddy]
type = tcp
local_ip = 127.0.0.1
local_port = 8080
remote_port = 8080
```

### 方案 C: 同一局域网
直接使用桌面 IP：
```bash
export CODEBUDDY_BRIDGE_HOST=192.168.1.100
```

## 文件结构

```
codebuddy-bridge/
├── README.md                       ← 本文档
├── openclaw-skill/                 ← OpenClaw Skill 包
│   ├── SKILL.md                    ← Skill 定义
│   └── scripts/
│       └── call_codebuddy.py       ← API 调用脚本
├── desktop/                        ← 桌面端部署
│   ├── start-server.bat            ← Windows 启动
│   └── watchdog.py                 ← 文件监听兜底
└── config/
    ├── openclaw-agents.yaml        ← Agent 配置示例
    └── example-task.json           ← 任务格式示例
```

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `CODEBUDDY_BRIDGE_HOST` | 127.0.0.1 | CodeBuddy 服务地址 |
| `CODEBUDDY_BRIDGE_PORT` | 8080 | CodeBuddy 服务端口 |
| `CODEBUDDY_BRIDGE_PASSWORD` | (空) | HTTP API 密码（如启用认证） |

## 常见问题

**Q: WorkBuddy 能直接当 HTTP 服务吗？**
A: WorkBuddy 可能不内置 HTTP API。需要安装 CodeBuddy Code CLI (`npm install -g @tencent-ai/codebuddy-code`)，然后 `codebuddy --serve` 启动。

**Q: 没有 CLI 怎么办？**
A: 使用方案 B（文件中继）。OpenClaw 把任务写成 JSON 文件放到共享目录，你在 CodeBuddy 中手动处理。

**Q: 安全性？**
A: 建议启用密码认证 + HTTPS 隧道，避免裸奔在公网。

## License

MIT

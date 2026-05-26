# KTM 模具问题追踪表 — CodeBuddy Skill

[![CodeBuddy Skill](https://img.shields.io/badge/CodeBuddy-Skill-blue)](https://www.codebuddy.ai/)
[![Python](https://img.shields.io/badge/Python-3.8%2B-green)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

> **AI 驱动的模具问题追踪工作流** — 用自然语言对话自动填写 KTM 表，告别手动 Excel 操作。

## 这是什么？

KTM（模具问题追踪表）是模具制造行业常用的 Excel 表格，每次试模后需要逐行记录问题点、照片、原因分析和改善对策，跨越 T0-T4 五个阶段，每阶段有 4 列 × N 行。

传统做法是在 Excel 里手动定位单元格、插入压缩图片、来回切换 T 阶段标签页——非常繁琐。

**本 Skill 将这个过程变成 AI 对话：** 你对 CodeBuddy 说话，AI 自动写入正确的 Excel 单元格。

```
用户: "开始新KTM表，项目名 F610S前位置灯"
AI: [创建文件] → 标题已设，等待初始化...

用户: "T0第1个问题：滑块卡滞"
AI: [写入 G4 单元格] → 下一步：发照片

用户: "照片在 D:\photos\mold01.jpg"
AI: [图片压缩到5cm → 插入 H4 单元格] → 下一步：描述原因

用户: "原因是模具间隙偏小"
AI: [写入 I4 单元格] → 下一步：描述方案

用户: "改善对策：调整间隙+0.05mm"
AI: [写入 J4 单元格] → 第1个问题完成，准备第2个...
```

## 安装

### 方式一：作为 CodeBuddy Skill 安装

1. 下载 `ktm-helper.zip`（从 Releases 页面）
2. 在 CodeBuddy 中导入 Skill：设置 → Skills → 导入
3. 安装 Python 依赖：

```bash
pip install openpyxl Pillow
```

### 方式二：直接使用 Python 脚本

```bash
git clone https://github.com/YOUR_USERNAME/ktm-helper.git
cd ktm-helper
pip install openpyxl Pillow
python scripts/ktm_helper.py
```

## 快速开始

### 1. 启动新表

```bash
python scripts/ktm_helper.py <输出文件.xlsx> start "项目名" [20260526]
```

### 2. 设置 T 阶段

```bash
python scripts/ktm_helper.py <输出文件.xlsx> stage T0
```

### 3. 四步记录问题

```bash
# 第1步：记录问题点
python scripts/ktm_helper.py <输出文件.xlsx> problem "滑块卡滞"

# 第2步：插入照片
python scripts/ktm_helper.py <输出文件.xlsx> photo "D:/photos/issue.jpg"

# 第3步：原因分析
python scripts/ktm_helper.py <输出文件.xlsx> cause "模具间隙偏小"

# 第4步：改善对策（自动跳到下一行）
python scripts/ktm_helper.py <输出文件.xlsx> solution "调整间隙+0.05mm"
```

### 4. 查看进度

```bash
python scripts/ktm_helper.py <输出文件.xlsx> status
```

## T阶段列映射

| 阶段 | 问题点 | 图示 | 原因分析 | 改善对策 |
|------|--------|------|----------|----------|
| T0   | G      | H    | I        | J        |
| T1   | P      | Q    | R        | S        |
| T2   | Y      | Z    | AA       | AB       |
| T3   | AH     | AI   | AJ       | AK       |
| T4   | AQ     | AR   | AS       | AT       |

## 核心功能

- **模板克隆**：从空白模板创建新表，自动改标题和标签
- **状态持久化**：每个 Excel 文件对应一个 `.ktm_state.json`，记录当前 T 阶段和行计数
- **图片自动压缩**：插入图片时等比缩放到 5cm，JPEG 压缩，自动调整单元格大小
- **四步循环**：问题点 → 照片 → 原因 → 方案，严格按序执行
- **多阶段管理**：T0-T4 五个阶段独立追踪行进度，随时切换
- **格式刷**：将参考行的格式批量复制到目标行

## 架构

```
┌──────────────────────────────────────┐
│        用户自然语言输入                │
│  "T0第1个问题: 滑块卡滞"              │
└──────────────┬───────────────────────┘
               ↓
┌──────────────────────────────────────┐
│    AI 解析层 (CodeBuddy)              │
│    NLP意图识别 → 命令路由 → 参数提取   │
└──────────────┬───────────────────────┘
               ↓
┌──────────────────────────────────────┐
│    执行层 (Python)                    │
│    ┌──────────┐ ┌─────────┐ ┌──────┐ │
│    │模板管理器│ │状态机   │ │Excel │ │
│    │另存/改名 │ │T阶段+行 │ │读写  │ │
│    └──────────┘ └─────────┘ └──────┘ │
└──────────────────────────────────────┘

模板(只读) → 状态JSON → 工作文件.xlsx → 最终交付
```

## 项目结构

```
ktm-helper/
├── SKILL.md              # Skill 说明文件 (CodeBuddy)
├── README.md             # 本文件
├── LICENSE               # MIT
├── scripts/
│   └── ktm_helper.py     # 核心 Python 脚本
└── assets/
    ├── template.xlsx     # Excel 空白模板
    ├── 01_workflow_overview.png
    ├── 02_state_machine.png
    ├── 03_four_step_cycle.png
    └── 04_architecture.png
```

## 依赖

- Python 3.8+
- [openpyxl](https://openpyxl.readthedocs.io/) — Excel 读写
- [Pillow](https://python-pillow.org/) — 图片处理与压缩

## License

MIT © 2025

## 贡献

欢迎提交 Issue 和 Pull Request！

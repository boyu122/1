# 📈 A股盘前自动化分析 (A-Share Pre-Market Auto Analysis)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-green.svg)](https://www.python.org/)
[![CodeBuddy Skill](https://img.shields.io/badge/CodeBuddy-Skill-orange.svg)](https://www.codebuddy.ai/)

一套完整的 A 股盘前自动化分析工作流。基于免费公开数据源，自动采集大盘指数、计算技术指标（MACD/RSI/KDJ/BOLL/WR）、分析资金流向、生成做T参考区间，并通过微信/钉钉/邮件推送报告。

> **CodeBuddy Skill**：本项目同时是一个 CodeBuddy Skill，安装后可通过自然语言指令让 AI 助手帮你配置、运行、调试整个系统。

---

## ✨ 核心功能

- 🌅 **三时段分析**：早盘盘前 (08:20)、盘中实时 (11:30)、收盘复盘 (15:00)
- 📊 **五大技术指标**：MACD 金叉死叉、RSI 超买超卖、KDJ 交叉信号、BOLL 带、WR 威廉指标
- 💰 **资金流向分析**：超大单/大单/中单/小单四档资金，识别主力意图
- 🎯 **做T参考区间**：基于 ATR 波动率的买卖参考价 + 适合度评级
- 📲 **多渠道推送**：PushPlus 微信、钉钉机器人、ClawBot 微信机器人
- ⏰ **全自动定时**：Windows 任务计划 / Linux crontab 定时执行
- 🆓 **完全免费**：所有数据源零 API Key，零注册门槛

---

## 🚀 快速开始

### 环境要求

- Python 3.9+
- pip

### 安装

```bash
# 克隆项目
git clone https://github.com/YOUR_USERNAME/a-stock-auto-analysis.git
cd a-stock-auto-analysis

# 安装依赖
pip install -r requirements.txt
```

### 配置

```bash
# 复制配置模板
cp config/config.example.json config/config.json

# 编辑配置文件，填入你的自选股代码和推送方式
# 支持 pushplus / clawbot / dingtalk 三种推送渠道
```

配置示例 (`config/config.json`)：

```json
{
    "push_method": "pushplus",
    "pushplus": {
        "token": "你的pushplus_token"
    },
    "portfolio_stocks": ["1.600519", "0.300750", "1.688981"],
    "output_dir": "./reports"
}
```

### 运行

```bash
# 早盘盘前分析
python scripts/daily_report.py --mode morning

# 盘中实时分析
python scripts/daily_report.py --mode mid

# 收盘复盘分析
python scripts/daily_report.py --mode end
```

### 定时自动化

**Windows (任务计划程序)**：
1. Win + R → `taskschd.msc`
2. 创建基本任务 → 每天 08:20
3. 操作：启动程序 `python`，参数 `scripts/daily_report.py`

**Linux / Mac (crontab)**：
```bash
crontab -e
# 添加：工作日每天 08:20 执行
20 8 * * 1-5 cd /path/to/a-stock-auto-analysis && python scripts/daily_report.py
```

---

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────┐
│                  📲 推送分发层                     │
│       PushPlus / 钉钉 / ClawBot 微信机器人        │
├─────────────────────────────────────────────────┤
│                  📄 报告生成层                     │
│        Markdown 格式化 → 多模式报告输出            │
├─────────────────────────────────────────────────┤
│                  📊 指标计算层                     │
│   MACD/RSI/KDJ/BOLL/WR  │  资金流向四档分析       │
├─────────────────────────────────────────────────┤
│                  ⬇️ 数据采集层                     │
│       daily_report.py 主控  │  AKShare  API       │
├─────────────────────────────────────────────────┤
│                  🌐 数据源层                       │
│   新浪财经  │  东方财富  │  Baostock  │  AKShare   │
└─────────────────────────────────────────────────┘
```

---

## 📁 项目结构

```
a-stock-auto-analysis/
├── SKILL.md                    # CodeBuddy Skill 定义
├── README.md                   # 项目说明
├── LICENSE                     # MIT 许可证
├── requirements.txt            # Python 依赖
├── config/
│   └── config.example.json     # 配置模板
├── scripts/
│   ├── daily_report.py         # 主控制脚本（三时段分析 + 推送）
│   ├── indicators.py           # 技术指标模块（MACD/RSI/KDJ/BOLL/WR）
│   ├── capital_flow.py         # 资金流向模块（东方财富API）
│   └── clawbot_daemon.py       # 微信指令监听守护进程
├── references/
│   ├── 完全指南.md              # 详细使用教程
│   └── api-reference.md        # API/数据源参考
└── assets/
    └── trade_calendar_cache.json # 交易日历缓存
```

---

## 🔧 作为 CodeBuddy Skill 使用

### 安装方式一：通过 Skill 市场

在 CodeBuddy 中，搜索 "A股盘前自动化分析" 即可安装。

### 安装方式二：手动安装

```bash
# 复制到 CodeBuddy skills 目录
cp -r a-stock-auto-analysis ~/.codebuddy/skills/
```

安装后，在 CodeBuddy 中输入以下自然语言指令即可使用：

- "帮我配置 A 股盘前分析系统"
- "生成今天的盘前分析报告"
- "给我的自选股做技术分析"
- "设置每天早上 8:20 自动推送盘前报告"

---

## 📊 技术指标说明

| 指标 | 买入信号 | 卖出信号 |
|------|----------|----------|
| **MACD** | DIF上穿DEA (金叉) | DIF下穿DEA (死叉) |
| **RSI** | RSI < 30 超卖区 | RSI > 70 超买区 |
| **KDJ** | K上穿D + J < 0 | K下穿D + J > 100 |
| **BOLL** | 价格触及下轨反弹 | 价格触及上轨回落 |
| **WR** | WR < -80 超卖 | WR > -20 超买 |

**多指标共振**：当 ≥3 个指标同时发出看多/看空信号时，系统会标注"多指标共振"。

---

## 💰 资金流向分析

按订单金额分为四个层级：

```
🟤 超大单 (≥100万) — 机构主力行为 → 决定趋势方向
🔴 大单 (20-100万) — 大户游资行为 → 助推趋势
🟡 中单 (4-20万)   — 中户跟随行为 → 跟随趋势
🟢 小单 (<4万)      — 散户行为     → 反向指标
```

**核心信号**：主力净流入 + 散户净流出 = 主力吸筹，看涨信号。

---

## 🎯 做T参考

基于 ATR(14) 波动率自动计算：

- **T买参考价** = 昨收 − ATR × 1.5
- **T卖参考价** = 昨收 + ATR × 1.5
- **适合度** = ATR / 昨收 × 100%
  - > 3%：高适合度
  - 1.5% ~ 3%：中等适合度
  - < 1.5%：不适合做T

---

## 🔌 数据源

| 数据源 | 用途 | 费用 |
|--------|------|------|
| 新浪财经 (`hq.sinajs.cn`) | 实时行情、指数、板块 | 免费 |
| Baostock | 历史K线、交易日历 | 免费 |
| 东方财富 API | 资金流向、板块排行 | 免费 |
| 新浪 Feed | 财经新闻 | 免费 |
| PushPlus | 微信推送 | 免费额度 |

---

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

开发计划：
- [ ] 港股/美股支持
- [ ] 期权数据分析
- [ ] 浏览器端 Dashboard
- [ ] 邮件推送模板

---

## ⚠️ 免责声明

本系统仅供学习研究使用，**不构成任何投资建议**。所有技术指标和资金流向分析均基于公开数据，存在滞后性和误差可能。股市有风险，投资需谨慎。任何基于本系统的投资决策，风险自担。

---

## 📄 许可证

[MIT License](LICENSE) © 2026

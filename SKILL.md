---
name: A股盘前自动化分析
description: >
  A-share pre-market automated analysis system. Generates daily stock reports with
  MACD/RSI/KDJ/BOLL/WR indicators, capital flow analysis, and T-trading reference zones.
  Supports morning/mid-day/end-of-day three time-slot report modes. Pushes reports via
  WeChat (PushPlus/ClawBot), DingTalk, or email. Trigger keywords: A股分析, 盘前报告,
  股票技术分析, 资金流向, 做T, 每日研报, A-share analysis, stock report automation.
  This skill should be used when the user wants to set up automated A-share stock analysis,
  generate daily pre-market reports, configure stock portfolio monitoring with technical
  indicators, or deploy scheduled financial report automation with WeChat push.
---

# A股盘前自动化分析 Skill

## Overview

This skill provides a complete A-share (Chinese stock market) automated pre-market
analysis system. It fetches free market data, computes technical indicators, analyzes
capital flows, and pushes formatted reports to WeChat/DingTalk/email on a schedule.

## When to Use This Skill

Trigger this skill when the user asks to:

- Set up automated daily A-share stock analysis
- Generate pre-market/trading/after-hours reports
- Configure a stock portfolio with technical indicator monitoring
- Build a scheduled financial data pipeline with push notifications
- Deploy a WeChat bot that responds to "盘前分析" commands
- Analyze MACD/RSI/KDJ/BOLL/WR indicators for Chinese stocks

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Portfolio

Copy and edit the configuration:

```bash
cp config/config.example.json config/config.json
# Edit config.json with your stock codes and push method
```

### 3. Generate a Report

```bash
# Morning pre-market report
python scripts/daily_report.py --mode morning

# Mid-day real-time report
python scripts/daily_report.py --mode mid

# End-of-day review report
python scripts/daily_report.py --mode end
```

### 4. Set Up Scheduled Automation

- **Windows**: Task Scheduler, daily at 08:20
- **Linux/Mac**: `crontab -e`, add `20 8 * * 1-5 cd /path && python scripts/daily_report.py`

### 5. (Optional) WeChat Command Listener

```bash
python scripts/clawbot_daemon.py
```

Listens for keywords like "盘前分析", "报告", "日报" via PushPlus long-polling
and triggers report generation on demand.

## Architecture

The system follows a 5-layer pipeline:

```
Data Sources (Sina/EastMoney/Baostock) → Collection (daily_report.py)
→ Indicator Calculation (indicators.py + capital_flow.py) → Report Generation (Markdown)
→ Push Distribution (PushPlus/DingTalk/ClawBot)
```

## Scripts Reference

| Script | Purpose | Standalone |
|--------|---------|------------|
| `scripts/daily_report.py` | Main orchestrator, three report modes, push dispatch | Central entry |
| `scripts/indicators.py` | MACD/RSI/KDJ/BOLL/WR calculation, signal aggregation | Importable module |
| `scripts/capital_flow.py` | EastMoney capital flow API, 4-tier fund analysis | Importable module |
| `scripts/clawbot_daemon.py` | PushPlus long-polling, WeChat command listener | Standalone daemon |

## Configuration (`config/config.example.json`)

Key fields:

- `push_method` — "pushplus" / "clawbot" / "dingtalk"
- `portfolio_stocks` — Stock codes array (e.g., `["1.600519", "0.300750"]`)
- `commands` — Trigger keywords for clawbot_daemon
- Push credentials under `clawbot`, `pushplus`, `dingtalk` sections

## Data Sources (All Free, No API Key Required)

| Source | Data | Module |
|--------|------|--------|
| Sina Finance (`hq.sinajs.cn`) | Real-time quotes, indices, sectors | daily_report.py |
| Baostock | Historical K-line, trade calendar | daily_report.py |
| EastMoney API | Capital flow (4-tier) | capital_flow.py |
| Sina Feed | Financial news headlines | daily_report.py |

## Report Modes

| Mode | Time | Content Focus |
|------|------|---------------|
| `morning` | 08:20 pre-market | Overnight global, A50, indices preview, indicators |
| `mid` | 11:30 mid-day | Real-time prices, volume, capital flow adjustments |
| `end` | 15:00 post-market | Full-day review, sector rotation, next-day outlook |

## Indicator Signals

The skill computes five classic indicators with automated signal detection:

- **MACD** — Golden/death cross, divergence detection
- **RSI** — Overbought (>70) / Oversold (<30) zones
- **KDJ** — K/D/J cross signals, extreme zones
- **BOLL** — Band touches, squeeze detection
- **WR** — Williams %R overbought/oversold thresholds

Multi-indicator resonance scoring: When ≥3 indicators agree, a strong signal is flagged.

## Capital Flow Analysis

Four-tier order-size pyramid:
- Super-large orders (≥100万 CNY) — Institutional
- Large orders (20-100万 CNY) — Major players
- Medium orders (4-20万 CNY) — Mid-cap
- Small orders (<4万 CNY) — Retail

Signal logic: Main force net inflow + retail net outflow = accumulation signal.

## T-Trading Reference Zones

ATR(14)-based calculation:
- Support (buy reference) = Prev close − ATR × 1.5
- Resistance (sell reference) = Prev close + ATR × 1.5
- Suitability rating: ATR/Price > 3% (high), 1.5-3% (medium), <1.5% (low)

## Extending the Skill

To add new indicators:
1. Add calculation function to `indicators.py`
2. Call it in `calc_all_indicators()` within `indicators.py`
3. Update `analyze_stock()` in `daily_report.py` to include the new signal

To add new data sources:
1. Add a new fetcher method to the `FreeFetcher` class in `daily_report.py`
2. Call it in `fetch_all()`

## Troubleshooting

- **No report generated on trading day**: Check `trade_calendar_cache.json` — the calendar
  cache may need regeneration. Delete the file to force a fresh fetch.
- **API rate limiting**: The system includes built-in delays between requests. If still
  hitting limits, increase `time.sleep()` values in `daily_report.py`.
- **Push not received**: Verify config.json push credentials. Test with curl:
  `curl -X POST http://www.pushplus.plus/send/{token} -d '{"title":"test","content":"test"}'`

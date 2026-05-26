# API 与数据源参考

## 数据源总览

| 数据源 | 模块 | 接口 | 认证 | 限频 |
|--------|------|------|------|------|
| 新浪财经 | daily_report.py | `hq.sinajs.cn/list=...` | 无 | 建议 0.5s 间隔 |
| 东方财富 | capital_flow.py | `push2.eastmoney.com/api/qt/...` | 无 | 建议 1s 间隔 |
| Baostock | daily_report.py | `baostock` SDK | 无(需 login) | 内置限频 |
| 新浪 Feed | daily_report.py | `feed.mix.sina.com.cn/api` | 无 | 建议 1s 间隔 |
| PushPlus | clawbot_daemon.py | `pushplus.plus/send/` | Token | 免费 200条/天 |

---

## 新浪财经实时行情 API

### 大盘指数

```
GET http://hq.sinajs.cn/list=sh000001,sz399001,sz399006,sh000688
```

返回格式（逗号分隔）：
```
var hq_str_sh000001="上证指数,3400.50,15.30,0.45%,123456,3385200000";
// 字段: 名称,现价,涨跌额,涨跌幅,成交量(手),成交额(万元)
```

### 个股行情

```
GET http://hq.sinajs.cn/list=sh600519,sz300750
```

代码格式：`sh` + 沪市6位 / `sz` + 深市6位

返回字段：
```
名称,今开,昨收,现价,最高,最低,竞买价,竞卖价,成交数,成交额,
买1量,买1价,买2量,买2价,...,卖5量,卖5价,日期,时间
```

### 涨跌样本统计

批量获取 40 只样本股（覆盖主要行业），计算涨跌比评估市场情绪。

---

## 东方财富资金流向 API

### 个股资金流向

```
GET https://push2.eastmoney.com/api/qt/stock/get
  ?secid={market}.{code}
  &fields=f62,f64,f66,f68,f70,f184,f66,f72,f74,f76,f78
```

市场标识：
- 沪市：`1.xxxxxx`（如 `1.600519`）
- 深市：`0.xxxxxx`（如 `0.300750`）

关键字段：

| 字段 | 含义 | 单位 |
|------|------|------|
| f62 | 主力净流入 | 万元 |
| f64 | 超大单净流入 | 万元 |
| f66 | 大单净流入 | 万元 |
| f68 | 中单净流入 | 万元 |
| f70 | 小单净流入 | 万元 |
| f184 | 主力净流入占比 | % |

### 大盘资金流向

```
GET https://push2.eastmoney.com/api/qt/stock/get
  ?secid=1.000001&fields=f62,f184  # 上证
  ?secid=0.399001&fields=f62,f184  # 深证
  ?secid=0.399006&fields=f62,f184  # 创业板
```

### 主力状态分级

| 主力净流入(万元) | 状态标签 |
|-----------------|----------|
| > 5000 | 主力大幅流入 |
| 1000 ~ 5000 | 主力净流入 |
| -1000 ~ 1000 | 主力小幅进出 |
| -5000 ~ -1000 | 主力净流出 |
| < -5000 | 主力大幅流出 |

---

## Baostock K线与交易日历

### 历史K线

```python
import baostock as bs
bs.login()
rs = bs.query_history_k_data_plus(
    code, "date,open,high,low,close,volume",
    start_date='2026-01-01', frequency='d'
)
```

- `frequency='d'`：日线（也支持 w/m/5/15/30/60 分钟线）
- 免费无需注册，参数复权：`adjustflag='2'`（前复权）

### 交易日历

```python
rs = bs.query_trade_dates(start_date='2026-01-01', end_date='2026-12-31')
while rs.next():
    row = rs.get_row_data()  # [date, is_trading_day]
```

返回 `("2026-05-26", "1")` 表示交易日，`"0"` 表示非交易日。

缓存至 `trade_calendar_cache.json`，首次请求后全年有效。

---

## PushPlus 推送 API

### 发送消息

```
POST http://www.pushplus.plus/send/{token}
Content-Type: application/json

{
    "token": "your_token",
    "title": "盘前分析报告",
    "content": "<h1>Markdown内容</h1>",
    "template": "html",
    "channel": "wechat"
}
```

### 长轮询（ClawBot 指令监听）

```
GET https://www.pushplus.plus/api/message?accessKey={ak}&limit=5
```

用于 clawbot_daemon.py 监听用户微信发送的指令。

---

## 新浪财经新闻 API

### 滚动新闻

```
GET https://feed.mix.sina.com.cn/api/roll/get
  ?pageid=153&lid=2509&k=&num=20&page=1
```

返回 JSON 格式财经滚动新闻前 20 条。

### HTML 兜底

当 JSON API 不可用时，回退到抓取：
```
GET https://finance.sina.com.cn/stock/
```
用 lxml 解析 HTML，提取 `.news-list` 中的标题和链接。

---

## 指标计算公式

### MACD

```
EMA12 = EMA(CLOSE, 12)
EMA26 = EMA(CLOSE, 26)
DIF = EMA12 - EMA26
DEA = EMA(DIF, 9)
MACD柱 = 2 × (DIF - DEA)
```

### RSI

```
RS = AvgGain(14) / AvgLoss(14)
RSI = 100 - 100 / (1 + RS)
```

### KDJ

```
RSV = (CLOSE - LOW9) / (HIGH9 - LOW9) × 100
K = 2/3 × K_prev + 1/3 × RSV
D = 2/3 × D_prev + 1/3 × K
J = 3K - 2D
```

### BOLL

```
MID = MA(CLOSE, 20)
UPPER = MID + 2 × STD(CLOSE, 20)
LOWER = MID - 2 × STD(CLOSE, 20)
```

### WR (威廉指标)

```
WR = (HIGHn - CLOSE) / (HIGHn - LOWn) × 100
```

### ATR (做T区间)

```
TR = Max(H-L, |H-Cp|, |L-Cp|)
ATR = MA(TR, 14)
```

---

## 信号汇总规则

多空信号计数（各指标 +1 或 -1）：

| 指标 | 看多信号 (+1) | 看空信号 (-1) |
|------|--------------|--------------|
| MACD | 金叉 / 底背离 | 死叉 / 顶背离 |
| RSI | ≤ 30 | ≥ 70 |
| KDJ | K上穿D | K下穿D |
| BOLL | 触下轨 | 触上轨 |

汇总规则：
- bullish - bearish ≥ 3 → "多指标共振看多"
- bearish - bullish ≥ 3 → "多指标共振看空"
- 其他 → 按净差值标注偏多/中性/偏空

"""
技术指标计算模块 — 基于 Baostock K线数据
==========================================
全部免费、零依赖（仅需 OHLCV 数据）
指标：MACD / RSI / KDJ / BOLL / WR
"""

from typing import Tuple, Optional


def _sma(values: list, n: int, m: int = 1) -> list:
    """SMA 平滑移动平均"""
    result = []
    prev = 0
    for i, v in enumerate(values):
        if i == 0:
            prev = v
        else:
            prev = (m * v + (n - m) * prev) / n
        result.append(prev)
    return result


def _ema(values: list, period: int) -> list:
    """EMA 指数移动平均"""
    result = []
    k = 2.0 / (period + 1)
    for i, v in enumerate(values):
        if i == 0:
            result.append(v)
        else:
            result.append(v * k + result[-1] * (1 - k))
    return result


def _ma(values: list, period: int) -> list:
    """简单移动平均"""
    result = []
    for i in range(len(values)):
        if i < period - 1:
            result.append(sum(values[:i+1]) / (i+1))
        else:
            result.append(sum(values[i-period+1:i+1]) / period)
    return result


def _r2(v: float) -> str:
    """格式化保留2位"""
    try:
        return f"{float(v):.2f}"
    except:
        return "—"


def calc_macd(closes: list, fast=12, slow=26, signal=9) -> dict:
    """
    MACD 指标
    返回: {dif, dea, macd_bar, golden_cross, death_cross, divergence, status}
    """
    if len(closes) < slow + signal:
        return {
            "dif": None, "dea": None, "macd_bar": None,
            "golden_cross": False, "death_cross": False,
            "divergence": False, "status": "数据不足"
        }

    ema_fast = _ema(closes, fast)
    ema_slow = _ema(closes, slow)

    dif = [ema_fast[i] - ema_slow[i] for i in range(len(closes))]
    dea = _ema(dif, signal)
    macd_bar = [2 * (dif[i] - dea[i]) for i in range(len(closes))]

    cur_dif = dif[-1]
    cur_dea = dea[-1]
    cur_bar = macd_bar[-1]
    prev_dif = dif[-2] if len(dif) >= 2 else cur_dif
    prev_dea = dea[-2] if len(dea) >= 2 else cur_dea

    # 金叉/死叉
    golden_cross = prev_dif <= prev_dea and cur_dif > cur_dea
    death_cross = prev_dif >= prev_dea and cur_dif < cur_dea

    # 顶背离/底背离（价格新高而 DIF 不新高）
    divergence = ""
    lookback = min(20, len(closes))
    recent_c = closes[-lookback:]
    recent_dif = dif[-lookback:]
    c_max_idx = recent_c.index(max(recent_c))
    if c_max_idx < lookback - 3:  # 最高价不发生在最近3根K线
        dif_now = recent_dif[-1]
        dif_at_cmax = recent_dif[c_max_idx]
        if dif_now < dif_at_cmax:
            divergence = "顶背离"

    c_min_idx = recent_c.index(min(recent_c))
    if c_min_idx < lookback - 3:
        dif_now = recent_dif[-1]
        dif_at_cmin = recent_dif[c_min_idx]
        if dif_now > dif_at_cmin:
            divergence = "底背离" if not divergence else f"{divergence}+底背离"

    # 状态
    if golden_cross:
        status = "🟢 MACD 金叉，看多信号"
    elif death_cross:
        status = "🔴 MACD 死叉，看空信号"
    elif cur_dif > cur_dea:
        status = "DIF > DEA，多头" if cur_bar > 0 else "DIF > DEA，但柱线转弱"
    else:
        status = "DIF < DEA，空头" if cur_bar < 0 else "DIF < DEA，但柱线转强"

    if divergence:
        status += f" | ⚠️ {divergence}"

    return {
        "dif": round(cur_dif, 3),
        "dea": round(cur_dea, 3),
        "macd_bar": round(cur_bar, 3),
        "golden_cross": golden_cross,
        "death_cross": death_cross,
        "divergence": divergence,
        "status": status,
    }


def calc_rsi(closes: list, period: int = 14) -> dict:
    """
    RSI 相对强弱指标
    返回: {value, status, signal}
    """
    if len(closes) < period + 1:
        return {"value": None, "status": "数据不足", "signal": ""}

    gains = []
    losses = []
    for i in range(1, len(closes)):
        chg = closes[i] - closes[i-1]
        gains.append(chg if chg > 0 else 0)
        losses.append(-chg if chg < 0 else 0)

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    if avg_loss == 0:
        rsi_val = 100.0
    else:
        rs = avg_gain / avg_loss
        rsi_val = 100.0 - (100.0 / (1.0 + rs))

    rsi_val = round(rsi_val, 2)

    if rsi_val >= 80:
        status = "🔴 超买 (≥80)"
        signal = "短期见顶风险，不宜追高"
    elif rsi_val >= 70:
        status = "🟠 偏高 (70-80)"
        signal = "强势但接近超买，注意回调"
    elif rsi_val <= 20:
        status = "🟢 超卖 (≤20)"
        signal = "严重超跌，反弹动能积累"
    elif rsi_val <= 30:
        status = "🟢 偏低 (20-30)"
        signal = "弱势但有反弹预期"
    elif rsi_val <= 70:
        status = "⚪ 中性 (30-70)"
        signal = "正常波动区间"
    else:
        status = "⚪ 正常"
        signal = ""

    return {"value": rsi_val, "status": status, "signal": signal}


def calc_kdj(highs: list, lows: list, closes: list, n: int = 9) -> dict:
    """
    KDJ 随机指标
    返回: {k, d, j, status, golden_cross, death_cross}
    """
    if len(closes) < n + 2:
        return {"k": None, "d": None, "j": None, "status": "数据不足",
                "golden_cross": False, "death_cross": False}

    # 计算 RSV
    rsv_list = []
    for i in range(len(closes)):
        if i < n - 1:
            rsv_list.append(50.0)
        else:
            h_max = max(highs[i-n+1:i+1])
            l_min = min(lows[i-n+1:i+1])
            if h_max == l_min:
                rsv_list.append(50.0)
            else:
                rsv_list.append((closes[i] - l_min) / (h_max - l_min) * 100)

    # K, D, J
    k_vals = _sma(rsv_list, 3, 1)
    d_vals = _sma(k_vals, 3, 1)
    j_vals = [3 * k_vals[i] - 2 * d_vals[i] for i in range(len(k_vals))]

    cur_k = round(k_vals[-1], 2)
    cur_d = round(d_vals[-1], 2)
    cur_j = round(j_vals[-1], 2)

    prev_k = k_vals[-2] if len(k_vals) >= 2 else cur_k
    prev_d = d_vals[-2] if len(d_vals) >= 2 else cur_d

    golden_cross = prev_k <= prev_d and cur_k > cur_d
    death_cross = prev_k >= prev_d and cur_k < cur_d

    if golden_cross:
        status = "🟢 KDJ 金叉 | 看多"
    elif death_cross:
        status = "🔴 KDJ 死叉 | 看空"
    elif cur_j > 100:
        status = "🔴 J值>100 超买 | 回调风险"
    elif cur_j < 0:
        status = "🟢 J值<0 超卖 | 反弹预期"
    elif cur_k > 80:
        status = "🟠 K>80 强势偏高位"
    elif cur_k < 20:
        status = "🟢 K<20 弱势低位"
    else:
        status = "⚪ 中性区域"

    return {
        "k": cur_k, "d": cur_d, "j": cur_j,
        "status": status,
        "golden_cross": golden_cross,
        "death_cross": death_cross,
    }


def calc_boll(closes: list, period: int = 20, std_mul: float = 2.0) -> dict:
    """
    BOLL 布林带
    返回: {upper, mid, lower, width_pct, position, squeeze, status}
    """
    if len(closes) < period:
        return {"upper": None, "mid": None, "lower": None,
                "width_pct": None, "position": "数据不足",
                "squeeze": False, "status": "数据不足"}

    mid = _ma(closes, period)
    # 计算标准差
    stds = []
    for i in range(len(closes)):
        start = max(0, i - period + 1)
        seg = closes[start:i+1]
        avg = sum(seg) / len(seg)
        var = sum((x - avg) ** 2 for x in seg) / len(seg)
        stds.append(var ** 0.5)

    upper = [mid[i] + std_mul * stds[i] for i in range(len(closes))]
    lower = [mid[i] - std_mul * stds[i] for i in range(len(closes))]

    cur_close = closes[-1]
    cur_upper = round(upper[-1], 2)
    cur_mid = round(mid[-1], 2)
    cur_lower = round(lower[-1], 2)

    if cur_mid > 0:
        width_pct = round((cur_upper - cur_lower) / cur_mid * 100, 2)
    else:
        width_pct = 0

    # 价格在布林带的位置
    band_range = cur_upper - cur_lower
    if band_range > 0:
        position_pct = round((cur_close - cur_lower) / band_range * 100, 1)
    else:
        position_pct = 50

    # 判断
    if cur_close >= cur_upper * 0.995:
        pos = "触及上轨"
        status = "🔴 触及上轨，超买压力位"
    elif cur_close <= cur_lower * 1.005:
        pos = "触及下轨"
        status = "🟢 触及下轨，超卖支撑位"
    elif cur_close > cur_mid:
        pos = "中轨上方"
        status = "价格在中轨上方，偏强"
    else:
        pos = "中轨下方"
        status = "价格在中轨下方，偏弱"

    # 布林收窄
    squeeze = width_pct < 5

    if position_pct >= 85:
        pos = "上轨附近"
    elif position_pct <= 15:
        pos = "下轨附近"

    return {
        "upper": cur_upper, "mid": cur_mid, "lower": cur_lower,
        "width_pct": width_pct, "position": pos,
        "squeeze": squeeze,
        "status": status + (" | 📌 布林收窄，变盘在即" if squeeze else ""),
    }


def calc_wr(highs: list, lows: list, closes: list, period: int = 10) -> dict:
    """
    WR 威廉指标
    返回: {wr6, wr10, status}
    """
    def _wr_one(n: int) -> Optional[float]:
        if len(closes) < n:
            return None
        h_max = max(highs[-n:])
        l_min = min(lows[-n:])
        if h_max == l_min:
            return -50.0
        return (h_max - closes[-1]) / (h_max - l_min) * -100

    wr6 = _wr_one(6)
    wr10 = _wr_one(10)

    detail_wr = wr10 if wr10 is not None else wr6

    if detail_wr is None:
        return {"wr6": None, "wr10": None, "status": "数据不足"}

    wr6 = round(wr6, 2) if wr6 is not None else None
    wr10 = round(wr10, 2) if wr10 is not None else None

    if detail_wr >= -20:
        status = "🔴 WR 超买 (>" + _r2(detail_wr) + ")，短期见顶"
    elif detail_wr <= -80:
        status = "🟢 WR 超卖 (<" + _r2(detail_wr) + ")，短期见底"
    elif detail_wr >= -50:
        status = "🟠 WR 偏高位，多头但有回调压力"
    else:
        status = "🟢 WR 偏低位，弱势但有反弹空间"

    return {"wr6": wr6, "wr10": wr10, "status": status}


def calc_all_indicators(klines: list) -> dict:
    """
    从 K线列表计算全部技术指标
    klines: [{"close": ..., "high": ..., "low": ..., ...}, ...]
    返回聚合指标字典
    """
    if len(klines) < 30:
        return {
            "available": False,
            "reason": f"数据不足({len(klines)}根K线，需≥30根)",
        }

    closes = [k["close"] for k in klines if k.get("close", 0) > 0]
    highs = [k["high"] for k in klines if k.get("high", 0) > 0]
    lows = [k["low"] for k in klines if k.get("low", 0) > 0]

    # 对齐长度
    n = min(len(closes), len(highs), len(lows))
    closes = closes[-n:]
    highs = highs[-n:]
    lows = lows[-n:]

    macd = calc_macd(closes)
    rsi = calc_rsi(closes)
    kdj = calc_kdj(highs, lows, closes)
    boll = calc_boll(closes)
    wr = calc_wr(highs, lows, closes)

    # 综合信号汇总
    bullish = 0
    bearish = 0

    if macd.get("golden_cross"): bullish += 1
    if macd.get("death_cross"): bearish += 1
    if kdj.get("golden_cross"): bullish += 1
    if kdj.get("death_cross"): bearish += 1
    if rsi.get("value") and rsi["value"] <= 30: bullish += 1
    if rsi.get("value") and rsi["value"] >= 70: bearish += 1
    if boll.get("position") == "触及下轨" or boll.get("position") == "下轨附近": bullish += 1
    if boll.get("position") == "触及上轨" or boll.get("position") == "上轨附近": bearish += 1

    if bullish - bearish >= 3:
        summary = "🟢 多指标共振看多"
    elif bullish - bearish >= 1:
        summary = "🟡 偏多震荡"
    elif bearish - bullish >= 3:
        summary = "🔴 多指标共振看空"
    elif bearish - bullish >= 1:
        summary = "🟠 偏空震荡"
    else:
        summary = "⚪ 多空均衡，方向待确认"

    return {
        "available": True,
        "macd": macd,
        "rsi": rsi,
        "kdj": kdj,
        "boll": boll,
        "wr": wr,
        "summary": summary,
        "bullish_signals": bullish,
        "bearish_signals": bearish,
    }


# 用于报告格式化的辅助
def _pct(v, default="—"):
    if v is None: return default
    try:
        v = float(v)
        return f"{'+' if v > 0 else ''}{v:.2f}%"
    except:
        return default

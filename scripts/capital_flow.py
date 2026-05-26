"""
资金流向分析模块
================
数据源：东方财富免费API（零注册、零Key）
支持个股资金流向 + 大盘资金流向
"""

import logging
from typing import Optional
import requests

log = logging.getLogger("capital_flow")

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://data.eastmoney.com/",
})


def _em_market(code: str) -> str:
    """转换代码 → 东方财富市场标识: 1=沪, 0=深"""
    prefix = "sh" if code.startswith(("5", "6", "9")) else "sz"
    code_num = code
    # 去掉可能的前缀
    for p in ["sh", "sz", "SH", "SZ", "1.", "0."]:
        if code_num.startswith(p):
            code_num = code_num[len(p):]
    if prefix == "sh":
        return f"1.{code_num}"
    else:
        return f"0.{code_num}"


def get_stock_capital_flow(code: str) -> dict:
    """
    获取个股实时资金流向
    返回: {
        main_net: 主力净流入(万元), main_pct: 主力净流入占比%,
        super_large: 超大单净流入, large: 大单净流入,
        mid: 中单净流入, small: 小单净流入,
        status: 描述, signal: 操作信号
    }
    """
    try:
        secid = _em_market(code)
        url = (
            "https://push2.eastmoney.com/api/qt/stock/get"
            f"?secid={secid}"
            "&fields=f43,f44,f45,f46,f47,f48,f50,f51,f52,f55,f57,f58,f60,"
            "f62,f64,f66,f68,f70,f72,f116,f117,f162,f164,f169,f170,f171,"
            "f184,f186,f188,f190,f192"
        )
        resp = SESSION.get(url, timeout=10)
        data = resp.json()
        if not data.get("data"):
            return _empty_flow()

        d = data["data"]

        # 资金流向字段映射
        main_net = d.get("f62", 0) or 0       # 主力净流入 (万元)
        super_large = d.get("f64", 0) or 0     # 超大单净流入
        large = d.get("f66", 0) or 0           # 大单净流入
        mid = d.get("f68", 0) or 0             # 中单净流入
        small = d.get("f70", 0) or 0           # 小单净流入
        main_pct = d.get("f184", 0) or 0       # 主力净流入占比(%)

        # 计算散户净流入
        retail_net = mid + small  # 中单+小单 ≈ 散户

        # 状态判断
        if main_net > 5000:
            status = "🔥 主力大幅流入"
            signal = "主力积极做多，可跟随"
        elif main_net > 1000:
            status = "🟢 主力净流入"
            signal = "主力偏多，注意持续性"
        elif main_net > -1000:
            status = "⚪ 主力小幅进出"
            signal = "资金态度中性"
        elif main_net > -5000:
            status = "🔴 主力净流出"
            signal = "主力减仓，注意风险"
        else:
            status = "⛔ 主力大幅流出"
            signal = "主力撤退，回避为宜"

        return {
            "available": True,
            "main_net": round(main_net, 2),
            "main_pct": round(main_pct, 2),
            "super_large": round(super_large, 2),
            "large": round(large, 2),
            "mid": round(mid, 2),
            "small": round(small, 2),
            "retail_net": round(retail_net, 2),
            "status": status,
            "signal": signal,
        }

    except Exception as e:
        log.debug(f"资金流向 {code} 获取失败: {e}")
        return _empty_flow()


def get_market_capital_flow() -> dict:
    """
    获取沪深两市大盘资金流向概况
    使用东方财富资金流向概览接口
    """
    try:
        url = (
            "https://push2.eastmoney.com/api/qt/ulist.np/get"
            "?fltt=2&invt=2"
            "&fields=f1,f2,f3,f4,f12,f13,f14,f62,f184,f66,f69,f72,f75,f78,f81"
            "&secids=1.000001,0.399001,0.399006"
        )
        resp = SESSION.get(url, timeout=10)
        data = resp.json()
        if not data.get("data", {}).get("diff"):
            return {"available": False, "reason": "数据获取失败"}

        total_main = 0
        results = {}
        name_map = {"1.000001": "上证", "0.399001": "深证", "0.399006": "创业板"}

        for item in data["data"]["diff"]:
            code = item.get("f12", "")
            name = item.get("f14", "") or name_map.get(code, code)
            main_net = item.get("f62", 0) or 0
            main_pct = item.get("f184", 0) or 0
            results[name] = {
                "main_net": round(main_net, 2),
                "main_pct": round(main_pct, 2),
            }
            total_main += main_net

        summary = "🟢 大盘资金净流入" if total_main > 0 else "🔴 大盘资金净流出"
        if abs(total_main) > 20000:
            summary += "（大额）"

        return {
            "available": True,
            "indices": results,
            "total_main_net": round(total_main, 2),
            "summary": summary,
        }

    except Exception as e:
        log.debug(f"大盘资金流向失败: {e}")
        return {"available": False, "reason": str(e)}


def get_stock_flow_history(code: str, days: int = 5) -> list:
    """
    获取个股近N日资金流向历史
    返回: [{date, main_net, main_pct, ...}, ...]
    """
    try:
        secid = _em_market(code)
        url = (
            "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get"
            f"?secid={secid}"
            "&fields1=f1,f2,f3,f7"
            "&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63"
            "&lmt=10&klt=1"
        )
        resp = SESSION.get(url, timeout=10)
        data = resp.json()
        if not data.get("data", {}).get("klines"):
            return []

        history = []
        for line in data["data"]["klines"][-days:]:
            parts = line.split(",")
            if len(parts) >= 7:
                history.append({
                    "date": parts[0],
                    "main_net": round(float(parts[1]) if parts[1] != "-" else 0, 2),
                    "small_net": round(float(parts[5]) if parts[5] != "-" else 0, 2),
                    "main_pct": parts[6],
                })
        return history

    except Exception as e:
        log.debug(f"资金流向历史 {code} 失败: {e}")
        return []


def _empty_flow() -> dict:
    return {
        "available": False,
        "main_net": 0, "main_pct": 0,
        "super_large": 0, "large": 0,
        "mid": 0, "small": 0,
        "retail_net": 0,
        "status": "数据暂不可用", "signal": "",
    }


def _r2(v, default="—"):
    """格式化金额：自动从元转为万/亿"""
    if v is None:
        return default
    try:
        v = float(v)
        wan = v / 10000.0  # 元 → 万
        if abs(wan) >= 10000:       # >= 1亿
            return f"{wan / 10000:.2f}亿"
        elif abs(wan) >= 1:         # >= 1万
            return f"{wan:.0f}万"
        else:
            return f"{v:.0f}元"
    except:
        return default

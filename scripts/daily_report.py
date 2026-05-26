"""
盘前行情分析自动化脚本 v3.0 — 永久免费版
===========================================
数据源（全部免费、零注册、零 API Key）：
  - 新浪财经 hq.sinajs.cn    → A股指数/个股行情、全球市场
  - Baostock                 → 历史日K线、技术分析
  - 新浪财经新闻 RSS          → 要闻摘要

推送：PushPlus 免费版 / ClawBot 自部署
定时：每天 8:20 执行  py daily_report.py

新浪数据字段映射（已验证）：
  个股 sh/sz: [0]名称 [1]今开 [2]昨收 [3]当前价 [4]最高 [5]最低
             [6]买一价 [7]卖一价 [8]成交量(手) [9]成交额(元)
  期货 hf_: [0]当前价 [2]昨结算 [13]名称 → 涨跌幅需自行计算
  美股 gb_: [0]名称 [1]收盘价 [2]涨跌幅(%) [3]时间
  指数 s_:  [0]名称 [1]当前 [2]涨跌额 [3]涨跌幅(%) [4]成交量 [5]成交额
"""

import os, sys, json, re, logging, time, functools, argparse
from datetime import date, datetime, timedelta
from pathlib import Path

# 技术指标 + 资金流向
from indicators import calc_all_indicators
from capital_flow import (
    get_stock_capital_flow,
    get_market_capital_flow,
    get_stock_flow_history,
    _r2 as flow_r2,
)

# ── 模式解析 ──
_MODE = "morning"  # morning | mid | end
if "--mode" in sys.argv:
    idx = sys.argv.index("--mode")
    if idx + 1 < len(sys.argv):
        _MODE = sys.argv[idx + 1]
elif "-m" in sys.argv:
    idx = sys.argv.index("-m")
    if idx + 1 < len(sys.argv):
        _MODE = sys.argv[idx + 1]

# ============================================================
#  日志
# ============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("freereport")

# ============================================================
#  配置
# ============================================================
BASE_DIR = Path(__file__).resolve().parent

CONFIG = {
    "push_method": "clawbot",
    "clawbot": {
        "bot_id": os.getenv("CLAWBOT_BOT_ID", "你的bot_id@im.bot"),
        "token": os.getenv("CLAWBOT_TOKEN", "你的api_token"),
        "base_url": os.getenv("CLAWBOT_BASE_URL", "http://localhost:26322"),
    },
    "pushplus": {
        "token": os.getenv("PUSHPLUS_TOKEN", "你的pushplus_token"),
    },
    "portfolio_stocks": [],
    "output_dir": str(BASE_DIR / "reports"),
}

_cf = BASE_DIR / "config.json"
if _cf.exists():
    try:
        _ext = json.loads(_cf.read_text(encoding="utf-8"))
        for k in ["push_method", "portfolio_stocks", "output_dir"]:
            if k in _ext: CONFIG[k] = _ext[k]
        for s in ["clawbot", "pushplus"]:
            if s in _ext: CONFIG[s].update(_ext[s])
    except Exception: pass

# ============================================================
#  交易日历（Baostock 免费）
# ============================================================
TRADE_CACHE = BASE_DIR / "trade_calendar_cache.json"

def is_trade_day(check_date: date = None) -> bool:
    if check_date is None:
        check_date = date.today()
    if check_date.weekday() >= 5:
        return False
    ds = check_date.strftime("%Y-%m-%d")
    if TRADE_CACHE.exists():
        dates = json.loads(TRADE_CACHE.read_text(encoding="utf-8"))
        if ds in dates: return True
    return _fetch_trade_calendar(check_date)


def _fetch_trade_calendar(target: date) -> bool:
    try:
        import baostock as bs
        bs.login()
        rs = bs.query_trade_dates(
            start_date=target.strftime("%Y-%m-%d"),
            end_date=target.strftime("%Y-%m-%d"))
        is_trade = False
        while rs.next():
            if rs.get_row_data()[1] == "1": is_trade = True
        # 缓存全年
        year = target.year
        bs.login()
        rs = bs.query_trade_dates(
            start_date=f"{year}-01-01", end_date=f"{year}-12-31")
        dates = []
        while rs.next():
            r = rs.get_row_data()
            if r[1] == "1": dates.append(r[0])
        bs.logout()
        TRADE_CACHE.write_text(json.dumps(dates, ensure_ascii=False), encoding="utf-8")
        log.info(f"交易日历缓存: {year} 年 {len(dates)} 个交易日")
        return is_trade
    except Exception as e:
        log.warning(f"交易日历失败: {e}，默认按交易日")
        return target.weekday() < 5

# ============================================================
#  网络工具
# ============================================================
import requests
SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://finance.sina.com.cn",
})

def retry(max_tries=3, delay=2.0, backoff=2.0):
    def d(fn):
        @functools.wraps(fn)
        def w(*a, **kw):
            _d = delay
            for i in range(1, max_tries + 1):
                try: return fn(*a, **kw)
                except Exception as e:
                    if i == max_tries: raise
                    log.warning(f"{fn.__name__} 重试{i}/{max_tries}: {e}")
                    time.sleep(_d); _d *= backoff
        return w
    return d


@retry(max_tries=2)
def _get_sina(codes: list) -> dict:
    """批量获取新浪行情，返回 {code: [fields]}"""
    url = "http://hq.sinajs.cn/list=" + ",".join(codes)
    resp = SESSION.get(url, timeout=10)
    resp.encoding = "gbk"
    result = {}
    for line in resp.text.strip().split("\n"):
        if not line.strip(): continue
        m = re.match(r'var hq_str_(\w+)="(.+)"', line.strip())
        if m:
            result[m.group(1)] = m.group(2).split(",")
    return result


def _safe_float(s, default=0.0):
    try: return float(s) if s else default
    except: return default

# ============================================================
#  第一部分：数据采集
# ============================================================

class FreeFetcher:

    def __init__(self):
        import baostock as bs
        bs.login()

    def cleanup(self):
        try:
            import baostock as bs
            bs.logout()
        except: pass

    # ── 三大指数 ──

    def get_indices(self) -> dict:
        data = _get_sina(["s_sh000001", "s_sz399001", "s_sz399006"])
        mp = {"s_sh000001": "上证指数", "s_sz399001": "深证成指", "s_sz399006": "创业板指"}
        result = {}
        total = 0
        for code, name in mp.items():
            f = data.get(code, [])
            if len(f) >= 4:
                result[name] = {
                    "close": _safe_float(f[1]),
                    "pct_chg": _safe_float(f[3]),
                }
                if len(f) >= 6:
                    total += _safe_float(f[5]) / 10000  # 万→亿
        return {"indices": result, "total_amount": total}

    # ── 市场情绪 ──

    def get_market_breadth(self) -> dict:
        samples = [
            "sh600519","sh600900","sh601318","sh600036","sh601857",
            "sh600276","sh600030","sh601166","sh600887","sh601088",
            "sh601398","sh600050","sh600031","sh600104","sh601888",
            "sh600809","sh603259","sh601012","sh600585","sh601899",
            "sz000858","sz000001","sz002415","sz000333","sz002594",
            "sz300750","sz000725","sz002475","sz000651","sz300059",
            "sz002230","sz000063","sz002049","sz000568","sz300124",
            "sh688981","sh688111","sh688012","sh688036","sh688256",
        ]
        data = _get_sina(samples)
        up = down = flat = 0
        for k, f in data.items():
            if len(f) < 4: continue
            # [2]=昨收, [3]=当前价
            prev = _safe_float(f[2]); curr = _safe_float(f[3])
            if prev <= 0 or curr <= 0: continue
            pct = (curr - prev) / prev * 100
            if pct > 0.05: up += 1
            elif pct < -0.05: down += 1
            else: flat += 1
        total = up + down + flat
        return {
            "up_sample": up, "down_sample": down, "flat": flat,
            "up_ratio": up / total if total > 0 else 0.5,
        }

    # ── 板块方向 ──

    def get_sector_direction(self) -> dict:
        names = {
            "sh000808": "医药", "sh000819": "有色", "sh000820": "煤炭",
            "sh000932": "中字头", "sh000987": "材料", "sh000988": "工业",
            "sh000989": "消费", "sh000991": "医药", "sh000992": "金融",
            "sh000993": "信息技术", "sh000994": "电信", "sh000995": "公用",
        }
        data = _get_sina(list(names.keys()))
        sectors = []
        seen = set()
        for code, f in data.items():
            nm = names.get(code)
            if not nm or nm in seen: continue
            seen.add(nm)
            if len(f) < 4: continue
            sectors.append({"name": nm, "pct_chg": _safe_float(f[3])})
        sectors.sort(key=lambda x: x["pct_chg"], reverse=True)
        return {"top": sectors[:3], "bottom": sectors[-3:] if len(sectors) >= 6 else []}

    # ── 全球市场 ──

    def get_global(self) -> dict:
        data = _get_sina([
            "gb_ixic", "gb_dji", "gb_inx",
            "hf_CL", "hf_GC", "hf_CHA50CFD",
        ])
        result = {"us": {}, "futures": {}, "commodities": {}, "fx": {}}

        # 美股: [0]=名 [1]=收盘价 [2]=涨跌幅%
        us_m = {"gb_ixic": "纳斯达克", "gb_dji": "道琼斯", "gb_inx": "标普500"}
        for code, name in us_m.items():
            f = data.get(code, [])
            if len(f) >= 3:
                result["us"][name] = {
                    "close": _safe_float(f[1]),
                    "pct_chg": _safe_float(f[2]),
                }

        # 期货: [0]=当前价 [2]=昨结算 [13]=名称
        for code, label in [("hf_CL", "原油"), ("hf_GC", "黄金")]:
            f = data.get(code, [])
            if len(f) >= 3:
                curr = _safe_float(f[0]); prev = _safe_float(f[2])
                pct = (curr - prev) / prev * 100 if prev > 0 else 0
                result["commodities"][label] = {
                    "close": curr, "pct_chg": pct,
                }

        # A50
        f = data.get("hf_CHA50CFD", [])
        if len(f) >= 3:
            curr = _safe_float(f[0]); prev = _safe_float(f[2])
            pct = (curr - prev) / prev * 100 if prev > 0 else 0
            result["futures"]["A50期货"] = {"close": curr, "pct_chg": pct}

        return result

    # ── 新闻 ──

    def get_news(self, count: int = 5) -> list:
        """新浪财经滚动新闻"""
        try:
            resp = SESSION.get(
                "https://feed.mix.sina.com.cn/api/roll/get?"
                "pageid=153&lid=2509&k=&num=10&page=1&r=0",
                timeout=10)
            data = resp.json()
            if data.get("result", {}).get("status", {}).get("code") == 0:
                items = data["result"]["data"]
                return [{"title": it.get("title", "").strip(),
                         "time": it.get("ctime", ""),
                         "url": it.get("url", "")} for it in items[:count]]
        except Exception as e:
            log.warning(f"新闻失败: {e}")
        # 兜底
        try:
            resp = SESSION.get("https://finance.sina.com.cn/", timeout=10)
            resp.encoding = "utf-8"
            titles = re.findall(r'<a[^>]*>([^<]{10,80})</a>', resp.text)
            return [{"title": t.strip(), "time": "", "url": ""}
                    for t in titles[:count] if t.strip()]
        except: return []

    # ── 个股 ──

    def analyze_stock(self, code: str) -> dict:
        prefix = "sh" if code.startswith(("5", "6", "9")) else "sz"
        sc = f"{prefix}{code}"

        qt = _get_sina([sc])
        name = code
        close = pct = 0.0

        if sc in qt:
            f = qt[sc]
            name = f[0] if f[0] else code
            prev = _safe_float(f[2])
            curr = _safe_float(f[3])
            close = curr
            if prev > 0:
                pct = (curr - prev) / prev * 100

        # Baostock K线（拉长到60天，满足技术指标计算需求）
        trend = "数据不足"
        is_vol_up = False
        support = resistance = ma5 = ma10 = None
        t0 = None  # 做T推荐
        indicators = {"available": False, "reason": ""}  # 技术指标
        all_klines = []

        try:
            import baostock as bs
            bs_code = f"{prefix}.{code}"
            rs = bs.query_history_k_data_plus(
                bs_code, "date,open,high,low,close,volume",
                start_date=(date.today() - timedelta(days=80)).strftime("%Y-%m-%d"),
                end_date=date.today().strftime("%Y-%m-%d"),
                frequency="d", adjustflag="2")
            klines = []
            while rs.next():
                r = rs.get_row_data()
                klines.append({
                    "date": r[0], "open": _safe_float(r[1]),
                    "high": _safe_float(r[2]), "low": _safe_float(r[3]),
                    "close": _safe_float(r[4]), "volume": _safe_float(r[5]),
                })
            all_klines = klines

            if len(klines) >= 10:
                l10 = klines[-10:]
                ma5 = sum(k["close"] for k in l10[-5:]) / 5
                ma10 = sum(k["close"] for k in l10) / 10

                # 支撑：10日最低价（地板）；压力：10日最高价（天花板）
                raw_support = min(k["low"] for k in l10)
                raw_resistance = max(k["high"] for k in l10)
                ref_close = l10[-1]["close"]

                # ── 做T 量化计算 ──
                ranges = [k["high"] - k["low"] for k in l10 if k["high"] > 0 and k["low"] > 0]
                avg_range = sum(ranges) / len(ranges) if ranges else 0
                trs = []
                for i in range(1, len(l10)):
                    h = l10[i]["high"]; l = l10[i]["low"]; pc = l10[i-1]["close"]
                    trs.append(max(h - l, abs(h - pc), abs(l - pc)))
                atr = sum(trs) / len(trs) if trs else avg_range
                amp_pct = (avg_range / ref_close * 100) if ref_close > 0 else 0

                # 修正支撑/压力：必须支撑 < 当前价 < 压力
                if raw_support >= ref_close:
                    support = round(ref_close - atr, 2)
                else:
                    support = round(raw_support, 2)
                if raw_resistance <= ref_close:
                    resistance = round(ref_close + atr, 2)
                else:
                    resistance = round(raw_resistance, 2)

                # 做T 买卖区间
                buy_zone = round(max(support, ref_close - 0.7 * atr), 2)
                sell_zone = round(min(resistance, ref_close + 0.7 * atr), 2)
                # 确保买<卖
                if buy_zone >= sell_zone:
                    buy_zone = round(ref_close - 0.5 * atr, 2)
                    sell_zone = round(ref_close + 0.5 * atr, 2)
                stop_loss = round(buy_zone - 0.3 * atr, 2)

                # 适合度评分
                if amp_pct >= 2.5:
                    suit = "⭐⭐⭐ 非常适合"
                    hint = "振幅充足，日内空间大"
                elif amp_pct >= 1.5:
                    suit = "⭐⭐ 可以操作"
                    hint = "振幅适中，控制仓位"
                elif amp_pct >= 0.8:
                    suit = "⭐ 勉强可做"
                    hint = "振幅偏窄，利润空间有限"
                else:
                    suit = "✘ 不建议"
                    hint = "振幅太窄，手续费都不够"

                t0 = {
                    "suitability": suit,
                    "hint": hint,
                    "amp_pct": round(amp_pct, 2),
                    "avg_range": round(avg_range, 2),
                    "buy_zone": buy_zone,
                    "sell_zone": sell_zone,
                    "stop_loss": stop_loss,
                }

            if len(klines) >= 5:
                r5 = klines[-5:]
                chg = (r5[-1]["close"] - r5[0]["close"]) / r5[0]["close"] * 100
                trend = "走强" if chg > 2 else ("走弱" if chg < -2 else "企稳")
                if len(klines) >= 6:
                    avg_v = sum(k["volume"] for k in klines[-6:-1]) / 5
                    is_vol_up = klines[-1]["volume"] > avg_v * 1.2

            # ── 技术指标全面计算 ──
            indicators = calc_all_indicators(klines)

        except Exception as e:
            log.debug(f"K线 {code}: {e}")

        return {
            "name": name, "code": code, "close": close,
            "pct_chg": pct, "trend": trend,
            "is_volume_up": is_vol_up, "support": support,
            "resistance": resistance, "ma5": ma5, "ma10": ma10,
            "t0": t0,
            "indicators": indicators,
        }

    def get_stocks(self) -> list:
        codes = CONFIG.get("portfolio_stocks", [])
        if codes: return [self.analyze_stock(c) for c in codes]
        return [self.analyze_stock(c) for c in ["600519", "000858", "300750"]]

    # ── 资金流向 ──

    def get_capital_flows(self, codes: list) -> dict:
        """批量获取自选股资金流向"""
        flows = {}
        for code in codes:
            try:
                flows[code] = get_stock_capital_flow(code)
            except Exception as e:
                log.debug(f"资金流向 {code}: {e}")
                flows[code] = {"available": False}
        return flows

    # ── 汇总 ──

    def fetch_all(self) -> dict:
        codes = CONFIG.get("portfolio_stocks", [])
        if not codes:
            codes = ["600519", "000858", "300750"]

        log.info("[1/6] 指数...")
        idx = self.get_indices()
        log.info("[2/6] 情绪...")
        br = self.get_market_breadth()
        log.info("[3/6] 板块...")
        sec = self.get_sector_direction()
        log.info("[4/6] 全球...")
        gl = self.get_global()
        log.info("[5/6] 新闻+个股...")
        nw = self.get_news()
        st = self.get_stocks()
        log.info("[6/6] 资金流向...")
        mf = get_market_capital_flow()
        cf = self.get_capital_flows(codes)

        up_r = br.get("up_ratio", 0.5)
        amt = idx.get("total_amount", 0)
        mood = "活跃" if (up_r >= 0.7 and amt > 12000) else (
            "温和" if up_r >= 0.55 else ("低迷" if up_r >= 0.4 else "冰点"))

        return {
            "indices": idx, "breadth": br, "sectors": sec,
            "global": gl, "news": nw, "stocks": st, "mood": mood,
            "market_flow": mf, "capital_flows": cf,
        }

# ============================================================
#  第二部分：报告生成
# ============================================================

def _pct(v):
    if v is None: return "—"
    try:
        v = float(v)
        return f"{'+' if v > 0 else ''}{v:.2f}%"
    except: return str(v)

def _r2(v):
    if v is None: return "—"
    try: return f"{float(v):.2f}"
    except: return str(v)

def generate_report(data: dict, target_date: date = None) -> str:
    if target_date is None: target_date = date.today()
    wd = ["周一","周二","周三","周四","周五","周六","周日"][target_date.weekday()]
    ds = target_date.strftime("%Y年%m月%d日")

    L = [f"📊 **盘前速递｜{ds} {wd}**\n"]

    # 一、隔夜全球
    L.append("## 一、隔夜全球市场速览")
    g = data["global"]
    us = g.get("us", {})
    parts = [f"**{n}** {_pct(d.get('pct_chg'))}" for n, d in us.items()]
    L.append("美股：" + " · ".join(parts) + "。") if parts else None

    extras = []
    a50 = g.get("futures", {}).get("A50期货", {})
    if a50: extras.append(f"富时A50 {_r2(a50.get('close'))}（{_pct(a50.get('pct_chg'))}）")
    for nm, d in g.get("commodities", {}).items():
        extras.append(f"{nm} {_pct(d.get('pct_chg'))}")
    if extras: L.append(" · ".join(extras) + "。")

    us_sum = sum((d.get("pct_chg") or 0) for d in us.values())
    judge = ("外围承压，A股面临低开压力。" if us_sum < -1
        else ("外围平稳，A股平开概率大。" if abs(us_sum) < 0.5
        else "外围偏积极，A股存在小幅高开动能。"))
    L.append(f"\n**情绪：**{judge}\n")

    # 二、昨日复盘
    L.append("## 二、昨日 A 股复盘")
    L.append("| 指数 | 涨跌幅 |"); L.append("|------|--------|")
    for nm in ["上证指数", "深证成指", "创业板指"]:
        d = data["indices"]["indices"].get(nm, {})
        L.append(f"| {nm} | **{_pct(d.get('pct_chg'))}** |")
    L.append("")
    amt = data["indices"].get("total_amount", 0)
    L.append(f"两市成交约 **{amt:.0f}亿**。")

    sec = data["sectors"]
    if sec.get("top"):
        L.append("🔴 板块涨幅 TOP：" + "、".join(s["name"] for s in sec["top"]))
    if sec.get("bottom"):
        L.append("🟢 板块跌幅 TOP：" + "、".join(s["name"] for s in sec["bottom"]))
    br = data["breadth"]
    L.append(f"样本涨跌比 ≈ {br.get('up_sample',0)}:{br.get('down_sample',0)}（仅供参考）")
    L.append(f"**市场情绪温度：{data.get('mood','—')}**\n")

    # 三、新闻
    L.append("## 三、重要政策/消息速递")
    nw = data.get("news", [])
    if nw:
        for i, n in enumerate(nw[:3], 1): L.append(f"{i}. {n['title']}")
    else: L.append("> 暂无重要摘要。")
    L.append("")

    # 四、板块前瞻
    L.append("## 四、板块与热点前瞻")
    L.append("| 板块 | 预判 | 逻辑 |")
    L.append("|------|------|------|")
    if sec.get("top"):
        L.append(f"| **{sec['top'][0]['name']}** | ⬆ 延续活跃 | 昨日领涨，情绪共振 |")
    if sec.get("bottom"):
        L.append(f"| **{sec['bottom'][0]['name']}** | ⚖ 观察修复 | 回调后存在技术反弹窗口 |")
    us_sum2 = sum((d.get("pct_chg") or 0) for d in data["global"]["us"].values())
    L.append(f"| **科技** | 🔍 观察 | 外围科技{'偏强' if us_sum2>0 else '偏弱'}，关注传导 |")
    L.append("")

    # 五、个股 + 技术指标
    L.append("## 五、个股行情 & 技术指标")
    has_self = bool(CONFIG.get("portfolio_stocks", []))
    if not has_self: L.append("> *未设置自选股，以下为代表性蓝筹分析*\n")
    for s in data.get("stocks", []):
        code = s.get("code", "")
        L.append(f"### {s.get('name','—')}（{code}）")
        L.append(f"- 收盘 **{_r2(s.get('close'))}** | {_pct(s.get('pct_chg'))} | "
                 f"{'放量' if s.get('is_volume_up') else '缩量'}")
        L.append(f"- 趋势：{s.get('trend','—')}")
        L.append(f"- 支撑≈{_r2(s.get('support'))} | 压力≈{_r2(s.get('resistance'))}")
        if s.get("ma5"):
            L.append(f"- MA5={_r2(s['ma5'])} | MA10={_r2(s['ma10'])}")

        # ── 技术指标面板 ──
        ind = s.get("indicators", {})
        if ind.get("available"):
            macd = ind.get("macd", {})
            rsi = ind.get("rsi", {})
            kdj = ind.get("kdj", {})
            boll = ind.get("boll", {})
            wr_d = ind.get("wr", {})

            L.append(f"\n**📈 技术指标综合判定：{ind.get('summary','—')}**")
            L.append(f"  (看多信号{ind.get('bullish_signals',0)}个 · 看空信号{ind.get('bearish_signals',0)}个)")

            # MACD
            if macd.get("dif") is not None:
                L.append(f"- **MACD**: DIF={_r2(macd.get('dif'))} DEA={_r2(macd.get('dea'))} "
                         f"柱={_r2(macd.get('macd_bar'))} → {macd.get('status','')}")

            # KDJ
            if kdj.get("k") is not None:
                L.append(f"- **KDJ**: K={_r2(kdj.get('k'))} D={_r2(kdj.get('d'))} "
                         f"J={_r2(kdj.get('j'))} → {kdj.get('status','')}")

            # RSI
            if rsi.get("value") is not None:
                L.append(f"- **RSI(14)**: {_r2(rsi.get('value'))} → {rsi.get('status','')} · {rsi.get('signal','')}")

            # BOLL
            if boll.get("mid") is not None:
                L.append(f"- **BOLL**: 上轨={_r2(boll.get('upper'))} 中轨={_r2(boll.get('mid'))} "
                         f"下轨={_r2(boll.get('lower'))} | 带宽{boll.get('width_pct','—')}% · {boll.get('status','')}")

            # WR
            if wr_d.get("wr10") is not None:
                L.append(f"- **WR**: WR6={_r2(wr_d.get('wr6'))} WR10={_r2(wr_d.get('wr10'))} → {wr_d.get('status','')}")

        # 资金流向评分卡
        cf = data.get("capital_flows", {}).get(code, {})
        if cf.get("available"):
            main = cf.get("main_net", 0)
            main_pct = cf.get("main_pct", 0)
            L.append(f"- **💰 资金**: 主力{'+' if main>=0 else ''}{flow_r2(main)} "
                     f"({main_pct:.1f}%) → {cf.get('status','')}")
            if cf.get("super_large") or cf.get("large"):
                L.append(f"  超大单{flow_r2(cf.get('super_large'))} | "
                         f"大单{flow_r2(cf.get('large'))} | "
                         f"中单{flow_r2(cf.get('mid'))} | "
                         f"小单{flow_r2(cf.get('small'))}")

        # ── 做T建议 ──
        t0 = s.get("t0")
        if t0:
            L.append(f"- 🕐 做T适合度：**{t0['suitability']}**（均幅 {t0['amp_pct']}%）— {t0['hint']}")
            if t0.get("buy_zone"):
                L.append(f"- 🟢 T买区≈**{t0['buy_zone']}** | 🔴 T卖区≈**{t0['sell_zone']}** | ⛔ 止损≈**{t0['stop_loss']}**")
        else:
            L.append(f"- 🕐 做T：数据不足，无法计算")
        L.append("")

    # 六、资金流向全景
    L.append("## 六、资金流向全景")
    mf = data.get("market_flow", {})
    if mf.get("available"):
        L.append(f"**大盘资金：**{mf.get('summary','—')}（合计 {flow_r2(mf.get('total_main_net',0))}）")
        L.append("| 市场 | 主力净流入 | 主力占比 |")
        L.append("|------|-----------|---------|")
        for nm, d in mf.get("indices", {}).items():
            L.append(f"| {nm} | {flow_r2(d.get('main_net',0))} | {d.get('main_pct',0):.1f}% |")
        L.append("")

        # 个股资金排名
        flows = data.get("capital_flows", {})
        flow_rank = []
        for code, cf_d in flows.items():
            if cf_d.get("available"):
                name = ""
                for s in data.get("stocks", []):
                    if s.get("code") == code:
                        name = s.get("name", code)
                        break
                if not name:
                    name = code
                flow_rank.append((name, cf_d.get("main_net", 0)))
        if flow_rank:
            flow_rank.sort(key=lambda x: x[1], reverse=True)
            L.append("**自选股资金排名：**")
            L.append("| 排名 | 个股 | 主力净流入 |")
            L.append("|------|------|-----------|")
            for i, (nm, amt_val) in enumerate(flow_rank, 1):
                icon = "🟢" if amt_val > 0 else "🔴"
                L.append(f"| {i} | {icon} {nm} | {flow_r2(amt_val)} |")
            L.append("")
    else:
        L.append("> 资金流向数据暂不可用\n")

    # 七、操作建议
    L.append("## 七、今日操作参考建议")
    mood = data.get("mood", "低迷")
    advice = {
        "冰点": ("5成", "急跌试错+拉升兑现", "情绪极冷，中性仓位灵活"),
        "低迷": ("5成", "低吸不追高", "缩量+情绪低，等待信号"),
        "温和": ("5-6成", "控仓观望", "方向未明"),
        "活跃": ("6-7成", "顺势聚焦主线", "赚钱效应好"),
    }.get(mood, ("5成", "控仓观望", "等待方向明朗"))
    L.append("| 维度 | 建议 |"); L.append("|------|------|")
    L.append(f"| **仓位** | {advice[0]} |")
    L.append(f"| **策略** | {advice[1]} |")
    L.append(f"| **逻辑** | {advice[2]} |\n")

    if sec.get("top"):
        L.append(f"- 方向①：**{sec['top'][0]['name']}** — 观察开盘能否延续强势")
    if sec.get("bottom"):
        L.append(f"- 方向②：**{sec['bottom'][0]['name']}** — 关注超跌修复信号")
    L.append("")

    L.append("---")
    L.append("> ⚠️ 以上内容由 AI 基于免费公开数据生成，不构成投资建议。")
    L.append("> 股市有风险，投资须谨慎，请独立作出决策。")
    L.append("> 🆓 数据：新浪财经 · Baostock | 永久免费")
    return "\n".join(L)

# ============================================================
#  第三部分：推送
# ============================================================

def push_wechat(title: str, content: str) -> bool:
    method = CONFIG.get("push_method", "clawbot")
    if method == "pushplus":
        token = CONFIG.get("pushplus", {}).get("token", "")
        if not token or "你的pushplus_token" in token:
            log.warning("PushPlus token 未配置")
            return False
        try:
            r = requests.post(f"http://www.pushplus.plus/send/{token}",
                json={"token": token, "title": title, "content": content,
                      "channel": "clawbot", "template": "txt"}, timeout=15)
            ok = r.json().get("code") == 200
            log.info("PushPlus " + ("OK" if ok else f"失败: {r.json()}"))
            return ok
        except Exception as e:
            log.error(f"PushPlus 异常: {e}"); return False
    elif method == "dingtalk":
        webhook = CONFIG.get("dingtalk", {}).get("webhook_url", "")
        if not webhook or "你的token" in webhook:
            log.warning("钉钉 Webhook 未配置")
            return False
        try:
            r = requests.post(webhook,
                json={"msgtype": "markdown",
                      "markdown": {"title": title, "text": f"## {title}\n\n{content}"}},
                timeout=15)
            ok = r.json().get("errcode") == 0
            log.info("钉钉 " + ("OK" if ok else f"失败: {r.json()}"))
            return ok
        except Exception as e:
            log.error(f"钉钉 异常: {e}"); return False
    else:
        cfg = CONFIG.get("clawbot", {})
        bid = cfg.get("bot_id", ""); tok = cfg.get("token", "")
        if not bid or "你的bot_id" in bid:
            log.warning("ClawBot 未配置"); return False
        try:
            r = requests.post(
                f"{cfg.get('base_url','http://localhost:26322')}/bots/{bid}/messages",
                json={"text": f"*{title}*\n\n{content}"},
                headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
                timeout=15)
            ok = r.json().get("code") == 200
            log.info("ClawBot " + ("OK" if ok else f"失败: {r.json()}"))
            return ok
        except Exception as e:
            log.error(f"ClawBot 异常: {e}"); return False

# ============================================================
#  盘中/尾盘专用分析
# ============================================================

def _analyze_intraday(code: str) -> dict:
    """盘中实时分析个股：新浪实时报价 + Baostock 日K背景"""
    prefix = "sh" if code.startswith(("5", "6", "9")) else "sz"
    sc = f"{prefix}{code}"

    qt = _get_sina([sc])
    name = code
    open_p, prev_close, current, high, low, volume, amount = 0, 0, 0, 0, 0, 0, 0
    pct_chg = 0.0

    if sc in qt:
        f = qt[sc]
        name = f[0] if f[0] else code
        open_p  = _safe_float(f[1])
        prev_close = _safe_float(f[2])
        current = _safe_float(f[3])
        high    = _safe_float(f[4])
        low     = _safe_float(f[5])
        volume  = _safe_float(f[8])   # 手
        amount  = _safe_float(f[9])   # 元
        if prev_close > 0:
            pct_chg = (current - prev_close) / prev_close * 100

    # 振幅
    amp = ((high - low) / prev_close * 100) if prev_close > 0 and high > low else 0

    # 开盘至今表现
    open_to_now = ((current - open_p) / open_p * 100) if open_p > 0 else 0

    # Baostock 均线背景
    ma5 = ma10 = None
    support = resistance = None
    try:
        import baostock as bs
        bs_code = f"{prefix}.{code}"
        rs = bs.query_history_k_data_plus(
            bs_code, "date,open,high,low,close,volume",
            start_date=(date.today() - timedelta(days=30)).strftime("%Y-%m-%d"),
            end_date=(date.today() - timedelta(days=1)).strftime("%Y-%m-%d"),
            frequency="d", adjustflag="2")
        klines = []
        while rs.next():
            r = rs.get_row_data()
            klines.append({
                "date": r[0], "close": _safe_float(r[4]),
                "high": _safe_float(r[2]), "low": _safe_float(r[3]),
            })
        if len(klines) >= 10:
            l10 = klines[-10:]
            ma5 = sum(k["close"] for k in l10[-5:]) / 5
            ma10 = sum(k["close"] for k in l10) / 10
            raw_s = min(k["low"] for k in l10)
            raw_r = max(k["high"] for k in l10)
            if raw_s < current: support = round(raw_s, 2)
            if raw_r > current: resistance = round(raw_r, 2)
    except Exception:
        pass

    return {
        "name": name, "code": code,
        "current": current, "open": open_p, "prev_close": prev_close,
        "high": high, "low": low,
        "pct_chg": round(pct_chg, 2), "amp": round(amp, 2),
        "open_to_now": round(open_to_now, 2),
        "volume": volume, "amount": amount,
        "ma5": ma5, "ma10": ma10,
        "support": support, "resistance": resistance,
    }


def _get_mid_indexes() -> dict:
    """盘中三大指数实时数据"""
    data = _get_sina(["s_sh000001", "s_sz399001", "s_sz399006"])
    mp = {"s_sh000001": "上证指数", "s_sz399001": "深证成指", "s_sz399006": "创业板指"}
    result = {}
    total = 0
    for code, name in mp.items():
        f = data.get(code, [])
        if len(f) >= 6:
            result[name] = {
                "current": _safe_float(f[1]),
                "pct_chg": _safe_float(f[3]),
                "amount": _safe_float(f[5]) / 10000,  # 亿
            }
            total += _safe_float(f[5]) / 10000
    return {"indices": result, "total_amount": total}


def generate_mid_report(data: dict, target_date: date = None) -> str:
    """盘中操作报告 — 上午 10:00"""
    if target_date is None:
        target_date = date.today()
    ds = target_date.strftime("%Y年%m月%d日")
    now = datetime.now().strftime("%H:%M")

    L = [f"⏰ **盘中速递｜{ds} {now}**\n"]

    idx = data.get("indexes", {})
    L.append("## 一、早盘指数扫描")
    L.append("| 指数 | 当前 | 涨跌 | 成交额 |")
    L.append("|------|------|------|--------|")
    for nm, d in idx.get("indices", {}).items():
        L.append(f"| {nm} | {_r2(d.get('current'))} | {_pct(d.get('pct_chg'))} | {d.get('amount',0):.0f}亿 |")
    L.append(f"\n两市成交 **{idx.get('total_amount',0):.0f}亿**（首小时）\n")

    # 情绪判断
    total_amt = idx.get("total_amount", 0)
    avg_pct = sum(d.get("pct_chg", 0) for d in idx.get("indices", {}).values()) / max(len(idx.get("indices", {})), 1)
    if avg_pct > 0.5 and total_amt > 3000:
        mood = "🔥 放量上攻，早盘情绪积极"
    elif avg_pct < -0.5 and total_amt > 3000:
        mood = "⚠️ 放量下探，早盘承压明显"
    elif abs(avg_pct) < 0.3 and total_amt < 2000:
        mood = "😴 缩量震荡，多空观望"
    else:
        mood = "📊 正常波动，方向待确认"
    L.append(f"**早盘情绪：**{mood}\n")

    # 个股
    L.append("## 二、自选股盘中扫描")
    for s in data.get("stocks", []):
        code = s.get("code", "")
        L.append(f"### {s.get('name','—')}（{code}）")
        L.append(f"- 现价 **{_r2(s.get('current'))}** | {_pct(s.get('pct_chg'))} | "
                 f"振幅 {s.get('amp',0):.2f}%")
        L.append(f"- 开盘→现在：{_pct(s.get('open_to_now'))} | 最高 {_r2(s.get('high'))} | 最低 {_r2(s.get('low'))}")
        if s.get("ma5"):
            L.append(f"- MA5={_r2(s['ma5'])} | MA10={_r2(s['ma10'])} | "
                     f"支撑≈{_r2(s.get('support'))} | 压力≈{_r2(s.get('resistance'))}")

        # 盘中资金流向
        cf = data.get("capital_flows", {}).get(code, {})
        if cf.get("available"):
            main = cf.get("main_net", 0)
            main_pct = cf.get("main_pct", 0)
            icon = "🟢" if main > 1000 else ("🔴" if main < -1000 else "⚪")
            L.append(f"- {icon} 主力资金：{'+' if main>=0 else ''}{flow_r2(main)}（占比 {main_pct:.1f}%）| {cf.get('status','')}")

        # 盘中信号
        cur = s.get("current", 0)
        pct = s.get("pct_chg", 0)
        amp = s.get("amp", 0)
        open2now = s.get("open_to_now", 0)
        signals = []

        # 突破均线
        if s.get("ma5") and cur > s["ma5"]:
            signals.append("⬆ 站上 MA5")
        if s.get("ma5") and cur < s["ma5"]:
            signals.append("⬇ 跌破 MA5")
        if s.get("ma10") and cur > s["ma10"]:
            signals.append("MA10 上方运行" if "站上 MA5" in signals else "⬆ 站上 MA10")

        # 冲高回落 / 探底回升
        if open2now < -1 and pct > -1:
            signals.append("🔍 低开后回升，关注承接")
        if open2now > 1 and pct < 1:
            signals.append("⚠️ 高开回落，注意兑现")

        # 振幅信号
        if amp > 3:
            signals.append("💡 振幅已超3%，日内空间充足")
        if amp > 5:
            signals.append("⚡ 振幅超5%，波动加剧")

        # 资金背离信号
        if cf.get("available") and abs(pct) > 1:
            main_val = cf.get("main_net", 0)
            if pct > 1 and main_val < -500:
                signals.append("⚠️ 涨但主力流出，警惕诱多")
            if pct < -1 and main_val > 500:
                signals.append("💡 跌但主力流入，可能是洗盘")

        if signals:
            L.append("- 信号：" + " | ".join(signals))
        else:
            L.append("- 信号：暂无明确信号，观望为主")

        # 做T区间（盘中）
        if s.get("support") and s.get("resistance"):
            buy_t = round(s["support"] + (cur - s["support"]) * 0.3, 2) if cur > s["support"] else s["support"]
            sell_t = round(cur + (s["resistance"] - cur) * 0.5, 2) if cur < s["resistance"] else s["resistance"]
            if buy_t < cur < sell_t:
                L.append(f"- 🟢 盘中T买区≈**{buy_t}** | 🔴 盘中T卖区≈**{sell_t}**")
        L.append("")

    # 资金总览
    mf = data.get("market_flow", {})
    if mf.get("available"):
        L.append("## 三、盘中资金流向概览")
        L.append(f"**大盘资金：**{mf.get('summary','—')}（合计 {flow_r2(mf.get('total_main_net',0))}）")
        flows = data.get("capital_flows", {})
        in_names = []
        out_names = []
        for code, cf_d in flows.items():
            if cf_d.get("available"):
                for s_d in data.get("stocks", []):
                    if s_d.get("code") == code:
                        name = s_d.get("name", code)
                        break
                else:
                    name = code
                main_val = cf_d.get("main_net", 0)
                if main_val > 500:
                    in_names.append(f"{name}({flow_r2(main_val)})")
                elif main_val < -500:
                    out_names.append(f"{name}({flow_r2(main_val)})")
        if in_names:
            L.append(f"> 🟢 主力流入：{'、'.join(in_names)}")
        if out_names:
            L.append(f"> 🔴 主力流出：{'、'.join(out_names)}")
        if not in_names and not out_names:
            L.append("> ⚪ 资金流动平稳，无明显异动")
        L.append("")

    # 操作建议
    L.append("## 三、盘中操作建议" if not mf.get("available") else "## 四、盘中操作建议")
    L.append("| 情景 | 操作 |")
    L.append("|------|------|")
    L.append("| 📈 强势股（涨>2%+放量） | 持有为主，冲高可 T 卖 |")
    L.append("| 📉 弱势股（跌>2%+缩量） | 轻仓观望，不急于抄底 |")
    L.append("| 📊 震荡股（±1%窄幅） | 等待方向，不做无效操作 |")
    L.append("| 🔄 回踩支撑 | 缩量回踩均线可考虑 T 买 |")
    L.append("")

    # 方向提示
    top_stocks = sorted(data.get("stocks", []), key=lambda x: x.get("pct_chg", 0), reverse=True)
    if top_stocks:
        L.append(f"- 🏆 最强：**{top_stocks[0].get('name')}** {_pct(top_stocks[0].get('pct_chg'))}")
        L.append(f"- 📉 最弱：**{top_stocks[-1].get('name')}** {_pct(top_stocks[-1].get('pct_chg'))}")
    L.append("")

    L.append("---")
    L.append("> ⚠️ 盘中数据实时更新，以上内容由 AI 基于公开数据生成，不构成投资建议。")
    L.append("> 🕐 下一份报告：尾盘 14:30 发送")
    return "\n".join(L)


def generate_end_report(data: dict, target_date: date = None) -> str:
    """尾盘操作报告 — 下午 14:30"""
    if target_date is None:
        target_date = date.today()
    ds = target_date.strftime("%Y年%m月%d日")
    now = datetime.now().strftime("%H:%M")

    L = [f"🌇 **尾盘速递｜{ds} {now}**\n"]

    idx = data.get("indexes", {})
    L.append("## 一、全天走势回顾")
    L.append("| 指数 | 当前 | 涨跌 | 成交额 |")
    L.append("|------|------|------|--------|")
    for nm, d in idx.get("indices", {}).items():
        L.append(f"| {nm} | {_r2(d.get('current'))} | {_pct(d.get('pct_chg'))} | {d.get('amount',0):.0f}亿 |")
    total_amt = idx.get("total_amount", 0)
    L.append(f"\n两市成交 **{total_amt:.0f}亿**（全天预估 **{total_amt/0.7:.0f}亿**）\n")

    # 全天定性
    avg_pct = sum(d.get("pct_chg", 0) for d in idx.get("indices", {}).values()) / max(len(idx.get("indices", {})), 1)
    if avg_pct > 0.8:
        summary = "✅ 全天强势运行，赚钱效应较好"
    elif avg_pct > 0.3:
        summary = "📈 全天偏强震荡，个股分化"
    elif avg_pct > -0.3:
        summary = "📊 全天窄幅波动，多空均衡"
    elif avg_pct > -0.8:
        summary = "📉 全天偏弱，个股承压"
    else:
        summary = "🔻 全天弱势下行，防御为主"
    L.append(f"**全天定性：**{summary}\n")

    # 个股
    L.append("## 二、自选股尾盘扫描")
    for s in data.get("stocks", []):
        code = s.get("code", "")
        L.append(f"### {s.get('name','—')}（{code}）")
        L.append(f"- 现价 **{_r2(s.get('current'))}** | {_pct(s.get('pct_chg'))} | "
                 f"振幅 {s.get('amp',0):.2f}%")
        L.append(f"- 最高 {_r2(s.get('high'))} | 最低 {_r2(s.get('low'))} | "
                 f"开盘价 {_r2(s.get('open'))}")

        # 尾盘资金
        cf = data.get("capital_flows", {}).get(code, {})
        if cf.get("available"):
            main = cf.get("main_net", 0)
            main_pct = cf.get("main_pct", 0)
            icon = "🟢" if main > 1000 else ("🔴" if main < -1000 else "⚪")
            L.append(f"- {icon} 全天主力资金：{'+' if main>=0 else ''}{flow_r2(main)}（占比 {main_pct:.1f}%）")

        cur = s.get("current", 0)
        pct = s.get("pct_chg", 0)
        signals = []

        # 尾盘特有信号
        open2now = s.get("open_to_now", 0)
        if open2now > 1.5 and cur > s.get("high", cur) * 0.99:
            signals.append("🔺 持续走高，尾盘注意获利回吐")
        if open2now < -2:
            signals.append("🔻 全天弱势，尾盘或加速下行")
        if abs(pct) < 0.3 and s.get("amp", 0) < 2:
            signals.append("😴 全天窄幅，观望等方向")

        # 资金信号
        if cf.get("available"):
            main_val = cf.get("main_net", 0)
            if pct > 1.5 and main_val < -1000:
                signals.append("⚠️ 价涨钱出，尾盘警惕回落")
            if pct < -1.5 and main_val > 1000:
                signals.append("💡 价跌钱进，尾盘可能是低吸机会")

        # 尾盘博弈建议
        if s.get("support") and cur < s.get("support", cur) * 1.02:
            signals.append("💰 靠近支撑位，尾盘可考虑轻仓布局")

        if s.get("resistance") and cur > s.get("resistance", cur) * 0.98 and pct > 0:
            signals.append("⚠️ 逼近压力位，尾盘可适当减仓")

        # 均线
        if s.get("ma5"):
            if cur > s["ma5"]:
                signals.append(f"站上 MA5({_r2(s['ma5'])})，短线偏强")
            else:
                signals.append(f"跌破 MA5({_r2(s['ma5'])})，短线偏弱")

        if signals:
            L.append("- 信号：" + " | ".join(signals))
        L.append("")

        # 明日预估区间
        if s.get("support") and s.get("resistance"):
            tmr_support = round(s["support"], 2)
            tmr_resistance = round(s["resistance"], 2)
            L.append(f"- 明日参考区间：{tmr_support} — {tmr_resistance}")
        L.append("")

    # 尾盘操作清单
    L.append("## 三、尾盘操作清单（14:30-15:00）")
    L.append("| 操作类型 | 条件 | 建议 |")
    L.append("|----------|------|------|")
    L.append("| 🟢 **尾盘低吸** | 缩量回踩支撑+跌幅<3% | 轻仓试探，止损设支撑下方1% |")
    L.append("| 🔴 **尾盘减仓** | 全天冲高回落+量能衰减 | 减1/3-1/2，保住利润 |")
    L.append("| 🟡 **持有不动** | 窄幅震荡+方向不明 | 持股观望，不操作 |")
    L.append("| ⚪ **清仓回避** | 放量破位+跌幅>5% | 尾盘全部离场，次日再战 |")
    L.append("")

    # 具体建议
    L.append("## 四、持仓明日预判")
    for s in data.get("stocks", []):
        cur = s.get("current", 0)
        pct = s.get("pct_chg", 0)
        name = s.get("name", s.get("code", ""))
        if pct > 2 and s.get("resistance") and cur > s["resistance"] * 0.95:
            L.append(f"- **{name}**：强势突破，明日关注回踩确认，可持股待涨")
        elif pct < -2:
            L.append(f"- **{name}**：弱势未改，明日若再低开不破今日最低可博反弹")
        elif pct > 0:
            L.append(f"- **{name}**：温和收涨，明日看能否延续，上方压力≈{_r2(s.get('resistance'))}")
        else:
            L.append(f"- **{name}**：窄幅整理，等待方向选择")
    L.append("")

    L.append("---")
    L.append("> ⚠️ 尾盘数据为实时数据，以上内容由 AI 基于公开数据生成，不构成投资建议。")
    L.append("> 🕐 明日盘前 8:20 将发送盘前分析")
    return "\n".join(L)


# ============================================================
#  第四部分：主流程
# ============================================================

def main():
    today = date.today()
    mode_names = {"morning": "盘前", "mid": "盘中", "end": "尾盘"}
    mode_label = mode_names.get(_MODE, _MODE)

    log.info("=" * 50)
    log.info(f"{mode_label}报告 v3.0 免费版 | {today} | 模式={_MODE}")
    log.info("=" * 50)

    if not is_trade_day(today):
        log.info(f"非交易日，跳过"); return

    # ── 盘中/尾盘模式：实时扫描 ──
    if _MODE in ("mid", "end"):
        import baostock as bs
        bs.login()
        try:
            log.info("[1/3] 实时指数...")
            idx = _get_mid_indexes()
            log.info("[2/3] 实时个股...")
            codes = CONFIG.get("portfolio_stocks", [])
            if not codes:
                codes = ["512800", "159851", "515880", "002006"]
            stocks = [_analyze_intraday(c) for c in codes]
            log.info("[3/3] 资金流向...")
            mf = get_market_capital_flow()
            cf = {}
            for code in codes:
                try:
                    cf[code] = get_stock_capital_flow(code)
                except Exception as e:
                    log.debug(f"资金流向 {code}: {e}")

            data = {"indexes": idx, "stocks": stocks,
                    "market_flow": mf, "capital_flows": cf}

            log.info("生成报告...")
            if _MODE == "mid":
                report = generate_mid_report(data, today)
                prefix = "盘中"
                title_prefix = "盘中速递"
            else:
                report = generate_end_report(data, today)
                prefix = "尾盘"
                title_prefix = "尾盘速递"

            out_dir = Path(CONFIG.get("output_dir", "./reports"))
            out_dir.mkdir(parents=True, exist_ok=True)
            fp = out_dir / f"{prefix}操作_{today.strftime('%Y%m%d')}.md"
            fp.write_text(report, encoding="utf-8")
            log.info(f"已保存: {fp}")

            title = f"{title_prefix}｜{today.strftime('%Y年%m月%d日')}"
            ok = push_wechat(title, report)

            log.info("=" * 50)
            log.info(f"完成 | {fp.name} | 推送:{'OK' if ok else '跳过'}")
            log.info("=" * 50)

            try:
                print(report[:600])
            except: pass

        except Exception as e:
            log.exception(f"异常: {e}")
            raise
        finally:
            try: bs.logout()
            except: pass
        return

    # ── 盘前模式（原有逻辑）──
    log.info("交易日，开始采集...")
    fetcher = FreeFetcher()
    try:
        data = fetcher.fetch_all()
        log.info("生成报告...")
        report = generate_report(data, today)

        out_dir = Path(CONFIG.get("output_dir", "./reports"))
        out_dir.mkdir(parents=True, exist_ok=True)
        fp = out_dir / f"每日盘前分析_{today.strftime('%Y%m%d')}.md"
        fp.write_text(report, encoding="utf-8")
        log.info(f"已保存: {fp}")

        title = f"盘前速递｜{today.strftime('%Y年%m月%d日')}"
        ok = push_wechat(title, report)

        log.info("=" * 50)
        log.info(f"完成 | {fp.name} | 推送:{'OK' if ok else '跳过'}")
        log.info("=" * 50)

        try:
            print(report[:600])
        except: pass

    except Exception as e:
        log.exception(f"异常: {e}")
        raise
    finally:
        fetcher.cleanup()

if __name__ == "__main__":
    main()

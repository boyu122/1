#!/usr/bin/env python3
"""
ClawBot 指令监听守护进程
通过 PushPlus 长轮询监听从微信 ClawBot 发来的指令，自动触发盘前报告。
用法：py clawbot_daemon.py
"""

import json
import time
import logging
import sys
import subprocess
from pathlib import Path
from datetime import datetime

import requests

# ── 日志 ──
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
    handlers=[logging.StreamHandler()],
)
log = logging.getLogger("daemon")

# ── 配置 ──
BASE_DIR = Path(__file__).parent
CONFIG_FILE = BASE_DIR / "config.json"
POLL_INTERVAL = 12  # 轮询间隔（秒），建议 >= 11
ACCESS_KEY_REFRESH = 6500  # accessKey 刷新间隔（秒），略短于 7200

def load_config():
    if not CONFIG_FILE.exists():
        log.error(f"配置文件不存在: {CONFIG_FILE}")
        sys.exit(1)
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def get_access_key(cfg: dict) -> str | None:
    """用 token + secretKey 获取 accessKey"""
    token = cfg.get("pushplus", {}).get("token", "")
    secret = cfg.get("pushplus", {}).get("secretKey", "")

    if not token or not secret or len(secret) < 32 or "改成" in secret:
        log.error("secretKey 未配置或长度不足 32 位，请先配置 config.json")
        return None

    try:
        resp = requests.post(
            "https://www.pushplus.plus/api/common/openApi/getAccessKey",
            json={"token": token, "secretKey": secret},
            timeout=15,
        )
        data = resp.json()
        if data.get("code") == 200:
            ak = data["data"]["accessKey"]
            log.info(f"accessKey 获取成功，有效期 {data['data']['expiresIn']}s")
            return ak
        else:
            log.error(f"accessKey 获取失败: {data}")
            return None
    except Exception as e:
        log.error(f"accessKey 请求异常: {e}")
        return None

def poll_messages(access_key: str) -> list[str]:
    """长轮询获取 ClawBot 主动发送的消息，返回文本列表"""
    try:
        resp = requests.get(
            "https://www.pushplus.plus/api/open/clawBot/getMsg",
            headers={"access-key": access_key},
            timeout=POLL_INTERVAL + 5,
        )
        if resp.status_code == 200:
            data = resp.json()
            if data.get("code") == 200 and data.get("data"):
                msgs = data["data"]
                if isinstance(msgs, list):
                    return [m.get("content", "") or m.get("text", "") or str(m)
                            for m in msgs]
                elif isinstance(msgs, dict):
                    txt = msgs.get("content") or msgs.get("text") or ""
                    return [txt] if txt else []
        elif resp.status_code == 403:
            log.warning(f"accessKey 过期或无权限 (403)，将刷新...")
            return ["__NEED_REFRESH__"]
    except requests.exceptions.Timeout:
        pass  # 正常超时，没有新消息
    except Exception as e:
        log.debug(f"轮询异常: {e}")
    return []

def match_command(text: str, commands: list[str]) -> str | None:
    """匹配指令"""
    text_lower = text.strip().lower()
    for cmd in commands:
        if cmd.lower() in text_lower:
            return cmd
    return None

def run_report():
    """调用 daily_report.py 生成并推送报告"""
    script = BASE_DIR / "daily_report.py"
    if not script.exists():
        log.error(f"找不到报告脚本: {script}")
        return False
    try:
        result = subprocess.run(
            [sys.executable, str(script)],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode == 0:
            log.info("报告已生成并推送")
            return True
        else:
            log.error(f"报告脚本失败:\n{result.stderr[-300:]}")
            return False
    except subprocess.TimeoutExpired:
        log.error("报告脚本超时")
        return False
    except Exception as e:
        log.error(f"报告脚本异常: {e}")
        return False

def send_reply(token: str, text: str):
    """推送回复消息给用户"""
    try:
        requests.post(
            f"http://www.pushplus.plus/send/{token}",
            json={
                "token": token,
                "title": "收到指令",
                "content": text,
                "channel": "clawbot",
                "template": "txt",
            },
            timeout=15,
        )
    except Exception as e:
        log.debug(f"回复失败: {e}")

def main():
    log.info("=" * 50)
    log.info("ClawBot 指令监听守护 v1.0")
    log.info("在微信 ClawBot 中发送指令即可触发报告")
    log.info("=" * 50)

    cfg = load_config()
    commands = cfg.get("commands", ["盘前分析", "报告", "日报", "report"])
    token = cfg.get("pushplus", {}).get("token", "")

    log.info(f"监听指令: {commands}")

    access_key = None
    last_refresh = 0

    while True:
        now = time.time()

        # 刷新 accessKey
        if access_key is None or (now - last_refresh) > ACCESS_KEY_REFRESH:
            log.info("获取 accessKey...")
            access_key = get_access_key(cfg)
            if access_key is None:
                log.warning("accessKey 获取失败，60 秒后重试")
                time.sleep(60)
                continue
            last_refresh = now

        # 长轮询
        messages = poll_messages(access_key)

        # 处理特殊信号
        if "__NEED_REFRESH__" in messages:
            access_key = None
            continue

        # 匹配指令
        for msg in messages:
            matched = match_command(msg, commands)
            if matched:
                log.info(f"收到指令: '{msg}' → 触发报告")
                send_reply(token, "收到，正在生成报告...")
                run_report()

        time.sleep(1)  # 避免过于频繁

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log.info("守护进程已停止")

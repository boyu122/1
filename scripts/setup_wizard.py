#!/usr/bin/env python3
"""
A股盘前自动化分析 — 一键配置向导

运行方式:
    python scripts/setup_wizard.py

功能:
    1. 引导用户选择推送方式
    2. 输入 PushPlus Token / 钉钉 Webhook / ClawBot 配置
    3. 输入自选股代码列表
    4. 自动生成 config.json
    5. 测试运行验证
"""

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "config.json"
EXAMPLE_PATH = BASE_DIR / "config" / "config.example.json"


def print_header(text: str):
    print(f"\n{'='*50}")
    print(f"  {text}")
    print(f"{'='*50}")


def ask(question: str, default: str = "") -> str:
    prompt = f"  → {question}"
    if default:
        prompt += f" [{default}]"
    prompt += ": "
    result = input(prompt).strip()
    return result if result else default


def choose(question: str, options: list[str]) -> str:
    print(f"\n  {question}")
    for i, opt in enumerate(options, 1):
        print(f"    {i}. {opt}")
    while True:
        try:
            choice = int(input("  → 请选择 (输入序号): ").strip())
            if 1 <= choice <= len(options):
                return options[choice - 1]
        except ValueError:
            pass
        print("  ⚠ 请输入有效序号")


def step_push_method() -> str:
    print_header("第一步：选择推送方式")
    return choose("你希望通过哪种方式接收报告？", [
        "pushplus — PushPlus 微信公众号推送（推荐，免费）",
        "dingtalk — 钉钉机器人推送",
        "clawbot — ClawBot 微信个人号机器人",
    ])


def step_pushplus() -> dict:
    print_header("配置 PushPlus")
    print("  1. 访问 https://www.pushplus.plus 注册账号")
    print("  2. 在「发送消息」页面获取你的 Token")
    token = ask("请输入你的 PushPlus Token")
    return {"token": token}


def step_dingtalk() -> dict:
    print_header("配置钉钉机器人")
    print("  1. 在钉钉群中「群设置 → 智能群助手 → 添加机器人」")
    print("  2. 选择「自定义（通过 Webhook 接入）」")
    print("  3. 复制 Webhook 地址")
    webhook = ask("请输入钉钉 Webhook URL")
    return {"webhook_url": webhook}


def step_clawbot() -> dict:
    print_header("配置 ClawBot")
    print("  请确保 ClawBot 微信机器人已部署并运行")
    bot_id = ask("bot_id", "你的bot_id@im.bot")
    token = ask("api_token", "你的api_token")
    base_url = ask("base_url", "http://localhost:26322")
    return {"bot_id": bot_id, "token": token, "base_url": base_url}


def step_stocks() -> list:
    print_header("第二步：配置自选股")
    print("  股票代码格式：")
    print("    沪市(6开头)：1.600519  (如贵州茅台)")
    print("    深市(0/3开头)：0.300750  (如宁德时代)")
    print("    科创板(688开头)：1.688981  (如中芯国际)")
    print("  多个代码用逗号或空格分隔")

    raw = ask("请输入自选股代码", "1.600519,0.300750")
    # 按逗号、空格、中文逗号分割
    codes = raw.replace("，", ",").replace(" ", ",").split(",")
    codes = [c.strip() for c in codes if c.strip()]
    return codes


def step_test() -> bool:
    print_header("第三步：测试运行")
    test = ask("是否立即运行一次测试？(y/n)", "y")
    return test.lower() == "y"


def generate_config(method: str, creds: dict, stocks: list) -> dict:
    config = {
        "_comment": "A股盘前自动化分析 — 配置文件",
        "push_method": method,
        "clawbot": {"bot_id": "你的bot_id@im.bot", "token": "你的api_token", "base_url": "http://localhost:26322"},
        "pushplus": {"token": "你的pushplus_token"},
        "dingtalk": {"webhook_url": "https://oapi.dingtalk.com/robot/send?access_token=你的token"},
        "commands": ["盘前分析", "报告", "日报", "分析", "report"],
        "portfolio_stocks": stocks,
        "output_dir": "./reports",
    }
    config[method].update(creds)
    return config


def run_test(config: dict):
    """运行 daily_report.py 测试"""
    import subprocess

    script = BASE_DIR / "scripts" / "daily_report.py"
    print("\n  正在运行测试...\n")
    result = subprocess.run(
        [sys.executable, str(script), "--mode", "morning"],
        cwd=str(BASE_DIR),
        capture_output=False,
    )
    if result.returncode == 0:
        print("\n  ✅ 测试通过！检查 reports/ 目录下的报告文件。")
    else:
        print(f"\n  ⚠ 测试返回非零退出码: {result.returncode}")
        print("  请检查错误信息并手动排查。")


def main():
    print_header("🏦 A股盘前自动化分析 — 一键配置向导")
    print("  本向导将帮你完成：推送方式 → 自选股 → 测试运行")

    # Step 1: 推送方式
    method_raw = step_push_method()
    method_map = {"pushplus": "pushplus", "dingtalk": "dingtalk", "clawbot": "clawbot"}
    method = "pushplus"
    for key, val in method_map.items():
        if method_raw.startswith(key):
            method = val
            break

    # Step 2: 推送凭证
    creds = {}
    if method == "pushplus":
        creds = step_pushplus()
    elif method == "dingtalk":
        creds = step_dingtalk()
    elif method == "clawbot":
        creds = step_clawbot()

    # Step 3: 自选股
    stocks = step_stocks()
    if not stocks:
        print("  ⚠ 未输入任何股票代码，将使用默认示例")
        stocks = ["1.600519", "0.300750"]

    # Generate config
    config = generate_config(method, creds, stocks)

    # Save
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

    print(f"\n  ✅ 配置已保存到: {CONFIG_PATH}")

    # 预览
    print_header("配置预览")
    print(f"  推送方式: {method}")
    print(f"  自选股: {', '.join(stocks)}")
    print(f"  自选股数量: {len(stocks)} 只")

    # Step 4: 测试
    if step_test():
        run_test(config)

    print_header("配置完成！")
    print("  下一步：")
    print("    手动运行: python scripts/daily_report.py --mode morning")
    print("    设置定时: 参考 README.md 中的 crontab / 任务计划程序说明")
    print("    微信监听: python scripts/clawbot_daemon.py")
    print()


if __name__ == "__main__":
    main()

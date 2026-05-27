#!/usr/bin/env python3
"""
CodeBuddy Bridge - 文件监听兜底方案

当 CodeBuddy HTTP API 不可用时（如 WorkBuddy 非 CLI 版本），
使用共享文件夹 + JSON 任务文件的方式实现 OpenClaw ↔ CodeBuddy 通信。

工作流程:
  1. OpenClaw 将任务写入 inbox/ 目录（JSON 文件）
  2. 本脚本监听 inbox/ 目录变化
  3. 任务被转发给 CodeBuddy（用户手动触发或自动）
  4. 结果写入 outbox/ 目录
  5. OpenClaw 读取结果

使用方式:
  python watchdog.py --inbox ./tasks/inbox --outbox ./tasks/outbox
"""

import argparse
import json
import os
import time
from datetime import datetime


TASK_STATUS_PENDING = "pending"
TASK_STATUS_PROCESSING = "processing"
TASK_STATUS_DONE = "done"
TASK_STATUS_FAILED = "failed"


def scan_inbox(inbox_dir: str):
    """扫描收件箱中待处理的任务"""
    tasks = []
    for fname in os.listdir(inbox_dir):
        fpath = os.path.join(inbox_dir, fname)
        if not fname.endswith(".json"):
            continue
        if not os.path.isfile(fpath):
            continue
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                task = json.load(f)
            if task.get("status") == TASK_STATUS_PENDING:
                tasks.append((fpath, fname, task))
        except (json.JSONDecodeError, OSError):
            pass
    return tasks


def write_result(outbox_dir: str, task_id: str, result: dict):
    """将结果写入发件箱"""
    result["task_id"] = task_id
    result["completed_at"] = datetime.now().isoformat()
    outfile = os.path.join(outbox_dir, f"{task_id}.json")
    with open(outfile, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"[{datetime.now():%H:%M:%S}] 结果已写入: {outfile}")


def mark_processing(fpath: str):
    """标记任务为处理中"""
    try:
        with open(fpath, "r", encoding="utf-8") as f:
            task = json.load(f)
        task["status"] = TASK_STATUS_PROCESSING
        task["accepted_at"] = datetime.now().isoformat()
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(task, f, ensure_ascii=False, indent=2)
    except (json.JSONDecodeError, OSError):
        pass


def main():
    parser = argparse.ArgumentParser(description="CodeBuddy Bridge Watchdog")
    parser.add_argument("--inbox", default="./tasks/inbox", help="收件箱目录")
    parser.add_argument("--outbox", default="./tasks/outbox", help="发件箱目录")
    parser.add_argument("--interval", type=int, default=5, help="扫描间隔（秒）")
    parser.add_argument("--once", action="store_true", help="仅处理一轮后退出")

    args = parser.parse_args()

    os.makedirs(args.inbox, exist_ok=True)
    os.makedirs(args.outbox, exist_ok=True)

    print(f"📁 监听收件箱: {os.path.abspath(args.inbox)}")
    print(f"📤 发件箱:     {os.path.abspath(args.outbox)}")
    print(f"⏱  扫描间隔:  {args.interval}s")
    print()
    print("请在 CodeBuddy 中手动处理收到的任务，或等待自动执行。")
    print("任务格式参考: inbox/example-task.json")
    print("-" * 50)

    while True:
        tasks = scan_inbox(args.inbox)
        for fpath, fname, task in tasks:
            task_id = task.get("task_id", fname.replace(".json", ""))
            print(f"\n[{datetime.now():%H:%M:%S}] 新任务: {task_id}")
            print(f"  描述: {task.get('task', 'N/A')[:100]}...")
            print(f"  请在 CodeBuddy 中执行此任务，完成后告诉我结果。")

            # 标记为处理中
            mark_processing(fpath)

            # 提示用户操作
            print(f"  提示: 在 CodeBuddy 中说 '处理任务 {task_id}'")

        if args.once:
            break

        time.sleep(args.interval)


if __name__ == "__main__":
    main()

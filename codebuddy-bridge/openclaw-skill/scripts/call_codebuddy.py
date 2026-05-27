#!/usr/bin/env python3
"""
CodeBuddy Bridge — 从 OpenClaw（远程服务器）调用桌面 CodeBuddy HTTP API。

用法:
  python call_codebuddy.py --task "修复 main.py 中的 bug" --cwd "/project"
  python call_codebuddy.py --task "审查认证逻辑" --timeout 600 --stream

依赖: pip install requests
"""

import argparse
import json
import os
import sys
import time
import traceback
import urllib.request
import urllib.error

# ============================================================
# 配置：通过环境变量或默认值
# ============================================================
CODEBUDDY_HOST = os.environ.get("CODEBUDDY_BRIDGE_HOST", "127.0.0.1")
CODEBUDDY_PORT = os.environ.get("CODEBUDDY_BRIDGE_PORT", "8080")
CODEBUDDY_PASSWORD = os.environ.get("CODEBUDDY_BRIDGE_PASSWORD", "")
BASE_URL = f"http://{CODEBUDDY_HOST}:{CODEBUDDY_PORT}"

# ============================================================
# API 调用封装
# ============================================================

def _headers():
    """构建请求头"""
    h = {
        "Content-Type": "application/json",
        "X-CodeBuddy-Request": "1",
    }
    if CODEBUDDY_PASSWORD:
        h["Authorization"] = f"Bearer {CODEBUDDY_PASSWORD}"
    return h


def api_health():
    """健康检查"""
    url = f"{BASE_URL}/api/v1/health"
    req = urllib.request.Request(url, headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        return {"error": str(e)}


def api_create_run(task_text: str, cwd: str = "", model: str = "") -> str:
    """POST /api/v1/runs — 发起 Agent 执行，返回 runId"""
    url = f"{BASE_URL}/api/v1/runs"
    body = {
        "text": task_text,
        "sender": {"id": "openclaw-bridge", "name": "OpenClaw Agent"},
    }
    if cwd:
        body["cwd"] = cwd
    if model:
        body["model"] = model

    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=_headers(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode())
            return result.get("data", {}).get("runId", "")
    except urllib.error.HTTPError as e:
        error_body = e.read().decode() if e.fp else ""
        raise RuntimeError(f"HTTP {e.code}: {error_body}")


def api_get_run(run_id: str):
    """GET /api/v1/runs/:runId — 查询执行状态"""
    url = f"{BASE_URL}/api/v1/runs/{run_id}"
    req = urllib.request.Request(url, headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        error_body = e.read().decode() if e.fp else ""
        raise RuntimeError(f"HTTP {e.code}: {error_body}")


def api_stream_run(run_id: str, timeout: int = 300):
    """GET /api/v1/runs/:runId/stream — SSE 流式获取结果"""
    url = f"{BASE_URL}/api/v1/runs/{run_id}/stream"
    headers = _headers()
    # SSE 需要 Accept text/event-stream
    headers["Accept"] = "text/event-stream"
    headers.pop("Content-Type", None)  # GET 不需要 Content-Type

    req = urllib.request.Request(url, headers=headers)
    full_text = []
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            # 逐行读取 SSE 事件
            for line_bytes in resp:
                line = line_bytes.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                if line.startswith("data:"):
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        event = json.loads(data_str)
                        text_chunk = (
                            event.get("text", "")
                            or event.get("content", "")
                            or event.get("data", "")
                            or ""
                        )
                        if text_chunk:
                            full_text.append(str(text_chunk))
                    except json.JSONDecodeError:
                        pass
    except urllib.error.HTTPError as e:
        error_body = e.read().decode() if e.fp else ""
        raise RuntimeError(f"Stream error HTTP {e.code}: {error_body}")
    except Exception as e:
        raise RuntimeError(f"Stream read error: {e}")

    return "".join(full_text)


def api_cancel_run(run_id: str):
    """POST /api/v1/runs/:runId/cancel"""
    url = f"{BASE_URL}/api/v1/runs/{run_id}/cancel"
    req = urllib.request.Request(url, headers=_headers(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        return {"error": str(e)}


# ============================================================
# 主逻辑
# ============================================================

def run_task(task: str, cwd: str = "", timeout: int = 300,
             model: str = "", stream: bool = True) -> dict:
    """
    向 CodeBuddy 发送编程任务并等待返回结果。

    返回:
      {
        "success": bool,
        "result": str,       # 执行结果
        "run_id": str,       # Run ID
        "duration": float,   # 耗时（秒）
        "error": str | None
      }
    """
    start_time = time.time()

    # 1. 健康检查
    health = api_health()
    if "error" in health:
        return {
            "success": False,
            "result": "",
            "run_id": "",
            "duration": time.time() - start_time,
            "error": f"CodeBuddy 服务不可达: {health['error']}"
        }

    # 2. 创建 Run
    try:
        run_id = api_create_run(task, cwd, model)
        if not run_id:
            return {
                "success": False,
                "result": "",
                "run_id": "",
                "duration": time.time() - start_time,
                "error": "创建 Run 失败：未返回 runId"
            }
    except Exception as e:
        return {
            "success": False,
            "result": "",
            "run_id": "",
            "duration": time.time() - start_time,
            "error": f"创建 Run 异常: {e}"
        }

    # 3. 获取结果（流式或轮询）
    result_text = ""
    try:
        if stream:
            result_text = api_stream_run(run_id, timeout)
        else:
            # 轮询模式
            deadline = time.time() + timeout
            while time.time() < deadline:
                status = api_get_run(run_id)
                state = status.get("data", {}).get("status", "")
                if state in ("completed", "done", "finished"):
                    result_text = status.get("data", {}).get("text", "")
                    break
                if state in ("error", "failed", "cancelled"):
                    return {
                        "success": False,
                        "result": "",
                        "run_id": run_id,
                        "duration": time.time() - start_time,
                        "error": f"Run 状态异常: {state}"
                    }
                time.sleep(2)
            else:
                api_cancel_run(run_id)
                return {
                    "success": False,
                    "result": result_text,
                    "run_id": run_id,
                    "duration": time.time() - start_time,
                    "error": f"执行超时（{timeout}秒）"
                }
    except Exception as e:
        return {
            "success": False,
            "result": result_text,
            "run_id": run_id,
            "duration": time.time() - start_time,
            "error": f"获取结果异常: {e}"
        }

    duration = time.time() - start_time
    return {
        "success": True,
        "result": result_text,
        "run_id": run_id,
        "duration": round(duration, 1),
        "error": None
    }


# ============================================================
# CLI 入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="CodeBuddy Bridge — 从 OpenClaw 调用桌面 CodeBuddy"
    )
    parser.add_argument("--task", required=True, help="编程任务描述")
    parser.add_argument("--cwd", default="", help="工作目录")
    parser.add_argument("--timeout", type=int, default=300, help="超时秒数")
    parser.add_argument("--model", default="", help="模型名称")
    parser.add_argument("--stream", action="store_true", default=True,
                        help="流式获取结果（默认开启）")
    parser.add_argument("--no-stream", action="store_true",
                        help="禁用流式，使用轮询")
    parser.add_argument("--health", action="store_true",
                        help="仅检查 CodeBuddy 服务状态")

    args = parser.parse_args()

    if args.health:
        result = api_health()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    use_stream = not args.no_stream and args.stream

    result = run_task(
        task=args.task,
        cwd=args.cwd,
        timeout=args.timeout,
        model=args.model,
        stream=use_stream,
    )

    # 输出 JSON 结果（OpenClaw 会解析这个输出）
    print(json.dumps(result, ensure_ascii=False, indent=2))

    # 如果失败，非零退出码
    if not result["success"]:
        sys.exit(1)


if __name__ == "__main__":
    main()

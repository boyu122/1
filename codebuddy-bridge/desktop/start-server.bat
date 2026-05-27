@echo off
chcp 65001 >nul
title CodeBuddy HTTP Server (for OpenClaw Bridge)

echo ============================================
echo   CodeBuddy Bridge - HTTP Server
echo   供 OpenClaw 远程调用
echo ============================================
echo.
echo 正在启动 CodeBuddy 服务...
echo 端口: 8080
echo 请保持此窗口运行，不要关闭！
echo.
echo 隧道地址: 查看 setup-tunnel.bat 获取外网地址
echo ============================================
echo.

:: 检查 codebuddy 命令是否可用
where codebuddy >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [错误] 未找到 codebuddy 命令
    echo 请先安装 CodeBuddy Code CLI:
    echo   npm install -g @tencent-ai/codebuddy-code
    echo 或者确认 WorkBuddy 已安装并将 CLI 加入 PATH
    pause
    exit /b 1
)

:: 启动 HTTP 服务
:: --serve       启用 HTTP API
:: --port        端口
:: --session-id  会话标识
:: --no-browser  不自动打开浏览器
codebuddy --serve --port 8080 --session-id openclaw-bridge --no-browser

pause

@echo off
chcp 65001 >nul
cd /d "%~dp0"
title QuantumVista Studio v8.0 — 纯软件量子仿真、编译与优化工作台
echo ========================================================================
echo   QuantumVista Studio v8.0.0
echo   25 引擎 C++20 AVX2/OpenMP · SABRE/ZX 编译 · 三路噪声/ZNE 对比 · CSV 业务求解
echo ------------------------------------------------------------------------
echo   Cloud Console : http://127.0.0.1:8765
echo   OpenAPI Docs  : http://127.0.0.1:8765/docs
echo   Health Check  : http://127.0.0.1:8765/api/v1/health
echo ========================================================================
start "" "http://127.0.0.1:8765"
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0run_server.py"
) else (
    python "%~dp0run_server.py"
)
pause

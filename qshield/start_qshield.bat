@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 量盾 QShield PQC Enterprise v1.0 — 企业级抗量子密码安全与迁移平台
echo ========================================================================
echo   量盾 QShield PQC Enterprise v1.0.0
echo   6-Engine C++20 AVX2/OpenMP Core · FIPS 203/204/205 · CBOM · KMS · PKI
echo ------------------------------------------------------------------------
echo   Security Console : http://127.0.0.1:8788
echo   OpenAPI Docs     : http://127.0.0.1:8788/docs
echo   Health Check     : http://127.0.0.1:8788/api/v1/health
echo ========================================================================
start "" "http://127.0.0.1:8788"
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0run_server.py"
) else (
    python "%~dp0run_server.py"
)
pause

@echo off
chcp 65001 >nul
title 通用闯关学习智能体

echo ============================================
echo   通用闯关学习智能体 - 一键启动
echo ============================================
echo.

rem ---- Python 解释器 ----
rem 本机 Python 装在 D:\python（fastapi / sqlalchemy / asyncpg 都装在这里）。
rem PATH 里可能还挂着别的 python（比如工具链自带的），那个没装依赖，
rem 直接用 python 启动会报 ModuleNotFoundError。所以这里显式优先用 D:\python。
set "PYEXE=python"
if exist "D:\python\python.exe" set "PYEXE=D:\python\python.exe"
echo 使用解释器: %PYEXE%
"%PYEXE%" -c "import fastapi" >nul 2>&1
if errorlevel 1 (
  echo [错误] 该解释器没装后端依赖（fastapi）。请先执行:
  echo        "%PYEXE%" -m pip install -r "%~dp0backend\requirements.txt"
  echo.
  pause
  exit /b 1
)

rem ---- 8000 端口占用检查 ----
rem 后端固定跑 8000。若已被占用（常见于上次没关窗口就再点一次），
rem 新旧两个实例会抢同一个端口，前端可能连到旧实例上，表现为登录 404。
netstat -ano | findstr ":8000 " | findstr LISTENING >nul
if not errorlevel 1 (
  echo [警告] 8000 端口已被占用，可能已有后端在跑。
  echo        若登录报 404，请先关掉旧的后端窗口再启动本脚本。
  echo.
)

echo [1/2] 启动后端 (FastAPI, 端口 8000)...
rem 用 /D 指定工作目录，避免 cmd /k "... && "路径" ..." 的嵌套引号把命令切碎
start "Backend - FastAPI:8000" /D "%~dp0backend" "%PYEXE%" run_server.py

timeout /t 4 /nobreak >nul

echo [2/2] 启动前端 (Vite, 端口 5174)...
rem DEP0060 是 vite 内置 http-proxy 调用 util._extend 触发的 Node 弃用警告，
rem 只影响日志噪音、不影响功能，这里单独抑制（不屏蔽其他警告）。
set NODE_OPTIONS=--disable-warning=DEP0060
start "Frontend - Vite:5174" cmd /k "cd /d %~dp0frontend && npm run dev"

echo.
echo 启动完成！
echo   前端: http://localhost:5174
echo   后端接口文档: http://localhost:8000/docs
echo.
echo 需要 PostgreSQL 已启动，且存在 opengauss_training 数据库。
echo 关闭对应窗口即可停止服务。
echo.
pause

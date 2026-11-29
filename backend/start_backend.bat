@echo off
chcp 65001 >nul
REM 在本仓库自己的目录里启动后端（不要写死别的路径）
cd /d %~dp0
python run_server.py
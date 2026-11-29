@echo off
chcp 65001 >nul
title 环境体检 - 通用闯关学习智能体
set "PYEXE=python"
if exist "D:\python\python.exe" set "PYEXE=D:\python\python.exe"
"%PYEXE%" "%~dp0tools\dev_doctor.py" %*
echo.
pause

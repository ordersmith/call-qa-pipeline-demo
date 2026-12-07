@echo off
chcp 65001 >nul
cd /d "%~dp0"
if "%PYTHON%"=="" set PYTHON=python
%PYTHON% -X utf8 run_demo.py %*

@echo off
set "PYTHONPATH=%~dp0backend"
set PYTHONUTF8=1
python -m app.cli %*

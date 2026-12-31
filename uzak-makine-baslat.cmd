@echo off
rem Cift tikla (uzak bilgisayarda): ilk seferde kurar ve sorar, sonra testleri kosmaya baslar.
cd /d "%~dp0"
if not exist .venv\kurulu.ok (
  echo Ilk kurulum yapiliyor...
  if not exist .venv\Scripts\python.exe (python -m venv .venv || goto hata)
  if exist paket (.venv\Scripts\python -m pip install -q --no-index --find-links paket -r requirements.lock || goto hata) else (.venv\Scripts\python -m pip install -q -r requirements.lock || goto hata)
  type nul > .venv\kurulu.ok
)
set "PYTHONPATH=%~dp0backend"
set PYTHONUTF8=1
.venv\Scripts\python -m app.cli uzak-makine
pause
exit /b
:hata
echo Kurulum basarisiz. Python 3.12 kurulu mu?
if exist .venv rmdir /s /q .venv
pause

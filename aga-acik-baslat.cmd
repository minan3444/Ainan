@echo off
rem Cift tikla (sunucu bilgisayarinda): sunucuyu aga acar (HTTPS 8443) ve uzak makine paketini hazirlar.
cd /d "%~dp0"
call tap.cmd ag
if errorlevel 1 (pause & exit /b 1)
call "%~dp0yeniden-baslat.cmd" --host 0.0.0.0 --port 8443 --cert deploy\certs\sunucu.pem --key deploy\certs\sunucu.key

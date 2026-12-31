@echo off
rem Cift tikla: calisan Ainan sunucusunu kapatir ve yeniden baslatir.
rem Kosan bir test varsa yarida kalir. Bu pencere acik kaldigi surece sunucu calisir.
cd /d "%~dp0"
echo Calisan sunucu kapatiliyor...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'app\.cli\s+serve' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F 2>&1 | Out-Null }"
timeout /t 2 /nobreak >nul
if defined TEMIZLE call tap.cmd temizle %TEMIZLE%
echo Sunucu baslatiliyor...
call tap.cmd serve %*
echo.
echo Sunucu kapandi.
pause

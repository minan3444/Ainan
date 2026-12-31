@echo off
rem Cift tikla: Yalniz "ornek" etiketli testleri siler (SIL yazmadan silmez), sonra sunucuyu baslatir.
setlocal
set "TEMIZLE=--etiket ornek"
call "%~dp0yeniden-baslat.cmd" %*
